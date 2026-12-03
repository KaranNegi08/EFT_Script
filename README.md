# Mobility, Telemedia and Wynk EFT

Standalone entry point for the Mobility/Telemedia and extended Wynk branches. It is not yet called by the common BRS/subscriber-refund worker. All mappings are implemented in Python; client expected outputs are used only by separate verification utilities.

## Rules

- Read the consolidated CSV supplied through `--input`; client example outputs are not runtime inputs.
- Select INR, Mode EFT and Sub Circle Name MO or B&T. Full names Mobility/Telemedia remain supported; MOB is excluded.
- Keep only transactions whose source `Tran Date` equals the chosen business date.
- Default business date: the previous calendar day in India. A run on 25 November selects 24 November transactions.
- Override `--business-date YYYY-MM-DD` for testing or historical processing.
- Export 13 mapped columns in one `EFT` sheet, translating MO/B&T to Mobility/Telemedia.
- Generate one provisional six-digit random Id per workbook. Preserve original dates, identifiers, blanks and amount precision.
- Create a separate run folder and manifest for every invocation; never overwrite earlier runs.

## Install

```powershell
python -m pip install -r requirements.txt
```

## Run

From this folder, provide actual input and output paths:

```powershell
python main.py --input "C:\path\to\inr_consolidated_transactions.csv" --outputs-dir "C:\path\to\shared_data\outputs\eft" --business-date 2026-11-24
```

Omit `--business-date` for the normal previous-day selection. Select a consolidated input containing the intended day's transactions; the command does not discover or generate BRS statements. An input containing several dates is filtered to the chosen day.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Extended Wynk branch

```powershell
python main.py --component wynk --input "C:\path\to\consolidated_transactions.csv" --child-master "C:\path\to\Child Master.xlsx" --business-date 2026-11-24 --outputs-dir "C:\path\to\shared_data\outputs\eft"
```

Selection is exactly source Mode `EFT-AES`, Sub Circle Name `Wynk` and the selected `Tran Date`. No currency, credit-side or account-allowlist filter is added to selection.

The runtime workbook supplies two worksheets only:

- `Child Master`: match `GL Code` plus `C. CODE` to retrieve `FX External Account No`.
- `Mode&GL`: match output Mode EFT to posting GL, and Account NO to mapped Bank Name, Circle and LOB.

The output has 31 columns on `Dummy Data`, excluding Remarks and unnamed provenance columns. Column C copies consolidated LOB. Particulars uses the full EFT/identifier/date/narration/reference/mapped-bank construction. The check is `IF(Credit_Amt>0,Collected_INR-Credit_Amt,Collected_INR-Debit_Amt)`.

Missing or ambiguous mappings, invalid amounts and deferred foreign/USD-remittance cases go to `wynk_transactions_requiring_review.csv`; valid selected rows continue. The manifest records source and master checksums and reconciles selected, exported and reviewed counts. E-Collect, manual additions, foreign conversion and remitter enrichment are not implemented here.

The output filename uses the selected transaction business date. The example labelled 25 November contains five bank-derived rows dated 24 November; run with `--business-date 2026-11-24` to validate those records. Expected-output comparison is not part of normal processing.

See `docs/EFT_Meeting_Understanding_2026-12-02.md` for mappings, decisions, pending rules and comparison evidence.
