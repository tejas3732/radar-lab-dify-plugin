"""Sign-in helpers for the Radar Lab Dify plugin.

Dify's tool-plugin OAuth calls the plugin twice (build the sign-in link, then finish it) with no storage in between.
Radar Lab requires PKCE (S256), so the code verifier must be the same in both calls. Instead of storing it, the plugin
*derives* it:

    state    = base64url(payload) "." base64url(HMAC(key, "state|" + payload))[:22]
    verifier = base64url(HMAC(key, "pkce|" + payload))          (43 characters, never sent anywhere but our token endpoint)

The payload holds a random nonce, the time, a hash of Dify's callback address and the client id that Radar Lab issued
at sign-in (dynamic client registration). `key` is the workspace's connection key, which only Dify stores. Without it, nobody who sees
the URL can work out the verifier. A changed state fails the HMAC check here, and would also fail PKCE at Radar Lab.

Nothing in this module logs or returns codes, verifiers, keys or tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.parse
from typing import Any

import requests

ISSUER = "https://app.getradarlab.com"
MCP_URL = f"{ISSUER}/api/mcp/radar"
REGISTER_URL = f"{ISSUER}/api/oauth/register"
AUTHORIZE_URL = f"{ISSUER}/oauth/authorize"
TOKEN_URL = f"{ISSUER}/api/oauth/token"
CLIENT_NAME = "Dify (Radar Lab plugin)"
STATE_MAX_AGE = 600  # seconds; Radar Lab's own codes last 5 minutes
MIN_KEY_LENGTH = 43  # e.g. `openssl rand -base64 32` gives 44 characters
MIN_DISTINCT_CHARACTERS = 16
TIMEOUT = 20


class SignInError(Exception):
    """A sign-in problem with a message that is safe to show (no secrets)."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _key(connection_key: Any) -> bytes:
    if (not isinstance(connection_key, str) or len(connection_key) < MIN_KEY_LENGTH
            or len(set(connection_key)) < MIN_DISTINCT_CHARACTERS):
        raise SignInError(
            f"The connection key must be a random value of at least {MIN_KEY_LENGTH} characters, for example the output of "
            "`openssl rand -base64 32`. Ask your Dify admin to set it in Radar Lab's OAuth client settings.")
    return connection_key.encode()


def _mac(key: bytes, label: str, payload: str) -> bytes:
    return hmac.new(key, f"{label}|{payload}".encode(), hashlib.sha256).digest()


def _redirect_hash(redirect_uri: str) -> str:
    return _b64(hashlib.sha256(redirect_uri.encode()).digest()[:12])


def make_state(connection_key: str, client_id: str, redirect_uri: str, now: float | None = None) -> str:
    key = _key(connection_key)
    payload = _b64(json.dumps({
        "v": 1,
        "n": _b64(secrets.token_bytes(16)),
        "t": int(now if now is not None else time.time()),
        "r": _redirect_hash(redirect_uri),
        "c": client_id,
    }, separators=(",", ":")).encode())
    return f"{payload}.{_b64(_mac(key, 'state', payload)[:16])}"


def read_state(connection_key: str, state: Any, redirect_uri: str, now: float | None = None) -> dict:
    """Checks the state's signature, age and callback address; returns its payload."""
    key = _key(connection_key)
    if not isinstance(state, str) or state.count(".") != 1 or len(state) > 4000:
        raise SignInError("This sign-in link is not valid. Start the sign-in again.")
    payload, tag = state.split(".")
    try:
        ok = hmac.compare_digest(_unb64(tag), _mac(key, "state", payload)[:16])
        data = json.loads(_unb64(payload)) if ok else None
    except (ValueError, json.JSONDecodeError):
        data = None
    if not data or data.get("v") != 1:
        raise SignInError("This sign-in link was changed or belongs to another workspace. Start the sign-in again.")
    age = int(now if now is not None else time.time()) - int(data.get("t", 0))
    if age < -60 or age > STATE_MAX_AGE:
        raise SignInError("This sign-in link has expired. Start the sign-in again.")
    if not hmac.compare_digest(str(data.get("r", "")), _redirect_hash(redirect_uri)):
        raise SignInError("This sign-in came back to a different Dify address. Start the sign-in again.")
    if not isinstance(data.get("c"), str) or not data["c"]:
        raise SignInError("This sign-in link is not valid. Start the sign-in again.")
    return {"payload": payload, "client_id": data["c"]}


