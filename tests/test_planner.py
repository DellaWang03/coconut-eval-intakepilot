from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from intakepilot.planner import (
    MANIFEST_COLUMNS,
    STATUSES,
    build_archive_plan,
    execute_plan,
    filter_records,
    load_clients,
    parse_filename,
    scan_inbox,
    summarize_by_client,
    write_manifest,
)


def _write_file(path: Path, contents: str = "sample") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def _write_clients(path: Path) -> None:
    path.write_text(
        "client_code,client_name\n"
        "ALP,Alpine Foods\n"
        "BRK,Brookline Health\n",
        encoding="utf-8",
    )


# ─── Client loading ────────────────────────────────────────────────────


def test_load_clients_normalizes_code(tmp_path: Path) -> None:
    clients_csv = tmp_path / "clients.csv"
    clients_csv.write_text("client_code,client_name\nalp,Alpine Foods\n", encoding="utf-8")

    clients = load_clients(clients_csv)
    assert clients["ALP"].name == "Alpine Foods"


# ─── Filename parsing ──────────────────────────────────────────────────


def test_parse_filename_reads_expected_parts() -> None:
    parsed = parse_filename("ALP_20260612_invoice.pdf")
    assert parsed == {
        "client_code": "ALP",
        "received_date": "20260612",
        "document_type": "invoice",
        "extension": "pdf",
    }


# ─── Status priority: conflict > expired > ready ──────────────────────


def test_status_conflict_takes_priority_over_expired(tmp_path: Path) -> None:
    """A file that is both expired AND has a conflicting target should be 'conflict'."""
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    # Old date (expired) + target already exists (conflict)
    _write_file(inbox / "ALP_20260101_invoice.pdf")
    target = archive / "ALP" / "invoice" / "ALP_20260101_invoice.pdf"
    _write_file(target, "existing")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))

    assert len(records) == 1
    assert records[0].status == "conflict"


def test_status_expired_when_old_no_conflict(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260101_invoice.pdf")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))

    assert records[0].status == "expired"


def test_status_ready_when_recent_no_conflict(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))

    assert records[0].status == "ready"


