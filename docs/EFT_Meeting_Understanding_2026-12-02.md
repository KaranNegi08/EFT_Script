# EFT processing understanding and decisions for review

Meeting: 2 December 2026. Status: draft for Sohail and client review before implementation.

Updated: 3 December 2026. Two standalone branches are implemented: Mobility/Telemedia (13 columns) and bank-derived Wynk (31 columns). Both read an explicitly selected consolidated CSV and transaction business date. Wynk additionally reads the actual Child Master workbook. E-Collect, non-Wynk AES, manual additions, USD-remittance processing and email delivery remain outside the implemented scope.

The EFT component will transform selected consolidated bank transactions into the formats required by downstream teams. Mobility and Telemedia will share one output. The meeting also covered an AES/Wynk flow, additional master lookups, inward USD remittances, and manually supplied additions. These requirements are recorded separately below so approval of the simple EFT mapping does not silently approve unresolved AES rules.

## 1. Sources and scope

Meeting source: `BRS discussion  ( EFT ).docx`, supplied from Downloads. Times below refer to positions in that recording, not clock times.

The four supplied workbooks are in `shared_data/inputs/MO_EFT/input_docs/`:

| File | Role |
| --- | --- |
| `Console statement.xlsx` | Sample consolidated bank transactions used to understand selection and mapping. In production, consolidated output from BRS is the upstream source. |
| `Field Mapping-EFT.xlsx` | Requirements/examples: `MO TM EFT` gives Mobility/Telemedia mapping; `Bank Statement` contains sample source rows; `AES` illustrates the extended mapping. |
| `MO EFT-Statement_25-Nov-2026.xls` | Existing client Mobility output example for validation. |
| `TM-EFT Statement_25-Nov-2026.xls` | Existing client Telemedia output example for validation. |
| `Wynk -DUMMY EFT CHQ AS ON_25-Nov-2026.xls` | Client extended output example: 45 E-Collect rows, 16 manually added rows and five bank-derived rows. Comparison only. |
| `Child Master.xlsx` | Runtime workbook: Child Master provides GL/currency-to-child-ID mapping; Mode&GL provides mode-to-posting-GL and account-to-display-label mappings. A hash-identical copy of the supplied Downloads workbook is retained here. Other sheets in this workbook are examples, not runtime transaction inputs. |

Mapping and example workbooks explain the requirements; they must not become daily reference dependencies merely because they were used to establish the rules. Persistent masters and actual output templates are distinct runtime inputs where needed.

The standalone Mobility/Telemedia CSV mapper and Excel exporter are implemented under `eft_telemedia/`, with an independent `main.py` entry point. Existing BRS and subscriber refund processing and their common entry point remain unchanged. The MO/B&T business mappings are confirmed and implemented; integration remains a later step.

## 2. Mobility and Telemedia flow

1. Receive a successfully generated consolidated bank statement from BRS.
2. Select INR transactions with `Mode = EFT` and `Sub Circle Name = MO` or `B&T`. The full labels Mobility and Telemedia remain accepted for client sample compatibility.
3. Map the selected columns into the common 13-column layout below.
4. Combine both businesses into one sheet in one output, retaining their respective Business values.
5. Validate record counts, amounts and field preservation, then produce the agreed output file.

Keep the column mapping in Python code; do not read the field-mapping workbook or client output examples during normal processing. Manual additions will be a later stage after their rules are confirmed.

Sources: meeting 1:22–18:43; `Field Mapping-EFT.xlsx`, `MO TM EFT!C1:O4`.

The filename must retain the agreed `MO EFT-Statement_` base, even though the output contains both Mobility and Telemedia. By default, the business date is yesterday in India: processing on 25 November selects 24 November transactions and names the file for 24 November. An explicit `--business-date` selects a historical date for both filtering and naming. The definitive client file extension is pending; standalone output currently uses `.xlsx`.

EFT creation should begin after consolidation completes. The client indicated this activity is more time-sensitive than subscriber refund; the final execution priority will be confirmed separately. Sending outputs by email and recipient configuration will be discussed later. Sources: meeting 18:21–21:07.

## 3. Mobility and Telemedia column mapping

The supplied mapping specifies these **13 columns in this order**. Copy existing source values unless a separate rule is explicitly approved.

