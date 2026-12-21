import logging


class RefererHostFormatter(logging.Formatter):
    """
    Appends referer_host to records that carry it, such as the "logout via GET" log, so the host reaches
    the output. The stock formatter only prints the fields named in its format string and drops extras.
    Records without the attribute, from the same logger, are formatted unchanged.
    """

    def format(self, record):
        line = super().format(record)
        if hasattr(record, "referer_host"):
            line = f"{line} referer_host={record.referer_host}"
        return line
