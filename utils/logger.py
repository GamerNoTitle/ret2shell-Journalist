"""Configure application logging explicitly at startup, not on import."""

import logging


def configure_logging():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