| Output column | Consolidated source | Rule |
| --- | --- | --- |
| Bank | Bank Name | Copy the source bank name. |
| Business | Sub Circle Name | Map MO to Mobility and B&T to Telemedia. Full source names Mobility/Telemedia remain supported. MOB and BNT are excluded. |
| Id | Generated | Approved provisional rule: generate one random six-digit integer (100000–999999) per workbook and repeat it on all transaction rows. This is not a transaction reference or a guaranteed globally unique number. The definitive client formula remains pending; reruns generate a fresh random Id. |
| AccountNumber | Account Number | Preserve the source identifier, including its leading zeros. |
| TranDate | Tran Date | Copy the actual source transaction date. Do not derive it by subtracting a day from Segregation Date. |
| Particulars | Particulars | Copy the source narration. |
| Reference No | Reference No | Copy the source reference. |
| Debit Amount | Debit Amount | Copy the source amount. |
| Credit Amount | Credit Amount | Copy the source amount. |
| Mode | Mode | Copy the selected EFT mode. |
| Circle | Bank Circle Name | Copy the source circle. |
| UniCodeIdentifier | UniCodeIdentifier | Reuse the source identifier; do not generate a new BRS UTR here. |
| Segregation Date | Segregation Date | Copy the source date unchanged, including for historical manual additions. |

The client examples also have a populated **14th column with no header**, containing the old output filename. Per the decision on 3 December 2026, **exclude this column**. The combined output must contain exactly the 13 named columns above.

### Standalone implementation decisions confirmed on 3 December

- Process INR only. USD and other currencies are excluded by this component; it performs no currency conversion.
- Include every row matching Mode EFT and the eligible business, regardless of debit/credit side. Do not add a credit-only filter.
- Ignore case and outer spaces when selecting Mode, Currency and business labels. Preserve narration, identifiers and source dates. Emit canonical Business labels Mobility/Telemedia.
- Store account numbers, reference numbers and UniCodeIdentifier as Excel text. Amounts are numeric with their supplied decimal places, and source blank amounts remain blank; this stage adds no rounding rule.
- Generate an `.xlsx` workbook with one `EFT` sheet and 13 columns. The client's definitive downstream file extension is still pending; `.xlsx` is the current standalone test format.
- Supply source CSV and output root through explicit command arguments. Business date defaults to yesterday in India and can be overridden with `--business-date YYYY-MM-DD`. Select only eligible transactions whose source `Tran Date` equals that date; do not select by Segregation Date, email arrival or file modification time. Preserve both original date values in the output. The operator must still supply the intended consolidated CSV; automatic BRS run discovery is not implemented here.
- Create a new dated run directory on every invocation; preserve earlier runs. Store the workbook and `run_manifest.json`, including source path/checksum, counts, provisional Id and any processing error.
- Do not deduplicate or reorder source transactions in this mapping stage. No manual additions, AES/Wynk processing, scheduler or automatic email delivery are implemented here.

### Confirmed BRS business labels

The existing run `0002` INR output has 611 EFT rows with Sub Circle Name `MO` and 301 with `B&T`, rather than literal Mobility/Telemedia. Examples: CSV line 5989, ICICI account `004605000509`, is `MO`; CSV line 6603, ICICI account `000705018117`, is `B&T`. BRS maps this field from the GL master LOB. The supplied client console instead contains the full names directly.

On 3 December 2026, account-number comparisons found that all 21 accounts in the client Mobility output are labelled MO in the BRS run's GL Master snapshot; all nine client Telemedia accounts are labelled B&T. Twelve Mobility and four Telemedia accounts also occur in the current BRS INR output, consistently under these labels. The client samples and current BRS input cover different dates, so this establishes business-label correspondence rather than transaction equality.

Sohail confirmed using **MO and B&T**. The selector now maps MO to Mobility and B&T to Telemedia. It retains support for the full names in client examples, ignores case/outer spaces, and excludes MOB and BNT. The four MOB accounts in the current output do not occur in either client EFT sample and currently have no EFT transactions.

## 4. What the samples contain

`Console statement.xlsx`, `Sheet1`, has 1,491 populated transaction rows:

| Mode | Sub Circle Name | Rows |
| --- | --- | ---: |
| EFT | Mobility | 812 |
| EFT | Telemedia | 341 |
| EFT-AES | AES | 307 |
| EFT | AES | 26 |
| EFT-AES | Wynk | 5 |
| **Total** | | **1,491** |

