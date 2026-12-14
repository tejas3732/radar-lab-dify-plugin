"""Offline tests for the 16 tools: plan rules, input cleaning, outputs and error handling, against a fake Radar Lab."""

import importlib
import json
import pathlib
import sys

import pytest
import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import gen_tools  # noqa: E402
import radar_client  # noqa: E402
import tool_base  # noqa: E402
import tool_catalog as catalog  # noqa: E402

# Radar's real tool lists per plan (Radar Lab tools/list per plan, 14 Dec 2026).
SERVER_TOOLS = {
    catalog.FREE: {"radar_brand_sponsorships", "radar_search_newsletters", "radar_newsletter_details", "radar_market_snapshot"},
    catalog.GLOBAL: {"radar_brand_sponsorships", "radar_newsletter_details", "radar_search_newsletters", "radar_market_sponsors",
                     "radar_compare_brands", "radar_company_intelligence", "radar_related_advertisers", "radar_brand_events",
                     "radar_brand_mentions", "radar_company_news"},
}
SERVER_TOOLS[catalog.BUSINESS] = SERVER_TOOLS[catalog.GLOBAL] | {
    "radar_sponsor_picks", "radar_competitor_gaps", "radar_whats_new", "radar_fresh_finds", "radar_checkin"}


class FakeResponse:
    def __init__(self, status, body=None, headers=None, text=None):
        self.status_code, self._body, self.headers = status, body, headers or {"Content-Type": "application/json"}
        self.text = text if text is not None else json.dumps(body)

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


@pytest.fixture
def radar(monkeypatch):
    """A fake MCP server that serves each plan's real tool list and records every call."""
    state = {"plan": catalog.FREE, "calls": [], "reply": None}

    def post(url, headers=None, json=None, timeout=None, allow_redirects=True):
        assert allow_redirects is False, "tool calls must never follow redirects"
        state["calls"].append(json)
        if state["reply"]:
            return state["reply"]
        if json["method"] == "tools/list":
            return FakeResponse(200, {"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": n} for n in sorted(SERVER_TOOLS[state["plan"]])]}})
        name = json["params"]["name"]
        if name not in SERVER_TOOLS[state["plan"]]:
            return FakeResponse(200, {"jsonrpc": "2.0", "id": 1, "result": {"isError": True, "content": [{"type": "text", "text": f"MCP error -32602: Tool {name} not found"}]}})
        data = {"status": "found", "echo": json["params"]["arguments"]}
        return FakeResponse(200, {"jsonrpc": "2.0", "id": 1, "result": {
            "content": [{"type": "text", "text": "| Newsletter |\n|---|"}, {"type": "text", "text": "{}"}], "structuredContent": data}})

    monkeypatch.setattr(radar_client.requests, "post", post)
    return state


def run(file, params, plan=catalog.FREE, token="at-test"):
    module = importlib.import_module(f"tools.{file}")
    cls = next(v for v in vars(module).values() if isinstance(v, type) and issubclass(v, tool_base.RadarTool) and v is not tool_base.RadarTool)
    tool = cls.from_credentials({"access_token": token, "plan": plan})
    out = {"text": [], "json": [], "vars": {}}
    for message in tool._invoke(params):
        kind = message.type.value
        if kind == "text":
            out["text"].append(message.message.text)
        elif kind == "json":
            out["json"].append(message.message.json_object)
        elif kind == "variable":
            out["vars"][message.message.variable_name] = message.message.variable_value
    return out


# --- catalog matches Radar and the generated files ---

def test_catalog_matches_server_tool_lists():
    for plan, names in SERVER_TOOLS.items():
        assert {t.name for t in catalog.TOOLS if plan in t.plans} == names, plan
    assert len(catalog.TOOLS) == 16


def test_generated_files_are_up_to_date():
    for path, text in gen_tools.render().items():
        assert (ROOT / path).read_text() == text, f"{path} is stale: run scripts/gen_tools.py"


def test_plan_detection_from_tool_names():
    for plan, names in SERVER_TOOLS.items():
        assert catalog.plan_from_tool_names(names) == plan


# --- plan rules ---

