# EFT flows mappings and run guide

Confirmed implementation as of 3 December 2026. One standalone entry point, `EFT_Script/main.py`, runs either branch. The BRS → EFT → subscriber-refund automatic integration is not implemented yet: currently, provide an existing consolidated CSV explicitly. Expected client outputs are used only for separate comparison, never for generation.

## 1. Shared inputs dates and storage

| Item | Current location or convention |
| --- | --- |
| Consolidated input | `shared_data/outputs/brs/<BRS run>/output/inr_consolidated_transactions.csv`, supplied through `--input` |
| Wynk runtime master | `shared_data/inputs/MO_EFT/input_docs/Child Master.xlsx`, supplied through `--child-master`; only `Child Master` and `Mode&GL` worksheets are read |
| EFT output root | Supplied through `--outputs-dir`; normally `shared_data/outputs/eft/` |
| New run folder | `<business-date>_<UTC timestamp>_<unique suffix>/`; every invocation creates a new folder and preserves older runs |
| Business date | `--business-date YYYY-MM-DD`; defaults to yesterday in India. A 25 November invocation defaults to 24 November transactions |
| Row date selection | Source `Tran Date` must equal the business date; arrival date, file timestamps and Segregation Date do not select transactions |
| Output dates | Preserve source transaction and segregation date values. The business date names the output file |
| Cell types | Account/reference/identifier/BU/GL fields are Excel text. Amounts are numeric, preserve supplied precision and use plain decimal notation; source blanks remain blank |

Paths are explicit CLI inputs, not filename regex discovery. Input CSV headers are validated. Invalid eligible dates or source/master setup errors fail the run and are recorded in its manifest. Case and outer spaces are ignored for selection labels. Source order and duplicate occurrences are preserved.

## 2. MO EFT for Mobility and Telemedia

### Flow

```mermaid
flowchart TD
    A["Existing BRS consolidated CSV and business date"] --> B["Validate CSV structure"]
    B --> C{"INR and Mode = EFT?"}
    C -->|No| X["Exclude from this branch"]
    C -->|Yes| D{"Sub Circle = MO or B&T?"}
    D -->|No| X
    D -->|Yes| E{"Tran Date = business date?"}
    E -->|No| X
    E -->|Yes| F["Map MO to Mobility; B&T to Telemedia"]
    F --> G["Apply 13-column mapping and one random workbook Id"]
    G --> H["Publish combined Excel and run manifest"]
```

Full source names `Mobility`/`Telemedia` are also accepted for sample compatibility. `MOB` and `BNT` are excluded. No credit-only filter or additional amount-side eligibility rule is applied. Invalid selected amounts fail this branch; there is no separate MO review CSV.

### Column mapping in output order

| # | Output column | Consolidated source or formula |
| ---: | --- | --- |
| 1 | Bank | Bank Name |
| 2 | Business | Sub Circle Name: MO → Mobility; B&T → Telemedia |
| 3 | Id | One random six-digit integer, 100000–999999, repeated across the workbook; provisional |
| 4 | AccountNumber | Account Number |
| 5 | TranDate | Tran Date |
| 6 | Particulars | Particulars |
| 7 | Reference No | Reference No |
| 8 | Debit Amount | Debit Amount |
| 9 | Credit Amount | Credit Amount |
| 10 | Mode | Mode |
| 11 | Circle | Bank Circle Name |
| 12 | UniCodeIdentifier | UniCodeIdentifier, unchanged |
| 13 | Segregation Date | Segregation Date, unchanged |

No new UTR or amount calculation is performed. The unnamed client filename column is excluded. Output: `MO EFT-Statement_DD-Mon-YYYY.xlsx`, one `EFT` sheet with 13 columns, plus `run_manifest.json`.

## 3. EFT-AES for Wynk

### Flow

```mermaid
flowchart TD
    A["Existing consolidated CSV and business date"] --> B["Validate source and runtime mapping sheets"]
    B --> C{"Mode = EFT-AES and Sub Circle = Wynk?"}
    C -->|No| X["Exclude from this branch"]
    C -->|Yes| D{"Tran Date = business date?"}
    D -->|No| X
    D -->|Yes| E["Selected Wynk transaction"]
    E --> F{"Supported INR; no deferred USD inward case?"}
    F -->|No| R["Review CSV with original row and reason"]
    F -->|Yes| G["Child Master: GL Code plus Currency to Child Account ID"]
    G --> H["Mode&GL: Mode to posting GL; Account Number to display fields"]
    H --> I{"All required mappings unique and complete; amounts valid?"}
    I -->|No| R
    I -->|Yes| J["Apply 31-column mapping and formulas"]
    J --> K["Publish extended Wynk Excel"]
    K --> M["Run manifest: selected = exported plus review"]
    R --> M
```

Only Mode, Sub Circle and business date select records. Currency and mapping exceptions are handled **after selection**, not silently discarded. No account allowlist or debit/credit-side filter is added. Missing/ambiguous/incomplete mappings, invalid amounts and deferred foreign/USD-remittance cases go to review while valid rows continue.

### Column mapping and formulas in output order

Letters identify positions because several headers repeat. `Source` means consolidated CSV; Excel formulas below describe calculations performed in Python. Blank amounts count as zero only in calculations.