def verifier_for(connection_key: str, state: str) -> str:
    payload = state.split(".")[0]
    return _b64(_mac(_key(connection_key), "pkce", payload))  # 32 bytes -> 43 characters


def challenge_for(verifier: str) -> str:
    return _b64(hashlib.sha256(verifier.encode()).digest())


def _post(url: str, what: str, **kwargs) -> requests.Response:
    """POST without following redirects (a token request must never be re-sent elsewhere); network errors stay generic."""
    try:
        return requests.post(url, timeout=TIMEOUT, allow_redirects=False, **kwargs)
    except requests.RequestException:
        raise SignInError(f"Radar Lab could not be reached for the {what}. Try again in a minute.") from None


def register_client(redirect_uri: str) -> str:
    """Dynamic client registration with Radar Lab: one public client per sign-in, for Dify's exact callback address."""
    response = _post(REGISTER_URL, "sign-in", json={
        "client_name": CLIENT_NAME,
        "redirect_uris": [redirect_uri],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    })
    body = _json(response)
    if response.status_code >= 400 or not body.get("client_id"):
        raise SignInError(f"Radar Lab refused this Dify address ({body.get('error_description') or response.status_code}).")
    return body["client_id"]


def authorization_url(connection_key: str, redirect_uri: str, now: float | None = None) -> str:
    _key(connection_key)  # refuse a missing or weak key before registering anything
    client_id = register_client(redirect_uri)
    state = make_state(connection_key, client_id, redirect_uri, now)
    query = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": challenge_for(verifier_for(connection_key, state)),
        "code_challenge_method": "S256",
        "resource": MCP_URL,
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(query)}"


def exchange_code(connection_key: str, redirect_uri: str, args: Any) -> dict:
    if args.get("error"):
        raise SignInError("Radar Lab sign-in was cancelled or refused. Start the sign-in again.")
    state = args.get("state")
    checked = read_state(connection_key, state, redirect_uri)
    code = args.get("code")
    if not code:
        raise SignInError("Radar Lab did not return a sign-in code. Start the sign-in again.")
    response = _post(TOKEN_URL, "sign-in", data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": checked["client_id"],
        "code_verifier": verifier_for(connection_key, state),
        "resource": MCP_URL,
    })
    return _tokens(response, checked["client_id"], "sign-in")


def refresh(credentials: dict) -> dict:
    client_id, refresh_token = credentials.get("client_id"), credentials.get("refresh_token")
    if not client_id or not refresh_token:
        raise SignInError("This Radar Lab connection can't renew itself. Sign in again.")
    # Never retried here: Radar uses each refresh token once, so a blind retry could only fail.
    response = _post(TOKEN_URL, "renewal", data={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "resource": MCP_URL,
    })
    tokens = _tokens(response, client_id, "renewal")
    if tokens["refresh_token"] == refresh_token:
        raise SignInError("Radar Lab did not rotate the renewal token. Sign in again.")
    return tokens


def _json(response: requests.Response) -> dict:
    try:
        body = response.json()
        return body if isinstance(body, dict) else {}
    except ValueError:
        return {}


def _tokens(response: requests.Response, client_id: str, what: str) -> dict:
    body = _json(response)
    if response.status_code >= 400 or not body.get("access_token") or not body.get("refresh_token"):
        # error / error_description from Radar Lab never contain secrets
        detail = body.get("error_description") or body.get("error") or f"HTTP {response.status_code}"
        raise SignInError(f"Radar Lab {what} failed: {detail}")
    return {
        "access_token": body["access_token"],
        "refresh_token": body["refresh_token"],
        "client_id": client_id,
        "expires_in": _lifetime(body.get("expires_in")),
    }


def _lifetime(value: Any) -> int:
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        return 3600
    return seconds if 60 <= seconds <= 86400 else 3600
