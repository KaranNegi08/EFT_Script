"""Register and execute a standalone EFT run without changing BRS artifacts."""

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .source_reader import (
    read_consolidated_csv,
    select_inr_eft_business_candidates,
    select_inr_mobility_and_telemedia,
)
from .workbook import generate_provisional_workbook_id, save_combined_eft_workbook


def register_output_run(outputs_dir, business_date, source):
    """Create a distinct run directory before reading or mapping transactions.

    Keep previous runs intact using a timestamp and independent run suffix.
    Record the selected source path and business date for audit purposes.
    Return the new directory and initial manifest without altering the input.
    """
    started = datetime.now(timezone.utc)
    run_id = f"{business_date.isoformat()}_{started:%Y%m%dT%H%M%S%fZ}_{uuid4().hex[:8]}"
    run_dir = outputs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest = dict(
        status="started",
        business_date=business_date.isoformat(),
        source=str(source.resolve()),
        started_at_utc=started.isoformat(),
    )
    write_run_manifest(run_dir, manifest)
    return run_dir, manifest


def write_run_manifest(run_dir, manifest):
    """Persist the current run result beside its output workbook.

    Include success statistics or the original failure message as applicable.
    Replace only this new invocation's manifest using a temporary sibling.
    Preserve historical manifests belonging to previous output directories.
    """
    temporary = run_dir / "run_manifest.tmp.json"
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(run_dir / "run_manifest.json")


def export_selected_transactions(source, business_date, run_dir):
    """Read, select and export the confirmed INR EFT transaction subset.

    Keep the input checksum and business counts with the published filename.
    Use the business date for selection and naming without rewriting row dates.
    Return explicit statistics even when no transaction satisfies the filters.
    """
    records, checksum = read_consolidated_csv(source)
    selected = select_inr_mobility_and_telemedia(records, business_date)
    workbook_id = generate_provisional_workbook_id()
    output = run_dir / f"MO EFT-Statement_{business_date:%d-%b-%Y}.xlsx"
    save_combined_eft_workbook(output, selected, workbook_id)
    return {
        **summarize_transaction_selection(records, selected),
        **describe_published_workbook(output, checksum, workbook_id),
    }


def describe_published_workbook(output, checksum, workbook_id):
    """Describe the completed workbook and its provisional identifier policy.

    Record the checksum of the exact input snapshot used for processing.
    Include the published absolute path for operator inspection.
    Make the temporary nature of the shared random Id explicit in the manifest.
    """
    return dict(
        status="completed",
        input_sha256=checksum,
        provisional_workbook_id=workbook_id,
        output_file=str(output.resolve()),
        identifier_policy="One random six-digit Id per workbook; provisional",
    )


def summarize_transaction_selection(records, selected):
    """Count input and selected transactions without changing source records.

    Keep excluded totals separate from eligible transaction counts.
    Group selected records by their original source business labels.
    Return serializable statistics for both the manifest and console output.
    """
    counts = Counter(record["Sub Circle Name"].strip() for record in selected)
    candidates = len(select_inr_eft_business_candidates(records))
    return dict(
        input_rows=len(records),
        selected_rows=len(selected),
        excluded_rows=len(records) - len(selected),
        source_business_counts=dict(counts),
        excluded_other_business_dates=candidates - len(selected),
        transaction_date_policy="Source Tran Date must equal the selected business date",
    )


def run_standalone_eft_pipeline(source, business_date, outputs_dir):
    """Run the isolated component and retain a manifest for every invocation.

    Generate a new output directory instead of replacing a prior run.
    Record setup, reading and export failures before propagating them.
    Return the final manifest after the workbook has been published.
    """
    run_dir, manifest = register_output_run(Path(outputs_dir), business_date, Path(source))
    try:
        manifest.update(export_selected_transactions(Path(source), business_date, run_dir))
    except Exception as error:
        manifest.update(status="failed", error=str(error))
        raise
    finally:
        manifest["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        write_run_manifest(run_dir, manifest)
    return manifest