All sample rows are INR with zero Debit Amount. No narration contains USD. The sample therefore does not establish debit-side eligibility or test inward USD parsing.

The simple selection above yields **1,153 rows** before manual additions. The supplied Mobility example has **819 rows**, and the Telemedia example has **341 rows**. Seven Mobility output identifiers are absent from the console; all Telemedia output identifiers occur there. This is a coverage check by `UniCodeIdentifier`, not a completed comparison of every output field.

The seven extra Mobility rows are on account `0035304002`, at Excel rows 256–260, 262 and 264. Their identifiers are `153C251126140253`, `153C251126140254`, `153C251126140255`, `153C251126140256`, `153C251126140257`, `153C251126140259`, and `153C251126140261`. On 3 December, Sohail confirmed these seven rows were added manually. They cannot be generated from the supplied console and are not evidence of a selection defect.

Most console transactions are dated 25 November with Segregation Date 26 November. Five Wynk rows are dated 24 November with Segregation Date 25 November. The supplied console is therefore not a single-business-date test set.

## 5. Wynk implementation and deferred AES scope

Sources: meeting 24:03–1:06:33; `Field Mapping-EFT.xlsx`, `AES!C1:AI4`.

- Confirmed selection for the implemented branch: Mode EFT-AES, Sub Circle Name Wynk and selected source Tran Date. No account allowlist, bank GL eligibility or amount-side filter is added. Non-Wynk AES is deferred; the 26 plain-EFT AES examples do not enter this branch.
- Populate the Bank Credit area in the supplied master/template workflow, enrich the selected records, and produce the required dummy EFT format. Intermediate copy/paste steps demonstrate the calculation flow; they do not by themselves require separately delivered intermediate workbooks.
- Final column T: match consolidated Bank GL Code and Currency to GL Code and C. CODE in the **Child Master worksheet**; retrieve FX External Account No. Currency disambiguation was explicitly confirmed after discovering different INR/USD IDs for the same GL. Concatinate is an output field, not this lookup key. Missing, ambiguous or incomplete selected-row mappings go to review.
- The sample extended layout contains source fields, lookup fields and calculated fields. Source fields include entity/LOB, bank, circle, BU, GL, account, currency, dates, narration, reference, debit/credit, mode and identifier. `Customer Ref` and `Other Ref` are shown without source values.
- Enrichment includes Child Account id, downstream GL Code, mapped Bank Name, Circle and LOB, amount, rate, collected INR amount, a check, Debit/Credit and a description.
- Missing, ambiguous or incomplete required mappings are reported in a separate review CSV. Valid rows continue to export. Source date and currency values are not rewritten to manufacture a mapping.
- Final AES/Wynk output count, filenames and extension need confirmation. The discussion initially separates Wynk and other AES records, then permits combining them. Do not infer a final split from old sample filenames.

### Description examples and date discrepancy

The illustrated AES description is:

`DATE:<date>^<source Particulars>^<Reference No>^<mapped bank label>`

The illustrated Wynk description is:

`EFT^<UniCodeIdentifier>^DATE:<transaction date>^<source Particulars>^<Reference No>^<mapped bank label>`

The full Wynk construction was confirmed and is implemented. The actual Child Master workbook was found in `Downloads/input_docs 2/input_docs/Child Master.xlsx` and copied unchanged into the EFT input folder. Its DUMMY AES and Wynk sheet contains a shorter description formula, but the explicitly approved full Wynk construction takes precedence. Non-Wynk description rules remain deferred.

The older mapping workbook links Date to Segregation Date. The meeting, new Child Master formulas and final Wynk example support the actual transaction date; implemented column I copies Tran Date, while column R independently copies Segregation Date. No subtraction or replacement is performed on either field.

### Inward USD remittances

The meeting describes a separate narration-based handling rule: identify USD in Particulars, extract the USD amount between `USD` and the `@`/rate marker, extract the rate after that marker, set the applicable currency to USD and populate USD amount, rate and collected INR amount. This must not silently reuse BRS daily FX conversion rules.

Remitter name may require another source matched by reference; it is currently added manually in the demonstrated process. The client will supply a source or approve an interim handling approach. The discussion treats this as a pending control; export eligibility with missing remitter information needs explicit confirmation. No supplied console row exercises this case.

