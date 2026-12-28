"""Safe application logging setup.

Never log passwords, secrets, tokens, or sensitive patient information.
"""

import logging
import sys


def configure_logging(debug: bool = False) -> None:
    """Configure consistent application-wide logging format and level."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    # Prevent verbose SQL parameter logging that could expose sensitive values.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