| Position | Output column | Source or formula |
| --- | --- | --- |
| A | Entity Name | Source LOB |
| B | Bank Name | Source Bank Name |
| C | LOB | Source LOB; explicitly **not** Sub Circle Name |
| D | Circle | Source Bank Circle Name |
| E | BU | Source Bank BU Code |
| F | GL Code | Source Bank GL Code |
| G | Account Number | Source Account Number |
| H | Bank Currency | Source Currency, unchanged |
| I | Date | Source Tran Date, unchanged |
| J | Description | Source Particulars |
| K | Customer Ref | Blank |
| L | Bank_ref | Complete source Reference No |
| M | Other Ref | Blank |
| N | Debit_Amt | Source Debit Amount |
| O | Credit_Amt | Source Credit Amount |
| P | Mode | Literal EFT |
| Q | UniCodeIdentifier | Source UniCodeIdentifier; no new identifier |
| R | Segregation Date | Source Segregation Date, unchanged |
| S | Concatinate | `=A2&G2&F2&H2`; output field, not Child Account lookup key |
| T | Child Account id | `Child Master`: source Bank GL Code + Currency → GL Code + C. CODE; return FX External Account No |
| U | Particulars | Full Wynk formula below |
| V | chq no | `=RIGHT(L2,15)`; shorter references remain complete |
| W | GL Code | `Mode&GL`: Mode EFT → GL |
| X | Bank Name | `Mode&GL`: Account NO → Bank Name |
| Y | Circle | `Mode&GL`: Account NO → Circle |
| Z | LOB | `Mode&GL`: Account NO → LOB |
| AA | AMT | `=O2+N2` |
| AB | Rate | 1 for currently supported INR processing |
| AC | Collected amount in INR | `=AA2*AB2` |
| AD | Check | `=IF(O2>0,AC2-O2,AC2-N2)` |
| AE | Debit/Credit | `=IF(O2>0,"Credit","Debit")` |

Full Wynk Particulars:

```excel
="EFT^"&Q2&"^DATE:"&TEXT(I2,"dd-mmm-yy")&"^"&J2&"^"&L2&"^"&X2
```

Master comparisons ignore case/outer spaces. Account lookup uses the complete text account number, preserving zeros; no bank-name or shortened-account fallback is used. Only one complete mapping is accepted. No child IDs, posting GLs or mapped bank labels are hardcoded from expected outputs.

### Output files

| File | Contents |
| --- | --- |
| `Wynk -DUMMY EFT CHQ AS ON_DD-Mon-YYYY.xlsx` | One `Dummy Data` sheet, exactly 31 columns; no Remarks or unnamed provenance column |
| `wynk_transactions_requiring_review.csv` | Selected rows not exported, original source fields, logical input record number and reason; header retained when empty |
| `run_manifest.json` | Input/master paths and checksums, business date, counts, output paths and final success/failure status |

The client sample is named 25 November, but its five bank-derived transactions are dated **24 November**. Our filename follows transaction business date, so those rows generate a 24 November file. Its other 61 rows are E-Collect/manual additions outside this branch. The five comparable rows match 30 of 31 fields; C intentionally uses the newer confirmed source LOB instead of the older sample's Wynk value.

## 4. Pending confirmations and deferred work

| Item | Current decision and what remains |
| --- | --- |
| MO workbook Id | Six-digit random value per workbook; client to confirm final generation and rerun policy. Random values are not guaranteed unique across workbooks |
| Downstream file format | Current outputs are `.xlsx`; confirm whether the receiving system requires `.xls` or `.xlsb` |
| Automatic integration | Deferred: detect successful date-specific BRS output, then coordinate BRS → EFT → refund. Current command neither discovers nor waits for new BRS files |
| Manual corrections and UI | Deferred: upload corrected historical transactions, include them in a later run, preserve dates, and agree duplicate/retry controls |
| USD/foreign remittance | Deferred: narration parsing, rate/rounding/tolerance and remitter sourcing; selected affected rows currently go to review |
| E-Collect and other AES | Deferred, separate scope; do not generate these rows from the client expected-output workbook |
| Email delivery | Deferred: recipients and automatic output dispatch/retry settings |

Runtime generation needs no mapping-example document or expected client output. Client examples in `shared_data/inputs/MO_EFT/input_docs/`—MO EFT, TM-EFT and Wynk dummy files dated 25 November—are comparison-only. The actual `Child Master.xlsx` remains a required Wynk runtime input.

## 5. Run from the current entry point

PowerShell, using our existing 18 November BRS run as an example. Replace input path/date together for another run.

```powershell
$projectRoot = 'C:\Users\BigOh-Sohail\Documents\airtelbrsproject'
Set-Location "$projectRoot\backend_service\components\EFT-Telemedia\EFT_Script"
python -m pip install -r requirements.txt
$brsCsv = "$projectRoot\shared_data\outputs\brs\0002\output\inr_consolidated_transactions.csv"
$eftOutputs = "$projectRoot\shared_data\outputs\eft"
```

**MO EFT — Mobility and Telemedia**

```powershell
python main.py --component mobility-telemedia --input "$brsCsv" --business-date 2026-11-18 --outputs-dir "$eftOutputs"
```

**Extended Wynk EFT-AES**

```powershell
$childMaster = "$projectRoot\shared_data\inputs\MO_EFT\input_docs\Child Master.xlsx"
python main.py --component wynk --input "$brsCsv" --child-master "$childMaster" --business-date 2026-11-18 --outputs-dir "$eftOutputs"
```

Omit `--business-date` to use yesterday in India. The supplied CSV must contain that day's transactions; other dates are excluded. Every invocation creates a fresh output run folder. No expected-output comparison runs automatically.

**Tests:** `python -m unittest discover -s tests -v`. Current baseline: **37 tests passing**, including both branches, business dates, lookups, formulas and review handling.
