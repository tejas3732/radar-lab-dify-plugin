import logging
import time
from collections.abc import Mapping
from typing import Any

from werkzeug import Request

from dify_plugin import ToolProvider
from dify_plugin.config.logger_format import plugin_logger_handler
from dify_plugin.entities.oauth import ToolOAuthCredentials
from dify_plugin.errors.tool import ToolProviderCredentialValidationError, ToolProviderOAuthError

import radar_client
import radar_oauth
import tool_catalog

log = logging.getLogger("radar_lab")
log.setLevel(logging.INFO)
log.addHandler(plugin_logger_handler)


def _plan(access_token: str, previous: str = "") -> str:
    """Which Radar Lab plan this connection has, from the tools Radar lists for it. Kept as before if Radar is busy."""
    try:
        return tool_catalog.plan_from_tool_names(radar_client.list_tool_names(access_token))
    except (radar_client.RadarBusyError, radar_client.RadarAuthError, radar_client.RadarPlanError):
        return previous


def _credentials(tokens: dict, plan: str) -> ToolOAuthCredentials:
    return ToolOAuthCredentials(
        credentials={**{k: tokens[k] for k in ("access_token", "refresh_token", "client_id")}, "plan": plan},
        expires_at=int(time.time()) + tokens["expires_in"],
    )


class RadarLabProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        if not credentials.get("access_token"):
            raise ToolProviderCredentialValidationError("Sign in to Radar Lab with Authorize.")

    def _oauth_get_authorization_url(self, redirect_uri: str, system_credentials: Mapping[str, Any]) -> str:
        try:
            url = radar_oauth.authorization_url(system_credentials.get("connection_key"), redirect_uri)
        except radar_oauth.SignInError as error:
            raise ToolProviderOAuthError(str(error)) from None
        log.info("sign-in link created")
        return url

    def _oauth_get_credentials(
        self, redirect_uri: str, system_credentials: Mapping[str, Any], request: Request
    ) -> ToolOAuthCredentials:
        try:
            tokens = radar_oauth.exchange_code(system_credentials.get("connection_key"), redirect_uri, request.args)
        except radar_oauth.SignInError as error:
            log.info("sign-in refused: %s", error)
            raise ToolProviderOAuthError(str(error)) from None
        plan = _plan(tokens["access_token"])
        log.info("sign-in complete (%s)", tool_catalog.PLAN_NAMES.get(plan, "plan checked on first use"))
        return _credentials(tokens, plan)

    def _oauth_refresh_credentials(
        self, redirect_uri: str, system_credentials: Mapping[str, Any], credentials: Mapping[str, Any]
    ) -> ToolOAuthCredentials:
        try:
            tokens = radar_oauth.refresh(dict(credentials))
        except radar_oauth.SignInError as error:
            log.info("renewal refused: %s", error)
            raise ToolProviderOAuthError(str(error)) from None
        plan = _plan(tokens["access_token"], str(credentials.get("plan") or ""))
        log.info("renewal complete (refresh token rotated)")
        return _credentials(tokens, plan)