@pytest.mark.parametrize("tool", [t for t in catalog.TOOLS])
def test_every_tool_refuses_plans_without_it_and_never_calls_radar(radar, tool):
    for plan in catalog.ALL:
        if plan in tool.plans:
            continue
        radar["calls"].clear()
        out = run(tool.file, {"company": "Semrush", "market": "AI", "companies": "a, b", "newsletter": "x"}, plan)
        assert out["vars"]["status"] == "plan_required" and radar["calls"] == []
        assert out["json"][0]["status"] == "plan_required" and "Radar Lab" in out["vars"]["message"]
        assert set(out["json"][0]) == {"status", "message", "plan"}  # no data at all


def test_free_drops_pro_only_inputs_and_says_so(radar):
    out = run("brand_sponsorships", {"company": "Semrush", "limit": 20, "cursor": "abc"}, catalog.FREE)
    assert out["json"][0]["echo"] == {"company": "Semrush"}
    assert out["json"][0]["ignored_inputs"] == ["limit", "cursor"]
    out = run("search_newsletters", {"keywords": "SEO", "takes_sponsors": "repeat", "min_subscribers": 1000}, catalog.FREE)
    assert out["json"][0]["echo"] == {"keywords": "SEO"}


def test_pro_keeps_pro_inputs_in_radar_types(radar):
    radar["plan"] = catalog.BUSINESS
    out = run("company_intelligence", {"company": "Granola", "sections": "identity, signals", "days": "180"}, catalog.BUSINESS)
    assert out["json"][0]["echo"] == {"company": "Granola", "sections": ["identity", "signals"], "days": 180}
    out = run("compare_brands", {"companies": "Attio, hubspot.com, Notion"}, catalog.BUSINESS)
    assert out["json"][0]["echo"] == {"companies": ["Attio", "hubspot.com", "Notion"]}
    out = run("brand_sponsorships", {"company": "Semrush", "limit": "20"}, catalog.BUSINESS)
    assert out["json"][0]["echo"] == {"company": "Semrush", "limit": 20}


def test_global_needs_a_brand_where_radar_does(radar):
    radar["plan"] = catalog.GLOBAL
    for file in ("brand_events", "brand_mentions", "company_news", "market_sponsors"):
        out = run(file, {}, catalog.GLOBAL)
        assert out["vars"]["status"] == "invalid" and radar["calls"] == []
    radar["plan"] = catalog.BUSINESS
    assert run("brand_events", {"scope": "competitors"}, catalog.BUSINESS)["vars"]["status"] == "found"


def test_global_ignores_business_only_inputs(radar):
    radar["plan"] = catalog.GLOBAL
    out = run("brand_mentions", {"company": "Notion", "scope": "competitors", "days": 30}, catalog.GLOBAL)
    assert out["json"][0]["echo"] == {"company": "Notion"} and out["json"][0]["ignored_inputs"] == ["scope", "days"]


@pytest.mark.parametrize("params, message", [
    ({"companies": "only-one"}, "2 to 4"),
    ({"companies": "a,b,c,d,e"}, "2 to 4"),
])
def test_list_inputs_are_checked(radar, params, message):
    radar["plan"] = catalog.GLOBAL
    out = run("compare_brands", params, catalog.GLOBAL)
    assert out["vars"]["status"] == "invalid" and message in out["vars"]["message"]


def test_out_of_range_and_bad_select_values_are_refused(radar):
    radar["plan"] = catalog.BUSINESS
    assert run("sponsor_picks", {"limit": 500}, catalog.BUSINESS)["vars"]["status"] == "invalid"
    assert run("fresh_finds", {"label": "nope"}, catalog.BUSINESS)["vars"]["status"] == "invalid"
    assert run("company_intelligence", {"company": "x", "sections": "identity,secrets"}, catalog.BUSINESS)["vars"]["status"] == "invalid"
    assert radar["calls"] == []


def test_plan_changed_since_sign_in(radar):
    # Saved as Pro, but Radar now serves Free (plan lapsed and reconnected, or the saved plan is stale).
    radar["plan"] = catalog.FREE
    out = run("related_advertisers", {"company": "Semrush"}, catalog.GLOBAL)
    assert out["vars"]["status"] == "plan_required"


def test_missing_plan_is_detected_once(radar):
    radar["plan"] = catalog.BUSINESS
    out = run("checkin", {}, "")
    assert out["vars"]["status"] == "found" and out["vars"]["plan"] == catalog.BUSINESS
    assert [c["method"] for c in radar["calls"]] == ["tools/list", "tools/call"]


# --- outputs ---

