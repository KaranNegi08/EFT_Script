"""Coordinate the scoped Wynk branch and persist outputs plus review evidence."""

import csv
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .master_reader import read_wynk_master_tables
from .pipeline import register_output_run, write_run_manifest
from .source_reader import read_consolidated_csv
from .wynk_projection import enrich_wynk_transactions_and_collect_review_rows
from .wynk_schema import WYNK_REQUIRED_COLUMNS
from .wynk_selection import select_wynk_mode_candidates, select_wynk_transactions_for_business_date
from .wynk_workbook import save_extended_wynk_workbook


def write_wynk_review_report(path, review, source_columns):
    """Write selected transactions held for review with their original values.

    Include the logical source record number and specific failure reason.
    Preserve identifiers as CSV text and keep an explicit header when empty.
    Keep review rows separate from the final thirty-one-column workbook.
    """
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["input_record", "reason", *source_columns])
        writer.writeheader()
        writer.writerows(review)


def publish_wynk_workbook_and_review(run_dir, business_date, exported, review, columns):
    """Publish the valid output and selected-record review report together.

    Name the workbook using the selected transaction business date.
    Keep duplicate source occurrences and all original eligible date values.
    Return the published paths for the persistent run manifest and console.
    """
    output = run_dir / f"Wynk -DUMMY EFT CHQ AS ON_{business_date:%d-%b-%Y}.xlsx"
    report = run_dir / "wynk_transactions_requiring_review.csv"
    save_extended_wynk_workbook(output, exported)
    write_wynk_review_report(report, review, columns)
    return dict(output_file=str(output.resolve()), review_file=str(report.resolve()))


def summarize_wynk_run_counts(records, candidates, selected, exported, review):
    """Reconcile every selected record to either export or review processing.

    Separate business/date exclusions from rows selected but not exportable.
    Include review reasons so deferred foreign processing stays visible.
    Preserve exact transaction counts without deduplicating source occurrences.
    """
    return dict(
        input_rows=len(records),
        business_candidates=len(candidates),
        selected_rows=len(selected),
        exported_rows=len(exported),
        review_rows=len(review),
        excluded_rows=len(records) - len(selected),
        excluded_other_business_dates=len(candidates) - len(selected),
        review_reason_counts=dict(Counter(row["reason"] for row in review)),
    )


def execute_wynk_export_stage(source, business_date, child_master, run_dir):
    """Read source and master snapshots before mapping the selected Wynk branch.

    Select solely by EFT-AES, Wynk and the chosen transaction business date.
    Enrich supported records and hold exceptional selected rows for review.
    Record both input checksums without opening client expected-output files.
    """
    records, checksum = read_consolidated_csv(source, WYNK_REQUIRED_COLUMNS)
    tables = read_wynk_master_tables(child_master)
    candidates = select_wynk_mode_candidates(records)
    selected = select_wynk_transactions_for_business_date(candidates, business_date)
    exported, review = enrich_wynk_transactions_and_collect_review_rows(selected, tables)
    columns = list(records[0]) if records else sorted(WYNK_REQUIRED_COLUMNS)
    paths = publish_wynk_workbook_and_review(run_dir, business_date, exported, review, columns)
    summary = summarize_wynk_run_counts(records, candidates, selected, exported, review)
    summary.update(
        status="completed", **paths, input_sha256=checksum, master_sha256=tables.checksum
    )
    return summary


def run_standalone_wynk_pipeline(source, business_date, outputs_dir, child_master):
    """Execute a standalone Wynk invocation with durable success or failure state.

    Register a new run so historical outputs are never replaced.
    Persist missing-input or master-setup errors as well as export failures.
    Keep reviewed records visible while allowing valid selected rows to export.
    """
    run_dir, manifest = register_output_run(Path(outputs_dir), business_date, Path(source))
    manifest.update(component="wynk", child_master=str(Path(child_master).resolve()))
    try:
        arguments = (Path(source), business_date, Path(child_master), run_dir)
        manifest.update(execute_wynk_export_stage(*arguments))
    except Exception as error:
        manifest.update(status="failed", error=str(error))
        raise
    finally:
        manifest["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        write_run_manifest(run_dir, manifest)
    return manifest
