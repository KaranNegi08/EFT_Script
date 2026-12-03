"""Read an immutable CSV snapshot while preserving identifier strings."""

import csv
import hashlib
import io

from .business_dates import parse_consolidated_transaction_date
from .schema import BUSINESS_LABELS, REQUIRED_COLUMNS


def read_consolidated_csv(path, required_columns=None):
    """Load the exact CSV bytes used by this invocation.

    Decode UTF-8 with optional BOM and preserve all cells as strings.
    Validate the header and reject structurally broken transaction rows.
    Return the records and checksum together for run traceability.
    """
    content = path.read_bytes()
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")), strict=True)
    validate_source_columns(reader.fieldnames, required_columns)
    records = [row for row in reader if any(value for value in row.values())]
    for row in records:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Consolidated CSV contains a row with missing or extra fields")
    return records, hashlib.sha256(content).hexdigest()


def validate_source_columns(columns, required_columns=None):
    """Require the consolidated fields consumed by EFT processing.

    Reject a missing header or duplicated source column names.
    Allow unrelated BRS columns because this component uses a projection.
    Report missing names before any transaction can be exported.
    """
    if not columns or len(columns) != len(set(columns)):
        raise ValueError("Consolidated CSV needs a header without duplicate columns")
    required = REQUIRED_COLUMNS if required_columns is None else required_columns
    missing = required - set(columns)
    if missing:
        raise ValueError(f"Missing consolidated columns: {', '.join(sorted(missing))}")


def normalize_selection_label(value):
    """Normalize labels solely for selecting the agreed records.

    Ignore outer spaces and uppercase or lowercase differences.
    Do not alter punctuation, narration, dates or account identifiers.
    Return a comparable label without changing the source record.
    """
    return value.strip().casefold()


def select_inr_mobility_and_telemedia(records, business_date):
    """Select eligible INR EFT transactions for exactly one business date.

    Match source Tran Date rather than arrival or Segregation Date.
    Preserve original order, repeated transactions and source date text.
    Exclude older and newer records without changing their dates.
    """
    return [
        row
        for row in select_inr_eft_business_candidates(records)
        if parse_consolidated_transaction_date(row["Tran Date"]) == business_date
    ]


def select_inr_eft_business_candidates(records):
    """Find approved INR EFT business records before applying the date filter.

    Include both debit-side and credit-side records under the agreed filter.
    Preserve input order and repeated source transactions without deduplication.
    Return only records satisfying currency, mode and business conditions.
    """
    return [
        row
        for row in records
        if normalize_selection_label(row["Currency"]) == "inr"
        and normalize_selection_label(row["Mode"]) == "eft"
        and normalize_selection_label(row["Sub Circle Name"]) in BUSINESS_LABELS
    ]
