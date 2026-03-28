import logging
from pythonjsonlogger import jsonlogger


CONFIGURED = False


def configure_logging() -> None:
    global CONFIGURED
    if CONFIGURED:
        return

    handler = logging.StreamHandler()
    formatter = jsonlogger.JsonFormatter("%(asctime)s %(name)s %(levelname)s %(message)s")
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    root.addHandler(handler)

    CONFIGURED = True
