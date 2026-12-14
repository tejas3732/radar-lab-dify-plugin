"""Offline tests for the sign-in helpers. Network calls are replaced; no real codes or tokens are used."""

import hashlib
import base64
import sys
import urllib.parse
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import radar_oauth as ro  # noqa: E402

KEY_A = "Qx7vK2mN9pL4rT8wZ1yB6cD3fG5hJ0sAeUiOoP"  # test-only values, 43+ characters, 16+ distinct
KEY_B = "Mn4Bv7Cx1Zl9Kj2Hg5Fd8Sa3Qw6Er0TyUiOpAsDfGh"
KEY_A += "XYabc"
KEY_B += "jkl"
CB = "https://cloud.dify.ai/console/api/oauth/plugin/radar-lab/radar_lab/radar_lab/tool/callback"
CB_OTHER = "https://dify.example.com/console/api/oauth/plugin/radar-lab/radar_lab/radar_lab/tool/callback"
NOW = 1_800_000_000


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


@pytest.fixture
def server(monkeypatch):
    """A fake Radar Lab: registers clients, checks PKCE like Production, issues single-use codes and refresh tokens."""
    state = {"codes": {}, "used": set(), "refresh": {}, "n": 0, "registered": []}

    def post(url, json=None, data=None, timeout=None, allow_redirects=True):
        assert allow_redirects is False, "token and registration requests must not follow redirects"
        if url == ro.REGISTER_URL:
            state["registered"].append(json["redirect_uris"][0])
            return FakeResponse(201, {"client_id": f"client-{len(state['registered'])}"})
        if data["grant_type"] == "authorization_code":
            code = state["codes"].get(data["code"])
            if not code or data["code"] in state["used"] or code["client_id"] != data["client_id"] \
                    or code["redirect_uri"] != data["redirect_uri"] \
                    or base64.urlsafe_b64encode(hashlib.sha256(data["code_verifier"].encode()).digest()).rstrip(b"=").decode() != code["challenge"]:
                return FakeResponse(400, {"error": "invalid_grant", "error_description": "The code or refresh token is invalid, expired or already used."})
            state["used"].add(data["code"])
        else:
            if data["refresh_token"] in state["used"] or data["refresh_token"] not in state["refresh"]:
                return FakeResponse(400, {"error": "invalid_grant", "error_description": "The code or refresh token is invalid, expired or already used."})
            state["used"].add(data["refresh_token"])
        state["n"] += 1
        rt = f"rt-{state['n']}"
        state["refresh"][rt] = data["client_id"]
        return FakeResponse(200, {"access_token": f"at-{state['n']}", "refresh_token": rt, "expires_in": 3600})

    monkeypatch.setattr(ro.requests, "post", post)

    def authorize(url, code="code-1"):
        """Plays the user signing in: Radar Lab issues a code bound to the request's client, address and challenge."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        state["codes"][code] = {"client_id": q["client_id"], "redirect_uri": q["redirect_uri"], "challenge": q["code_challenge"]}
        return {"code": code, "state": q["state"]}, q

    state["authorize"] = authorize
    return state


def test_full_sign_in_refresh_and_rotation(server):
    args, q = server["authorize"](ro.authorization_url(KEY_A, CB))
    assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43
    assert server["registered"] == [CB]  # DCR with Dify's exact callback
    tokens = ro.exchange_code(KEY_A, CB, args)
    assert tokens["client_id"] == q["client_id"] and tokens["refresh_token"]
    renewed = ro.refresh(tokens)
    assert renewed["refresh_token"] != tokens["refresh_token"]
    with pytest.raises(ro.SignInError, match="renewal failed"):
        ro.refresh(tokens)  # the old refresh token is single-use
    assert ro.refresh(renewed)["refresh_token"] != renewed["refresh_token"]  # second rotation also works


def test_verifier_never_in_url(server):
    url = ro.authorization_url(KEY_A, CB)
    args, q = server["authorize"](url)
    verifier = ro.verifier_for(KEY_A, q["state"])
    assert len(verifier) == 43 and verifier not in url and KEY_A not in url


def test_tampered_state_rejected(server):
    args, _ = server["authorize"](ro.authorization_url(KEY_A, CB))
    payload, tag = args["state"].split(".")
    forged = ro._b64(ro._unb64(payload).replace(b'"v":1', b'"v":1 '))
    for bad in (f"{forged}.{tag}", f"{payload}.{tag[:-2]}AA", f"{payload}x.{tag}", "", "no-dot", None):
        with pytest.raises(ro.SignInError):
            ro.exchange_code(KEY_A, CB, {**args, "state": bad})


def test_state_from_another_workspace_rejected(server):
    args, _ = server["authorize"](ro.authorization_url(KEY_A, CB))
    with pytest.raises(ro.SignInError, match="another workspace"):
        ro.exchange_code(KEY_B, CB, args)


def test_expired_state_rejected(server):
    args, _ = server["authorize"](ro.authorization_url(KEY_A, CB, now=NOW))
    with pytest.raises(ro.SignInError, match="expired"):
        ro.read_state(KEY_A, args["state"], CB, now=NOW + ro.STATE_MAX_AGE + 1)
    assert ro.read_state(KEY_A, args["state"], CB, now=NOW + 30)["client_id"]


def test_mismatched_redirect_rejected(server):
    args, _ = server["authorize"](ro.authorization_url(KEY_A, CB))
    with pytest.raises(ro.SignInError, match="different Dify address"):
        ro.exchange_code(KEY_A, CB_OTHER, args)


def test_code_replay_refused(server):
    args, _ = server["authorize"](ro.authorization_url(KEY_A, CB))
    ro.exchange_code(KEY_A, CB, args)
    with pytest.raises(ro.SignInError, match="already used"):
        ro.exchange_code(KEY_A, CB, args)


def test_concurrent_sign_ins_are_independent(server):
    a_args, a_q = server["authorize"](ro.authorization_url(KEY_A, CB), code="code-a")
    b_args, b_q = server["authorize"](ro.authorization_url(KEY_A, CB), code="code-b")
    assert a_q["state"] != b_q["state"] and a_q["client_id"] != b_q["client_id"]
    tb = ro.exchange_code(KEY_A, CB, b_args)  # second one finishes first
    ta = ro.exchange_code(KEY_A, CB, a_args)
    assert ta["client_id"] == a_q["client_id"] and tb["client_id"] == b_q["client_id"]
    with pytest.raises(ro.SignInError):  # codes can't be swapped between the two attempts
        ro.exchange_code(KEY_A, CB, {"code": "code-a", "state": b_args["state"]})


def test_short_missing_or_weak_key_rejected():
    for key in (None, "", "short", "a" * 60, "abcabcabcabcabcabcabcabcabcabcabcabcabcabcabc"):
        with pytest.raises(ro.SignInError, match="connection key"):
            ro.make_state(key, "c", CB)


def test_provider_error_param_rejected(server):
    with pytest.raises(ro.SignInError, match="cancelled"):
        ro.exchange_code(KEY_A, CB, {"error": "access_denied", "state": "x"})


def test_errors_never_echo_secrets(server):
    args, q = server["authorize"](ro.authorization_url(KEY_A, CB))
    verifier = ro.verifier_for(KEY_A, q["state"])
    for bad in ({**args, "state": args["state"] + "x"}, {"code": "nope", "state": args["state"]}):
        try:
            ro.exchange_code(KEY_A, CB, bad)
        except ro.SignInError as error:
            text = str(error)
            assert KEY_A not in text and verifier not in text and "nope" not in text and args["state"] not in text


def test_sdk_payload_log_lines_are_dropped(caplog):
    import importlib, logging
    sys.modules.pop("main", None)
    main = importlib.import_module("main")
    log = logging.getLogger("dify_plugin.core.server.tcp.request_reader")
    with caplog.at_level(logging.INFO, logger=log.name):
        log.info("Received event: \n%s\n session_id: \n%s\n data: \n%s", "x", "s", {"code": "SECRET-CODE"})
        log.exception("\x1b[31mAn error occurred while parsing the data: %s\x1b[0m", "SECRET-LINE")
        log.info("\033[32mConnected to %s:%s\033[0m", "h", 1)
    text = caplog.text
    assert "SECRET" not in text and "Connected" in text


def test_weak_key_refused_before_any_client_is_registered(server):
    with pytest.raises(ro.SignInError, match="connection key"):
        ro.authorization_url("a" * 60, CB)
    assert server["registered"] == []


def test_network_errors_are_generic(monkeypatch):
    def broken(*args, **kwargs):
        raise ro.requests.ConnectionError("https://app.getradarlab.com/api/oauth/token refresh_token=rt-secret")
    monkeypatch.setattr(ro.requests, "post", broken)
    with pytest.raises(ro.SignInError) as caught:
        ro.refresh({"client_id": "c", "refresh_token": "rt-secret"})
    assert "rt-secret" not in str(caught.value) and "could not be reached" in str(caught.value)


def test_token_lifetime_is_parsed_defensively():
    assert ro._lifetime("3600") == 3600 and ro._lifetime("abc") == 3600 and ro._lifetime(5) == 3600 and ro._lifetime(None) == 3600
