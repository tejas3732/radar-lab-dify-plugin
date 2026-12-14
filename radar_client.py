"""Calls Radar Lab's existing MCP server: one stateless JSON-RPC request per call, no session, no new backend.

Errors become short, plain messages that never contain a token, code or key.
"""

import json

import requests

import radar_oauth

PROTOCOL_VERSION = "2025-06-18"
TIMEOUT_SECONDS = 90  # some Radar answers take 15-20 s; Dify's own tool timeout still applies
RECONNECT = "In Dify, open Integrations > Tools > Radar Lab and authorize again."


class RadarAuthError(Exception):
    """The access token was refused (expired, signed out or disconnected)."""


class RadarPlanError(Exception):
    """Radar Lab refused the account's plan (for example a Pro plan that lapsed)."""


class RadarBusyError(Exception):
    """Rate limited or temporarily unavailable; worth retrying later."""


def _post(access_token: str, method: str, params: dict) -> dict:
    try:
        response = requests.post(
            radar_oauth.MCP_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
                "MCP-Protocol-Version": PROTOCOL_VERSION,
            },
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            timeout=TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.Timeout:
        raise RadarBusyError("Radar Lab took too long to answer. Try again in a minute.") from None
    except requests.RequestException:
        raise RadarBusyError("Radar Lab could not be reached. Try again in a minute.") from None

    if response.status_code == 401:
        raise RadarAuthError(f"Radar Lab sign-in expired or was disconnected. {RECONNECT}")
    if response.status_code == 403:
        body = _json(response)
        if body.get("error") == "upgrade_required":
            raise RadarPlanError(body.get("error_description") or "This Radar Lab plan no longer includes AI apps.")
        if body.get("error") == "temporarily_unavailable":
            raise RadarBusyError(body.get("error_description") or "Radar Lab is unavailable right now. Try again later.")
        raise RadarAuthError(f"Radar Lab refused this connection. {RECONNECT}")
    if response.status_code == 429:
        wait = response.headers.get("Retry-After")
        raise RadarBusyError(f"Radar Lab is limiting requests right now. Try again in {wait + ' seconds' if wait else 'a minute'}.")
    if response.status_code >= 500:
        raise RadarBusyError("Radar Lab could not answer right now. Try again in a minute.")
    if response.status_code != 200:
        raise RadarBusyError(f"Radar Lab answered with an unexpected status ({response.status_code}).")
    return _rpc_body(response)


def _json(response) -> dict:
    try:
        body = response.json()
        return body if isinstance(body, dict) else {}
    except ValueError:
        return {}


def _rpc_body(response) -> dict:
    """The JSON-RPC message, whether Radar answered with JSON or a one-event stream."""
    if "text/event-stream" in response.headers.get("Content-Type", ""):
        for line in response.text.splitlines():
            if line.startswith("data:"):
                try:
                    return json.loads(line[5:].strip())
                except ValueError:
                    break
        raise RadarBusyError("Radar Lab sent an answer the plugin could not read.")
    body = _json(response)
    if not body:
        raise RadarBusyError("Radar Lab sent an answer the plugin could not read.")
    return body


def list_tool_names(access_token: str) -> set[str]:
    body = _post(access_token, "tools/list", {})
    tools = (body.get("result") or {}).get("tools") or []
    return {tool.get("name") for tool in tools if isinstance(tool, dict) and tool.get("name")}


class ToolResult:
    def __init__(self, data: dict, table: str | None, is_error: bool, unknown_tool: bool):
        self.data, self.table, self.is_error, self.unknown_tool = data, table, is_error, unknown_tool


def call_tool(access_token: str, name: str, arguments: dict) -> ToolResult:
    body = _post(access_token, "tools/call", {"name": name, "arguments": arguments})
    if body.get("error"):
        message = str(body["error"].get("message") or "")
        # The MCP SDK refuses a tool the connection's server does not register (a plan without it).
        unknown = "not found" in message.lower() or body["error"].get("code") == -32602 and name in message
        return ToolResult({"status": "error", "message": message[:300]}, None, True, unknown)
    result = body.get("result") or {}
    texts = [c.get("text", "") for c in result.get("content") or [] if isinstance(c, dict) and c.get("type") == "text"]
    data = result.get("structuredContent")
    if not isinstance(data, dict):
        try:
            data = json.loads(texts[-1]) if texts else {}
        except ValueError:
            data = {"message": texts[-1][:500] if texts else ""}
        if not isinstance(data, dict):
            data = {"result": data}
    is_error = bool(result.get("isError"))
    unknown = is_error and "not found" in (texts[-1].lower() if texts else "")
    table = texts[0] if len(texts) > 1 else None
    return ToolResult(data, table, is_error, unknown)