def test_status_unknown_client(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ZZZ_20260610_claims.csv")

    records = scan_inbox(inbox, clients_csv)

    assert records[0].status == "unknown_client"
    assert records[0].client_name == ""


def test_status_bad_name(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "random notes.txt")

    records = scan_inbox(inbox, clients_csv)

    assert records[0].status == "bad_name"
    assert records[0].missing_fields == ("client_code", "received_date", "document_type")


# ─── STATUSES constant available for GUI ───────────────────────────────


def test_statuses_constant_includes_all_five() -> None:
    assert set(STATUSES) == {"ready", "conflict", "expired", "unknown_client", "bad_name"}


# ─── Empty filter returns empty list ──────────────────────────────────


def test_empty_filter_returns_empty(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")
    _write_file(inbox / "BRK_20260610_claims.csv")

    records = scan_inbox(inbox, clients_csv, reference_date=date(2026, 6, 12))
    filtered = filter_records(records)

    assert filtered == []


def test_filter_by_status_conflict(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")
    _write_file(inbox / "BRK_20260610_claims.csv")
    # Create conflict for ALP
    _write_file(archive / "ALP" / "invoice" / "ALP_20260610_invoice.pdf", "existing")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    filtered = filter_records(records, status="conflict")

    assert len(filtered) == 1
    assert filtered[0].client_code == "ALP"


def test_filter_by_client(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")
    _write_file(inbox / "BRK_20260610_claims.csv")

    records = scan_inbox(inbox, clients_csv, reference_date=date(2026, 6, 12))
    filtered = filter_records(records, client="ALP")

    assert len(filtered) == 1
    assert filtered[0].client_code == "ALP"


# ─── build_archive_plan only includes ready ────────────────────────────


def test_build_archive_plan_excludes_conflict_and_expired(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260101_invoice.pdf")  # expired
    _write_file(inbox / "ALP_20260610_claims.csv")   # ready
    # Create conflict for a third
    _write_file(inbox / "BRK_20260610_claims.csv")
    _write_file(archive / "BRK" / "claims" / "BRK_20260610_claims.csv", "existing")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    plan = build_archive_plan(records)

    assert len(plan) == 1
    assert plan[0].client_code == "ALP"
    assert plan[0].status == "ready"


# ─── Dry-run does not write anything ──────────────────────────────────


def test_dry_run_does_not_move_files(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    plan = build_archive_plan(records)
    results = execute_plan(plan, dry_run=True)

    assert len(results) == 1
    assert results[0]["result"] == "would_move"
    assert (inbox / "ALP_20260610_invoice.pdf").exists()
    assert not (archive / "ALP" / "invoice" / "ALP_20260610_invoice.pdf").exists()


# ─── Execute archive moves files ──────────────────────────────────────


def test_execute_moves_files(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf", "file content")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    plan = build_archive_plan(records)
    results = execute_plan(plan, dry_run=False)

    assert results[0]["result"] == "moved"
    target = archive / "ALP" / "invoice" / "ALP_20260610_invoice.pdf"
    assert target.exists()
    assert target.read_text() == "file content"
    assert not (inbox / "ALP_20260610_invoice.pdf").exists()


def test_execute_does_not_overwrite_existing(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf", "new")
    target = archive / "ALP" / "invoice" / "ALP_20260610_invoice.pdf"
    _write_file(target, "original")

    from intakepilot.planner import IntakeRecord

    forced = [
        IntakeRecord(
            path=inbox / "ALP_20260610_invoice.pdf",
            client_code="ALP",
            client_name="Alpine Foods",
            received_date="20260610",
            document_type="invoice",
            extension="pdf",
            status="ready",
            target_path=target,
            missing_fields=(),
        )
    ]
    results = execute_plan(forced, dry_run=False)

    assert results[0]["result"] == "skipped_conflict"
    assert target.read_text() == "original"


# ─── Manifest CSV column order ─────────────────────────────────────────


def test_manifest_csv_column_order(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    manifest_path = tmp_path / "manifest.csv"
    write_manifest(records, manifest_path)

    with manifest_path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)

    assert header == MANIFEST_COLUMNS


def test_manifest_csv_status_column_reflects_priority(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260101_invoice.pdf")  # expired
    _write_file(inbox / "BRK_20260610_claims.csv")   # ready
    _write_file(archive / "ALP" / "invoice" / "ALP_20260101_invoice.pdf", "x")  # makes ALP conflict

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    manifest_path = tmp_path / "manifest.csv"
    write_manifest(records, manifest_path)

    with manifest_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    statuses = {r["client_code"]: r["status"] for r in rows}
    assert statuses["ALP"] == "conflict"
    assert statuses["BRK"] == "ready"


# ─── Summarize ─────────────────────────────────────────────────────────


def test_summarize_by_client_counts_statuses(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")
    _write_file(inbox / "ALP_20260101_claims.csv")  # expired
    _write_file(inbox / "ZZZ_20260612_invoice.pdf")
    _write_file(inbox / "loose.txt")

    summary = summarize_by_client(scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12)))

    assert summary == [
        {"client_code": "(unparsed)", "total": 1, "ready": 0, "conflict": 0, "expired": 0, "unknown_client": 0, "bad_name": 1},
        {"client_code": "ALP", "total": 2, "ready": 1, "conflict": 0, "expired": 1, "unknown_client": 0, "bad_name": 0},
        {"client_code": "ZZZ", "total": 1, "ready": 0, "conflict": 0, "expired": 0, "unknown_client": 1, "bad_name": 0},
    ]


# ─── Mixed statuses scan ───────────────────────────────────────────────


def test_scan_inbox_assigns_correct_statuses(tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    clients_csv = tmp_path / "clients.csv"
    _write_clients(clients_csv)
    _write_file(inbox / "ALP_20260610_invoice.pdf")         # ready
    _write_file(inbox / "BRK_20260101_claims.csv")          # expired
    _write_file(inbox / "ZZZ_20260612_invoice.pdf")         # unknown_client
    _write_file(inbox / "notes from email.txt")             # bad_name

    records = scan_inbox(inbox, clients_csv, archive, reference_date=date(2026, 6, 12))
    statuses = [r.status for r in records]

    assert "ready" in statuses
    assert "expired" in statuses
    assert "unknown_client" in statuses
    assert "bad_name" in statuses
