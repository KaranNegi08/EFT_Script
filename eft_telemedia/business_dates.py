"""Select a business day's transactions independently of file arrival dates."""

from datetime import datetime, timedelta, timezone

INDIA_TIMEZONE = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")


def previous_india_business_date(now=None):
    """Use the previous India calendar day for a normal daily invocation.

    Convert the clock instant to India time before subtracting one day.
    Accept an aware test instant to verify midnight and month boundaries.
    Keep explicit historical CLI dates independent of the current clock.
    """
    instant = now if now is not None else datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError("The processing clock must include its timezone")
    return instant.astimezone(INDIA_TIMEZONE).date() - timedelta(days=1)


def parse_consolidated_transaction_date(value):
    """Read the source Tran Date for business-day selection.

    Accept the BRS DD-Mon-YYYY format and unambiguous ISO dates.
    Reject missing or invalid eligible dates rather than choosing another field.
    Return a date without rewriting the original output cell value.
    """
    for date_format in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), date_format).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid EFT source Tran Date: {value!r}")