E-collect was explicitly deferred to a later discussion. It is a separate input flow and is not part of the present EFT scope.

## 6. Manual additions for missed transactions

Source: meeting 1:11:09–1:20:35, especially the final clarification at 1:19:18–1:19:54.

- The client will supply missed or incorrectly classified transactions in a separate input using consolidated-statement fields.
- Append those supplied records to the current EFT processing after applying the appropriate Mobility/Telemedia/AES/Wynk mapping.
- Do not search all historical consolidated files to rediscover these transactions. The manual file supplies the required records directly, even if they are several months old.
- Preserve their original Tran Date and Segregation Date. Creating today's EFT file does not change either date.
- Example: today's console selects 16 eligible EFT rows and the client supplies four previously missed rows; the output should contain 20 eligible rows, subject to agreed duplicate controls.
- The conversation mentions correcting Mode but also states that historical consolidated statements will not change. The precise scope of a Mode override must be confirmed before implementation.
- Manual-input naming, delivery timing, required columns, duplicate/repeat-run rules, handling an absent file, and routing override rules remain to be agreed.

## 7. Decisions needed before coding

| Area | Confirmation needed |
| --- | --- |
| Generated Id | Provisional shared six-digit random workbook Id implemented. Definitive client formula and final rerun behavior remain pending. |
| BRS business abbreviations | Confirmed and implemented: MO → Mobility; B&T → Telemedia. MOB and BNT are excluded. |
| Output layout | Exactly 13 mapped fields; the unnamed filename column is excluded. Confirm sheet name and date/amount formatting. Preserve identifier leading zeros with text cells. |
| File format and date | Confirm actual `.xls`, `.xlsx` or `.xlsb` format, final filename spelling, and business-date naming for historical/manual runs. Changing an extension alone is not conversion. |
| Eligibility | Implemented: Mobility/Telemedia uses INR + EFT + MO/B&T; Wynk uses EFT-AES + Wynk. Both apply source Tran Date and preserve duplicates. Wynk selected rows needing deferred processing go to review. |
| Other AES selection | Deferred; no additional AES account/subcircle branch is implemented. |
| Child Master | Implemented GL Code + C. CODE lookup returning FX External Account No. Mode&GL supplies posting GL and account display fields. Missing/ambiguous selected mappings are reported, with valid rows continuing. |
| Extended formulas | Full Wynk description, source LOB at C, source Tran Date at I, RIGHT(reference,15), credit+debit AMT, rate one for supported INR, and the confirmed IF check are implemented. Other AES/FS formulas are deferred. |
| USD inward | Confirm supported narration formats, precision, amount/rate validation, remitter source and whether incomplete rows must be withheld. |
| Manual additions | Confirm Mode override scope, filename, ingestion cutoff, duplicate identity, overlap with automatic rows, resubmission and absent-file behavior. |
| Output delivery | Confirm recipients and dispatch/retry rules later. No email sending is authorized by this draft. |
| Execution priority | Confirm BRS → EFT → refund order and whether missing optional inputs should hold a branch. |

## 8. Implementation and validation stages after approval

1. Confirm the simple output contract, Id rule and eligibility before writing selectors/exporters.
2. Implement Mobility/Telemedia selection and mapping in independent components with source traceability.
3. Test counts and field preservation against the supplied examples, reporting manual additions separately.
4. Add approved manual-input handling and duplicate controls; test repeated submissions and historical dates.
5. Implement AES/Wynk after receiving the actual master, templates and confirmed formulas.
6. Test USD inward parsing and missing remitter/mapping cases using representative inputs.
7. Integrate with the common backend entry point after component validation; keep client examples out of runtime dependencies.

## 9. Client email draft

**Subject: EFT discussion summary and files for end-to-end validation**

Hi Team,

As discussed, our understanding is:

- EFT transactions for Mobility and Telemedia will be combined into one MO EFT statement using the shared column mapping.
- Transaction Date, Segregation Date and UniCodeIdentifier will be retained from the consolidated statement.
- Missed transactions supplied separately will be included in the next applicable EFT output without searching historical statements or changing their dates.
- AES/Wynk processing will use the relevant child-account mapping and template formulas. USD inward-remittance and remitter details remain subject to confirmation.

