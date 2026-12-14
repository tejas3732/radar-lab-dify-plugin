"""Shared logic for every Radar Lab tool in Dify.

Each call: work out the connection's plan, refuse a tool the plan does not have (no Radar call, no data), drop inputs
the plan does not accept, check required inputs, call Radar Lab's MCP server, then return:
  - text: Radar's ready-made Markdown table, when the answer has one (handy for AI agents)
  - json: Radar's full structured answer, unchanged, plus `plan` and, when inputs were dropped, `ignored_inputs`
  - variables `status`, `plan` and `message`, so a workflow can branch without a code step
Answers about data (found, not_found, limit_reached ...) are normal outputs. Sign-in, plan, rate-limit and outage
problems raise an error, so Dify's error handling and retry settings apply.
"""

from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

import radar_client
import tool_catalog as catalog


class PlanRequired(Exception):
    pass


def plan_message(tool: catalog.RadarTool, plan: str) -> str:
    have = catalog.PLAN_NAMES.get(plan, "this Radar Lab plan")
    if tool.plans == (catalog.FREE,):
        return (f"Market snapshot is part of Radar Lab Free. This connection uses {have}: use "
                "\"Brands in a market (Pro)\" instead.")
    if plan == catalog.FREE:
        return (f"{tool.label} needs Radar Lab Pro. This connection uses Radar Lab Free. Upgrade at "
                f"{catalog.PLANS_PAGE}, then authorize Radar Lab again in Dify and choose Pro.")
    return (f"{tool.label} needs Radar Lab Pro with a business connected. This connection uses {have}. Add your business "
            "in Radar Lab, then authorize Radar Lab again in Dify and pick that business.")


def clean_arguments(tool: catalog.RadarTool, plan: str, raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Only the inputs this plan accepts, in the types Radar expects. Returns (arguments, ignored input names)."""
    arguments, ignored = {}, []
    for param in tool.params:
        value = raw.get(param.name)
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        if plan not in param.plans:
            ignored.append(param.name)
            continue
        if param.type == "number":
            try:
                number = int(float(value))
            except (TypeError, ValueError):
                raise ValueError(f"{param.label} must be a whole number.") from None
            if param.min is not None and number < param.min or param.max is not None and number > param.max:
                low, high = param.min if param.min is not None else "", param.max if param.max is not None else ""
                raise ValueError(f"{param.label} must be between {low} and {high}.".replace("between  and", "at most").replace(" and .", " or more."))
            arguments[param.name] = number
        elif param.list_size:
            items = [item.strip() for item in str(value).split(",") if item.strip()]
            low, high = param.list_size
            if not low <= len(items) <= high:
                raise ValueError(f"{param.label} needs {low} to {high} comma-separated values.")
            if param.list_of and any(item not in param.list_of for item in items):
                raise ValueError(f"{param.label} accepts only: {', '.join(param.list_of)}.")
            arguments[param.name] = items
        elif param.type == "select":
            text = str(value).strip()
            if text not in param.options:
                raise ValueError(f"{param.label} must be one of: {', '.join(param.options)}.")
            if param.name == "takes_sponsors" and text == "repeat" and plan == catalog.FREE:
                ignored.append("takes_sponsors=repeat (Pro)")
                continue
            arguments[param.name] = int(text) if param.name == "days" else text
        else:
            arguments[param.name] = str(value).strip()[:2048]
    needed = tool.needs_one_of.get(plan)
    if needed and not any(name in arguments for name in needed):
        accepted = [name for name in needed if any(p.name == name and plan in p.plans for p in tool.params)]
        raise ValueError(f"{tool.label} needs one of: {', '.join(accepted)}.")
    return arguments, ignored


class RadarTool(Tool):
    RADAR_TOOL = ""  # set by each tool file

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage, None, None]:
        tool = catalog.BY_NAME[self.RADAR_TOOL]
        credentials = self.runtime.credentials
        token = credentials.get("access_token")
        if not token:
            raise radar_client.RadarAuthError(f"Radar Lab is not connected. {radar_client.RECONNECT}")
        plan = credentials.get("plan") or ""
        if plan not in catalog.ALL:
            # A connection made before the plan was saved: ask Radar once.
            plan = catalog.plan_from_tool_names(radar_client.list_tool_names(token))

        if plan not in tool.plans:
            yield from self._answer({"status": "plan_required", "message": plan_message(tool, plan), "plan": plan}, None, plan)
            return
        try:
            arguments, ignored = clean_arguments(tool, plan, tool_parameters)
        except ValueError as error:
            yield from self._answer({"status": "invalid", "message": str(error), "plan": plan}, None, plan)
            return

        result = radar_client.call_tool(token, tool.name, arguments)
        if result.unknown_tool:
            # Radar's plan for this connection changed since sign-in.
            yield from self._answer({"status": "plan_required", "message": plan_message(tool, catalog.FREE if plan != catalog.FREE else catalog.GLOBAL), "plan": plan}, None, plan)
            return
        if result.is_error:
            raise radar_client.RadarBusyError(str(result.data.get("message") or "Radar Lab could not answer right now."))
        data = dict(result.data)
        data.setdefault("plan", plan)
        if ignored:
            data["ignored_inputs"] = ignored
            data["ignored_inputs_reason"] = f"Not available on {catalog.PLAN_NAMES[plan]}."
        yield from self._answer(data, result.table, plan)

    def _answer(self, data: dict, table: str | None, plan: str) -> Generator[ToolInvokeMessage, None, None]:
        status = str(data.get("status") or "ok")
        message = str(data.get("message") or data.get("note") or "")
        if table:
            yield self.create_text_message(table)
        elif message:
            yield self.create_text_message(message)
        else:
            # Radar sent data only. A short line keeps the text output useful without doubling what an agent reads.
            yield self.create_text_message(f"Radar Lab answered ({status}). The full answer is in the json output.")
        yield self.create_json_message(data)
        yield self.create_variable_message("status", status)
        yield self.create_variable_message("plan", plan)
        yield self.create_variable_message("message", message)
