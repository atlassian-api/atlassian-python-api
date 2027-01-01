import logging
from urllib.parse import parse_qs


def parse_query_params(query):
    """Keep single query values as strings and repeated values as lists."""
    params = parse_qs(query, keep_blank_values=True)
    return {key: values[0] if len(values) == 1 else values for key, values in params.items()}


def get_default_logger(name):
    """Get a logger from default logging manager. If no handler
    is associated, add a default NullHandler"""

    logger = logging.getLogger(name)
    if not logger.hasHandlers():
        # If logging is not configured in the current project, configure
        # this logger to discard all logs messages. This will  avoid
        # redirecting errors to the default 'lastResort' StreamHandler
        logger.addHandler(logging.NullHandler())
    return logger
