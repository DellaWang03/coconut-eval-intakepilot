from __future__ import annotations

import csv
import re
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Optional, Sequence, Union

FILE_PATTERN = re.compile(
    r"^(?P<client_code>[A-Z]{3})_(?P<received_date>\d{8})_"
    r"(?P<document_type>[a-z][a-z0-9_]*?)\.(?P<extension>csv|pdf|xlsx|txt)$"
)

EXPIRY_DAYS = 30

STATUSES = ("ready", "conflict", "expired", "unknown_client", "bad_name")


@dataclass(frozen=True)
class Client:
    code: str
    name: str


@dataclass(frozen=True)
class IntakeRecord:
    path: Path
    client_code: str
    client_name: str
    received_date: str
    document_type: str
    extension: str
    status: str
    target_path: Optional[Path] = None
    missing_fields: tuple[str, ...] = field(default_factory=tuple)


def load_clients(clients_csv: Union[str, Path]) -> dict[str, Client]:
    clients: dict[str, Client] = {}
    with Path(clients_csv).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            code = (row.get("client_code") or "").strip().upper()
            name = (row.get("client_name") or "").strip()
            if code and name:
                clients[code] = Client(code=code, name=name)
    return clients


def parse_filename(path: Union[str, Path]) -> Optional[dict[str, str]]:
    match = FILE_PATTERN.match(Path(path).name)
    if not match:
        return None
    return match.groupdict()


def _compute_target(archive_dir: Path, record_fields: dict[str, str]) -> Path:
    return (
        archive_dir
        / record_fields["client_code"]
        / record_fields["document_type"]
        / f"{record_fields['client_code']}_{record_fields['received_date']}_{record_fields['document_type']}.{record_fields['extension']}"
    )


def _check_expiry(received_date: str, reference_date: Optional[date] = None) -> bool:
    ref = reference_date or date.today()
    try:
        received = datetime.strptime(received_date, "%Y%m%d").date()
    except ValueError:
        return True
    return (ref - received).days > EXPIRY_DAYS


def _missing_fields(parsed: dict[str, str]) -> tuple[str, ...]:
    missing: list[str] = []
    for key in ("client_code", "received_date", "document_type"):
        if not parsed.get(key):
            missing.append(key)
    return tuple(missing)


def _resolve_status(
    client_known: bool,
    conflict: bool,
    expired: bool,
) -> str:
    """Determine status with priority: unknown_client > conflict > expired > ready."""
    if not client_known:
        return "unknown_client"
    if conflict:
        return "conflict"
    if expired:
        return "expired"
    return "ready"


def scan_inbox(
    inbox: Union[str, Path],
    clients_csv: Union[str, Path],
    archive_dir: Optional[Union[str, Path]] = None,
    reference_date: Optional[date] = None,
) -> list[IntakeRecord]:
    clients = load_clients(clients_csv)
    records: list[IntakeRecord] = []
    archive = Path(archive_dir) if archive_dir else None

    for path in sorted(Path(inbox).iterdir()):
        if not path.is_file():
            continue
        parsed = parse_filename(path)
        if parsed is None:
            records.append(
                IntakeRecord(
                    path=path,
                    client_code="",
                    client_name="",
                    received_date="",
                    document_type="",
                    extension="",
                    status="bad_name",
                    missing_fields=("client_code", "received_date", "document_type"),
                )
            )
            continue

        client = clients.get(parsed["client_code"])
        client_known = client is not None
        client_name = client.name if client else ""

        target: Optional[Path] = None
        conflict = False
        if archive and client_known:
            target = _compute_target(archive, parsed)
            conflict = target.exists()

        expired = _check_expiry(parsed["received_date"], reference_date)
        missing = _missing_fields(parsed)
        status = _resolve_status(client_known, conflict, expired)

        records.append(
            IntakeRecord(
                path=path,
                client_code=parsed["client_code"],
                client_name=client_name,
                received_date=parsed["received_date"],
                document_type=parsed["document_type"],
                extension=parsed["extension"],
                status=status,
                target_path=target,
                missing_fields=missing,
            )
        )

    return records


def filter_records(
    records: Sequence[IntakeRecord],
    client: Optional[str] = None,
    document_type: Optional[str] = None,
    status: Optional[str] = None,
) -> list[IntakeRecord]:
    if not client and not document_type and not status:
        return []
    result = list(records)
    if client:
        result = [r for r in result if r.client_code == client]
    if document_type:
        result = [r for r in result if r.document_type == document_type]
    if status:
        result = [r for r in result if r.status == status]
    return result


def build_archive_plan(records: Sequence[IntakeRecord]) -> list[IntakeRecord]:
    return [r for r in records if r.status == "ready" and r.target_path]


def summarize_by_client(records: Iterable[IntakeRecord]) -> list[dict[str, int | str]]:
    summary: dict[str, dict[str, int | str]] = {}
    for record in records:
        key = record.client_code or "(unparsed)"
        row = summary.setdefault(
            key,
            {
                "client_code": key,
                "total": 0,
                "ready": 0,
                "conflict": 0,
                "expired": 0,
                "unknown_client": 0,
                "bad_name": 0,
            },
        )
        row["total"] = int(row["total"]) + 1
        if record.status in ("ready", "conflict", "expired", "unknown_client", "bad_name"):
            row[record.status] = int(row[record.status]) + 1

    return sorted(summary.values(), key=lambda row: str(row["client_code"]))


MANIFEST_COLUMNS = [
    "source",
    "client_code",
    "client_name",
    "document_type",
    "received_date",
    "target_path",
    "status",
]


def write_manifest(records: Sequence[IntakeRecord], dest: Union[str, Path]) -> Path:
    dest_path = Path(dest)
    with dest_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        for r in records:
            writer.writerow(
                {
                    "source": str(r.path),
                    "client_code": r.client_code,
                    "client_name": r.client_name,
                    "document_type": r.document_type,
                    "received_date": r.received_date,
                    "target_path": str(r.target_path or ""),
                    "status": r.status,
                }
            )
    return dest_path


def execute_plan(
    plan: Sequence[IntakeRecord], *, dry_run: bool = True
) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for record in plan:
        if not record.target_path:
            continue
        if record.target_path.exists():
            results.append(
                {"source": str(record.path), "target": str(record.target_path), "result": "skipped_conflict"}
            )
            continue
        if dry_run:
            results.append(
                {"source": str(record.path), "target": str(record.target_path), "result": "would_move"}
            )
        else:
            record.target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(record.path), str(record.target_path))
            results.append(
                {"source": str(record.path), "target": str(record.target_path), "result": "moved"}
            )
    return results