Please share a complete input set for one common business date—Liquidize account statements, FX rates and BAL/BHL/DTH MIS files—along with the corresponding expected consolidated, subscriber refund and EFT outputs for end-to-end validation.

For the EFT flow, please also share the child master, final dummy output template and manual-addition template discussed, and confirm the generated Id rule and output file format. Existing unchanged files need not be resent.

Please review the above understanding and let us know of any corrections.

Regards,
Sohail Khan

## 10. Standalone execution and verification

From the workspace root, run this separately from the common backend:

```powershell
python .\backend_service\components\EFT-Telemedia\EFT_Script\main.py `
  --input ".\shared_data\outputs\brs\0002\output\inr_consolidated_transactions.csv" `
  --business-date 2026-11-18 `
  --outputs-dir ".\shared_data\outputs\eft"
```

The Python environment needs `openpyxl`, already included in backend dependencies. No new production dependency was added. The input workbook examples are not opened by this command.

Omit `--business-date` for normal previous-day processing in India. For historical testing, supply the business date explicitly; the original transaction and segregation dates are not changed.

Run component tests from `backend_service/components/EFT-Telemedia/EFT_Script/` with `python -m unittest discover -s tests -v`.

Verification on 3 December 2026:

- All 18 component tests pass, including MO/B&T mapping, MOB/BNT exclusion, mixed-date selection, invalid eligible-date failure reporting, India midnight boundaries, month/year/leap-day boundaries and historical overrides. Ruff lint and formatting checks pass. Application functions have at most 12 body lines excluding docstrings, with explanatory docstrings.
- A temporary CSV fixture extracted from the client sample console produced 1,153 rows: 812 Mobility and 341 Telemedia. Every output field was checked across all exported rows; amounts were compared numerically. This fixture is for verification, not a runtime input dependency.
- After the confirmed alias change, a standalone CLI run against the actual run `0002` INR CSV read 11,448 rows and exported **912 transactions: 611 Mobility and 301 Telemedia**. It excluded 10,536 rows outside the agreed filter. All 13 fields were verified across all 912 output rows, and the source checksum was unchanged.
- Current output: `shared_data/outputs/eft/2026-11-18_20261203T055857194190Z_68483c29/MO EFT-Statement_18-Nov-2026.xlsx`, with its `run_manifest.json` beside it. This workbook uses provisional Id `132225` on every exported row. Earlier standalone test artifacts remain under `backend_service/tmp/eft_validation_2026-12-03/`; the earlier header-only test predates the approved alias mapping.
- Both available stored USD outputs (`0001` and `0002`) contain 58 rows each and no rows with Mode EFT, including none for Mobility/Telemedia or the MO/B&T labels. This finding applies to these stored outputs, not unseen future files.

### Comparison with client EFT outputs for 25 November

A separate standalone run used a temporary CSV extraction of the supplied `Console statement.xlsx`; it did not regenerate BRS from raw Liquidize/FX inputs. The original input and client example workbooks were unchanged. Output: `shared_data/outputs/eft/2026-11-25_20261203T060717384431Z_cd2b0ff1/MO EFT-Statement_25-Nov-2026.xlsx`.

The comparison ignored provisional `Id` and the unnamed client filename column. It compared the other 12 fields, with dates compared by calendar value and amounts numerically, preserving exact text and identifier values. Numeric reference zero is reported as `0`, rather than the XLS reader's floating representation `0.0`. Duplicate occurrences were counted individually; row position was not treated as transaction identity.

| Business | Client rows | Generated rows | Exact matches across 12 fields | Matched transactions with a field difference | Client rows absent from console |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mobility | 819 | 812 | 794 | 18 | 7 |
| Telemedia | 341 | 341 | 341 | 0 | 0 |
| Total | 1,160 | 1,153 | 1,135 | 18 | 7 |

- All 341 Telemedia rows match across every compared column.
- The 18 Mobility field differences are only in `Reference No`, for account `000705024075`: client output contains numeric zero; the supplied console and generated output are blank. The other 11 compared fields match. Example: identifier `174I251126140940`, Credit Amount 5,800. No zero-filling rule was added.
- Seven Mobility rows for account `0035304002` occur in the client output but are absent from the full supplied console, not merely excluded by the EFT selector. Their identifiers are listed in section 4. Sohail confirmed these were manually added; the automation correctly does not invent those rows.
- Every generated transaction has a corresponding client transaction; there are no additional generated transactions after accounting for the 18 reference-only differences. There are no debit/credit amount, account, mode, narration or date differences for those corresponding transactions.

The output run's `comparison/` directory contains business/account summaries, exact matches, both sets of rows without exact matches, per-field differences, the seven client transactions absent from the console, and `comparison_summary.json`. The report's 25 client rows without an exact match comprise the seven absent transactions plus the 18 reference-only differences; the 18 generated rows without an exact match are those same reference-only cases.

### Independence from client expected outputs

Rechecked on 3 December: the standalone entry point reads only the CSV specified by `--input`. Selection rules, column mappings and workbook generation are implemented in Python. The field-mapping workbook and client expected outputs helped establish and verify requirements during development; they are not loaded by the processing code. The comparison utility is separate under `backend_service/tmp/` and is not called by the component entry point.

Removing or replacing client expected-output files therefore does not affect generation. New valid consolidated inputs are processed using the same code-defined rules. Repeating an identical input with the same business date preserves mapped transaction values, but the provisional random workbook Id and new run directory can differ. All 18 component tests also pass using isolated temporary CSV inputs without client example workbooks.

### Code location and standalone boundary

All EFT application code, the entry point, tests, dependency/lint settings and this document now reside in `backend_service/components/EFT-Telemedia/EFT_Script/`. Its existing Git repository was preserved. `main.py` is the sole application entry point there; `eft_telemedia/` owns the modular rules and exporter. Shared inputs and historical generated outputs remain at their existing shared-data paths.

The future production order is BRS consolidation, then EFT, then subscriber refund for the relevant business-day inputs. Sohail confirmed that EFT must remain standalone for now, so this change does not integrate it into the common worker or modify BRS/refund processing. Later manual-addition support must preserve supplied historical dates; it is not part of the current daily automatic selector.

### Extended AES and Wynk mapping decisions confirmed on 3 December

These decisions are implemented for the scoped bank-derived Wynk format. Later confirmations below supersede the earlier GL-only lookup proposal:

- Column C, LOB: copy the consolidated statement's LOB, not Sub Circle Name. This takes precedence over the Wynk example containing Wynk in that position.
- Column T, Child Account id: match GL Code plus C. CODE (currency) in the Child Master worksheet. The later currency disambiguation decision supersedes GL-only lookup. Do not substitute Concatinate as this lookup's key.
- Column AD, Check: use `=IF(O2>0,AC2-O2,AC2-N2)`, where O is source Credit_Amt, N is source Debit_Amt and AC is calculated Collected amount in INR.
- Exclude the unnamed final provenance column from the generated extended output.
- The detailed description construction discussed around 34:51–40:27 comprises EFT/Mode, the existing unique identifier, actual source transaction date, source narration, full reference and mapped bank label. The shorter non-Wynk description shown in the mapping workbook is an example, not proof that a separate description formula was verbally approved for every non-Wynk account. Confirm that distinction before coding the final description rules.

## 11. Implemented extended Wynk contract

Use the same standalone `main.py` with `--component wynk`. Default Mobility/Telemedia commands remain unchanged. The common BRS/refund worker has not been modified.

### Runtime inputs and processing

1. Read only the specified consolidated CSV and snapshot its checksum.
2. Select Mode EFT-AES and Sub Circle Name Wynk, ignoring case/outer spaces, then filter source Tran Date to the chosen business date. Retain duplicate occurrences; no currency, credit-side or account-allowlist eligibility filter is added.
3. Read the actual Child Master and Mode&GL mapping worksheets from the specified runtime workbook. The other transaction/example sheets are not read.
4. Map supported selected records. Missing, ambiguous or incomplete lookups, invalid amounts and deferred foreign/USD-remittance processing become review rows with original source values and a reason. Valid records continue.
5. Generate the 31-column Dummy Data workbook, a review CSV and a run manifest. The manifest reconciles selected rows to exported plus reviewed rows and records both input checksums. Missing-input/master setup failures are recorded as failed runs.

### Complete column mapping

| Position | Header | Implemented source or formula |
| --- | --- | --- |
| A | Entity Name | Consolidated LOB |
| B | Bank Name | Consolidated Bank Name |
| C | LOB | Consolidated LOB, as explicitly confirmed; not Sub Circle Name |
| D | Circle | Consolidated Bank Circle Name |
| E | BU | Consolidated Bank BU Code, text |
| F | GL Code | Consolidated Bank GL Code, text |
| G | Account Number | Consolidated Account Number, text with zeros preserved |
| H | Bank Currency | Consolidated Currency, unchanged |
| I | Date | Consolidated Tran Date, unchanged |
| J | Description | Consolidated Particulars, unchanged |
| K | Customer Ref | Blank |
| L | Bank_ref | Complete consolidated Reference No, text |
| M | Other Ref | Blank |
| N | Debit_Amt | Consolidated Debit Amount; source blank remains blank |
| O | Credit_Amt | Consolidated Credit Amount; source blank remains blank |
| P | Mode | EFT, the approved normalized output mode |
| Q | UniCodeIdentifier | Existing consolidated UniCodeIdentifier; no new identifier is generated |
| R | Segregation Date | Consolidated Segregation Date, unchanged |
| S | Concatinate | A + G + F + H, without separators; output field only |
| T | Child Account id | Child Master: GL Code + C. CODE matched to source bank GL + currency; return FX External Account No |
| U | Particulars | EFT^Q^DATE:DD-Mon-YY^J^L^X, using source transaction date I |
| V | chq no | RIGHT(L,15); retain the complete string if shorter |
| W | GL Code | Mode&GL: Mode EFT → GL |
| X | Bank Name | Mode&GL: Account NO → Bank Name |
| Y | Circle | Mode&GL: Account NO → Circle |
| Z | LOB | Mode&GL: Account NO → LOB |
| AA | AMT | O + N; blanks count as zero only in arithmetic |
| AB | Rate | 1 for supported INR processing |
| AC | Collected amount in INR | AA × AB |
| AD | Check | IF(O>0,AC-O,AC-N) |
| AE | Debit/Credit | IF(O>0,"Credit","Debit"), from the actual worksheet formula |

Remarks and unnamed provenance columns are excluded. Posting GL and mapped display labels come from Mode&GL, not Child Master. The approved full Wynk Particulars formula takes precedence over the shorter formula inside the supplied workbook. Selected non-INR or USD inward cases are reported as deferred; this branch does not perform their conversion or remitter enrichment. Account lookups use the complete text account number with outer spaces ignored; no bank-name or shortened-account fallback is introduced.

Identifiers and GL/BU values are literal Excel text; amounts are numeric, retain source precision and use plain decimal formats. All calculated values are generated in Python. No client output cells, cached example formulas, Remarks or manually corrected output values are copied into generated workbooks.

### Run and verification

From EFT_Script:

```powershell
python main.py --component wynk --input "C:\path\to\consolidated_transactions.csv" --child-master "C:\path\to\Child Master.xlsx" --business-date 2026-11-24 --outputs-dir "C:\path\to\shared_data\outputs\eft"
```

The full suite now has **37 passing tests**: 18 existing Mobility/Telemedia/date tests and 19 new Wynk tests. Ruff lint and formatting pass. Application function bodies remain at most 12 lines excluding explanatory docstrings. Tests use temporary consolidated CSVs and mapping workbooks with only Child Master and Mode&GL, proving no expected-output sheets are required.

The sample console supplies five EFT-AES/Wynk bank-derived transactions dated **24 November 2026**. The standalone run exported all five, with zero review rows:

`shared_data/outputs/eft/2026-11-24_20261203T104704094093Z_b8f00591/Wynk -DUMMY EFT CHQ AS ON_24-Nov-2026.xlsx`

The client example filename is dated 25 November, but its corresponding bank-derived rows are dated 24 November. The generated filename follows the chosen transaction business date. Comparison checked all 31 columns against client rows 52–56 by their existing identifiers:

- All five corresponding transactions match in **30 of 31 fields**: 150 matching cells.
- The five remaining cells are column C only: generated Xtelify Ltd versus older client sample Wynk. Generated C intentionally follows the newer confirmed consolidated-LOB rule; no output was manually corrected to force agreement.
- The other 61 client rows are 45 E-Collect and 16 manually added transactions, outside this branch's current scope.
- Detailed transaction and field-difference CSVs and a JSON summary are in this run's comparison directory. Comparison is a separate development utility and is not invoked during processing.
