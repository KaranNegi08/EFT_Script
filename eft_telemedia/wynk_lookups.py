"""Resolve the confirmed worksheet mappings and reject ambiguous matches."""


def find_one_complete_mapping(rows, criteria, required, label):
    """Find exactly one complete row matching all supplied lookup fields.

    Ignore label case and outer spaces without shortening account numbers.
    Reject missing or multiple matches rather than selecting an arbitrary row.
    Report incomplete mapped values so affected transactions can be reviewed.
    """
    matches = find_matching_master_rows(rows, criteria)
    if len(matches) != 1:
        raise ValueError(f"{label}: expected one mapping for {criteria}, found {len(matches)}")
    if any(not matches[0][field] for field in required):
        raise ValueError(f"{label}: incomplete values at worksheet row {matches[0]['_master_row']}")
    return matches[0]


def find_matching_master_rows(rows, criteria):
    """Compare complete lookup fields without choosing or modifying matches.

    Keep every matching worksheet row so ambiguity remains detectable.
    Normalize only case and outer spaces on comparison values.
    Preserve account-number zeros and punctuation during account lookups.
    """
    return [
        row
        for row in rows
        if all(
            row[name].strip().casefold() == value.strip().casefold()
            for name, value in criteria.items()
        )
    ]


def lookup_child_account_by_gl_and_currency(record, tables):
    """Resolve Child Account ID using the confirmed GL and currency pair.

    Match Bank GL Code against GL Code on the Child Master worksheet.
    Match source currency against its C. CODE column for disambiguation.
    Return FX External Account No without using the concatenated output key.
    """
    criteria = {"GL Code": record["Bank GL Code"], "C. CODE": record["Currency"]}
    matched = find_one_complete_mapping(
        tables.child_rows, criteria, ("FX External Account No",), "Child Master"
    )
    return matched["FX External Account No"]


def lookup_posting_gl_by_output_mode(tables):
    """Read the posting GL from the Mode&GL mode mapping table.

    Use the agreed output mode EFT rather than the source EFT-AES label.
    Require an unambiguous nonblank posting GL value.
    Keep this lookup separate from source bank GL and Child Account ID.
    """
    matched = find_one_complete_mapping(tables.mode_rows, {"Mode": "EFT"}, ("GL",), "Mode&GL mode")
    return matched["GL"]


def lookup_bank_labels_by_account_number(record, tables):
    """Resolve the extended bank label, circle and LOB by source account.

    Use the Account NO table on the Mode&GL worksheet.
    Preserve leading zeros and require the complete account string.
    Return mapped labels without overwriting the directly copied source fields.
    """
    required = ("Bank Name", "Circle", "LOB")
    matched = find_one_complete_mapping(
        tables.account_rows, {"Account NO": record["Account Number"]}, required, "Mode&GL account"
    )
    return {
        "mapped_bank": matched["Bank Name"],
        "mapped_circle": matched["Circle"],
        "mapped_lob": matched["LOB"],
    }
