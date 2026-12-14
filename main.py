import logging

from dify_plugin import DifyPluginEnv, Plugin


class _NoPayloadLogs(logging.Filter):
    """Defence in depth for remote debugging. The SDK's remote-debug reader can log incoming messages in full
    ("Received event ... data: ..." at INFO, and the raw line when one fails to parse), which would include sign-in
    codes, the connection key and tokens. A normal Dify install does not use that reader. Drop those records anywhere
    under dify_plugin.core.server; other status lines are kept."""

    BLOCKED = ("Received event", "An error occurred while parsing the data", "Failed to parse message")

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            text = record.getMessage()
        except Exception:  # a record that cannot even be rendered is dropped rather than risked
            return False
        text = text.lstrip("\x1b[0123456789;m")
        return not (text.startswith(self.BLOCKED) or " data: " in text)


def _guard_sdk_loggers() -> None:
    """A logger's filter only sees records logged on that exact logger, so add it to every SDK logger and handler."""
    guard = _NoPayloadLogs()
    for name in list(logging.root.manager.loggerDict):
        if name.startswith("dify_plugin"):
            logger = logging.getLogger(name)
            if guard not in logger.filters:
                logger.addFilter(guard)
            for handler in logger.handlers:
                handler.addFilter(guard)
    for handler in logging.getLogger().handlers:
        handler.addFilter(guard)


_guard_sdk_loggers()
plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=120))
_guard_sdk_loggers()  # loggers created while the plugin starts

if __name__ == "__main__":
    plugin.run()
