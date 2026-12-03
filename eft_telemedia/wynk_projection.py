"""Project selected Wynk transactions using the approved source and extended formulas."""

import re
from decimal import Decimal

from .business_dates import parse_consolidated_transaction_date
from .workbook import parse_export_amount
from .wynk_lookups import (
    lookup_bank_labels_by_account_number,
    lookup_child_account_by_gl_and_currency,
    lookup_posting_gl_by_output_mode,
)
from .wynk_schema import WYNK_SOURCE_FIELDS


def require_supported_wynk_amount_processing(record):
    """Hold deferred foreign-remittance processing after business selection.

    Do not add currency restrictions to the Mode and Sub Circle selector.
    Report selected foreign currencies instead of silently applying rate one.
    Also hold INR receipts whose narration identifies a USD inward amount.
    """
    if record["Currency"].strip().upper() != "INR":
        raise ValueError("Foreign currency processing is deferred for the current Wynk scope")
    if re.search(r"\bUSD(?:\b|(?=\d))", record["Particulars"], re.IGNORECASE):
        raise ValueError("USD inward-remittance processing is deferred for the current Wynk scope")


def calculate_wynk_amount_fields(record):
    """Calculate the workbook's amount and credit-or-debit check formulas.

    Preserve blank original amounts while treating blanks as zero in arithmetic.
    Set AMT to Credit_Amt plus Debit_Amt and use rate one for supported INR.
    Compare collected INR against credit when positive, otherwise against debit.
    """
    debit = parse_export_amount(record["Debit Amount"])
    credit = parse_export_amount(record["Credit Amount"])
    debit_value, credit_value = debit or Decimal(0), credit or Decimal(0)
    amount = debit_value + credit_value
    is_credit = credit_value > 0
    fields = dict(debit=debit, credit=credit, amount=amount, rate=Decimal(1), collected_inr=amount)
    fields["check"] = amount - (credit_value if is_credit else debit_value)
    fields["side"] = "Credit" if is_credit else "Debit"
    return fields


def build_wynk_full_particulars(projected):
    """Construct the approved full Wynk description entirely from mapped fields.

    Reuse the source identifier, narration and complete reference number.
    Format the actual transaction date as DD-Mon-YY inside the description.
    Use the mapped bank label and retain the literal caret separators.
    """
    transaction_date = parse_consolidated_transaction_date(projected["date"])
    fields = (
        "EFT",
        projected["identifier"],
        f"DATE:{transaction_date:%d-%b-%y}",
        projected["description"],
        projected["reference"],
        projected["mapped_bank"],
    )
    return "^".join(fields)


def enrich_wynk_transaction_from_master(record, projected, tables):
    """Add the three independent worksheet lookup results to one projection.

    Match Child Account ID by bank GL and currency on Child Master.
    Match posting GL by mode and display labels by account on Mode&GL.
    Let mapping failures become a review result rather than inventing defaults.
    """
    projected["child_id"] = lookup_child_account_by_gl_and_currency(record, tables)
    projected["posting_gl"] = lookup_posting_gl_by_output_mode(tables)
    projected.update(lookup_bank_labels_by_account_number(record, tables))


def project_extended_wynk_transaction(record, tables):
    """Build all thirty-one fields for an eligible supported Wynk transaction.

    Copy both Entity Name and source-side LOB from consolidated LOB.
    Apply approved mappings and formulas without reading expected outputs.
    Retain dates, leading-zero identifiers and full source decimal precision.
    """
    require_supported_wynk_amount_processing(record)
    projected = {key: record[source] for key, source in WYNK_SOURCE_FIELDS.items()}
    projected.update(customer_ref="", other_ref="", mode="EFT")
    projected.update(calculate_wynk_amount_fields(record))
    enrich_wynk_transaction_from_master(record, projected, tables)
    projected["concatenation"] = "".join(
        projected[k] for k in ("entity", "account", "bank_gl", "currency")
    )
    projected["cheque"] = projected["reference"][-15:]
    projected["particulars"] = build_wynk_full_particulars(projected)
    return projected


def enrich_wynk_transactions_and_collect_review_rows(selected, tables):
    """Process every selected record without suppressing exceptional transactions.

    Return successful projections separately from rows needing client review.
    Include the logical input position and original fields with each reason.
    Preserve order and duplicate occurrences in both resulting collections.
    """
    exported, review = [], []
    for record in selected:
        try:
            exported.append(project_extended_wynk_transaction(record, tables))
        except ValueError as error:
            original = {key: value for key, value in record.items() if key != "_input_record"}
            review.append(dict(input_record=record["_input_record"], reason=str(error), **original))
    return exported, review