def test_outputs_table_json_and_variables(radar):
    out = run("market_snapshot", {"market": "AI"}, catalog.FREE)
    assert out["text"] == ["| Newsletter |\n|---|"]
    assert out["json"][0]["status"] == "found" and out["json"][0]["plan"] == catalog.FREE
    assert out["vars"] == {"status": "found", "plan": "free", "message": ""}


def test_data_statuses_are_normal_outputs(radar):
    radar["reply"] = FakeResponse(200, {"jsonrpc": "2.0", "id": 1, "result": {
        "content": [{"type": "text", "text": "{}"}], "structuredContent": {"status": "limit_reached", "message": "3 new companies a day."}}})
    out = run("brand_sponsorships", {"company": "Semrush"}, catalog.FREE)
    assert out["vars"]["status"] == "limit_reached" and out["vars"]["message"] == "3 new companies a day."
    assert out["text"] == ["3 new companies a day."]


def test_data_only_answers_still_have_a_text_line(radar):
    radar["reply"] = FakeResponse(200, {"jsonrpc": "2.0", "id": 1, "result": {
        "content": [{"type": "text", "text": "{}"}], "structuredContent": {"status": "available"}}})
    out = run("market_snapshot", {"market": "AI"}, catalog.FREE)
    assert out["text"] == ["Radar Lab answered (available). The full answer is in the json output."]


def test_event_stream_answers_are_read(radar):
    body = {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "{}"}], "structuredContent": {"status": "found"}}}
    radar["reply"] = FakeResponse(200, None, {"Content-Type": "text/event-stream"}, f"event: message\ndata: {json.dumps(body)}\n\n")
    assert run("brand_sponsorships", {"company": "Semrush"}, catalog.FREE)["vars"]["status"] == "found"


# --- errors: raised (so Dify's retry and error branches apply), never with secrets ---

@pytest.mark.parametrize("reply, kind, words", [
    (FakeResponse(401, {"error": "invalid_token"}), radar_client.RadarAuthError, "authorize again"),
    (FakeResponse(403, {"error": "upgrade_required", "error_description": "Radar Lab Pro in AI apps needs an active Radar Lab Pro plan."}), radar_client.RadarPlanError, "Pro plan"),
    (FakeResponse(403, {"error": "temporarily_unavailable", "error_description": "Radar Lab Free in AI apps is paused right now."}), radar_client.RadarBusyError, "paused"),
    (FakeResponse(302, None, {"Location": "https://evil.example/"}, text=""), radar_client.RadarBusyError, "unexpected status"),
    (FakeResponse(429, {"error": "Rate limit exceeded"}, {"Retry-After": "30"}), radar_client.RadarBusyError, "30 seconds"),
    (FakeResponse(502, None, text="Bad gateway"), radar_client.RadarBusyError, "Try again"),
    (FakeResponse(200, {"jsonrpc": "2.0", "id": 1, "result": {"isError": True, "content": [{"type": "text", "text": "Radar Lab could not load this right now. Try again in a minute."}]}}), radar_client.RadarBusyError, "could not load"),
])
def test_http_and_tool_errors(radar, reply, kind, words):
    radar["reply"] = reply
    with pytest.raises(kind) as caught:
        run("brand_sponsorships", {"company": "Semrush"}, catalog.FREE, token="at-SECRET-TOKEN")
    assert words in str(caught.value) and "SECRET" not in str(caught.value)


def test_timeouts_and_network_errors_are_plain(monkeypatch):
    def slow(*args, **kwargs):
        raise requests.Timeout("Bearer at-SECRET-TOKEN")
    monkeypatch.setattr(radar_client.requests, "post", slow)
    with pytest.raises(radar_client.RadarBusyError) as caught:
        run("brand_sponsorships", {"company": "Semrush"}, catalog.FREE, token="at-SECRET-TOKEN")
    assert "too long" in str(caught.value) and "SECRET" not in str(caught.value)


def test_not_connected():
    with pytest.raises(radar_client.RadarAuthError):
        run("brand_sponsorships", {"company": "Semrush"}, catalog.FREE, token="")


# --- packaging ---

def test_secrets_and_local_files_are_never_packaged():
    ignore = (ROOT / ".difyignore").read_text().split()
    for entry in (".env", ".connection-key", ".venv/", "tests/", ".git/", "scripts/"):
        assert entry in ignore
