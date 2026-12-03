"""Select only the confirmed Wynk business branch and transaction day."""

from .business_dates import parse_consolidated_transaction_date
from .source_reader import normalize_selection_label


def select_wynk_mode_candidates(records):
    """Select EFT-AES and Wynk without additional business eligibility filters.

    Do not require a currency, positive credit or approved account list.
    Keep a logical input record number for later review traceability.
    Preserve record values and order without editing the source records.
    """
    return [
        row | {"_input_record": number}
        for number, row in enumerate(records, 1)
        if normalize_selection_label(row["Mode"]) == "eft-aes"
        and normalize_selection_label(row["Sub Circle Name"]) == "wynk"
    ]


def select_wynk_transactions_for_business_date(candidates, business_date):
    """Limit the selected Wynk branch to the requested transaction date.

    Use source Tran Date rather than Segregation Date or file timestamps.
    Preserve older records for their own runs instead of rewriting dates.
    Let unusable eligible dates become visible run validation failures.
    """
    return [
        row
        for row in candidates
        if parse_consolidated_transaction_date(row["Tran Date"]) == business_date
    ]
