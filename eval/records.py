"""Map Salesforce and HubSpot CSV exports to a common contact record."""

import argparse
import csv
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True)
class Record:
    uid: str
    source: str
    first: str
    last: str
    email: str
    phone: str
    title: str
    company: str
    optout: bool
    modified: datetime
    raw: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}),
                                   compare=False, repr=False)

    @property
    def source_id(self) -> str:
        return self.uid.split(":", 1)[1]


SALESFORCE_FIELDS = {
    "source_id": "Id",
    "first": "FirstName",
    "last": "LastName",
    "email": "Email",
    "phone": "Phone",
    "title": "Title",
    "company": "Account_Name",
    "optout": "HasOptedOutOfEmail",
    "modified": "LastModifiedDate",
}

HUBSPOT_FIELDS = {
    "source_id": "hs_object_id",
    "first": "firstname",
    "last": "lastname",
    "email": "email",
    "phone": "phone",
    "title": "jobtitle",
    "company": "company",
    "optout": "hs_email_optout",
    "modified": "lastmodifieddate",
}


def _salesforce_time(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None:
        raise ValueError("Salesforce modification timestamp must include a timezone")
    return timestamp.astimezone(timezone.utc)


def _hubspot_time(value: str) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, timezone.utc)


def _load_contacts(path, source, fields, parse_time) -> list[Record]:
    path = Path(path)
    records = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []
        missing = sorted(set(fields.values()) - set(headers))
        if missing:
            raise ValueError(f"{path}: missing columns {', '.join(missing)}")
        if len(headers) != len(set(headers)):
            raise ValueError(f"{path}: duplicate column names")

        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("row length does not match CSV header")
                values = {name: row[column] for name, column in fields.items()}
                source_id = values.pop("source_id").strip()
                if not source_id:
                    raise ValueError("missing source record ID")
                optout = values.pop("optout").strip().casefold()
                if optout not in {"true", "false"}:
                    raise ValueError("email opt-out must be true or false")
                modified = parse_time(values.pop("modified").strip())
                records.append(Record(
                    uid=f"{source}:{source_id}",
                    source=source,
                    optout=optout == "true",
                    modified=modified,
                    raw=MappingProxyType(row),
                    **values,
                ))
            except (ValueError, OverflowError, OSError) as exc:
                raise ValueError(f"{path}:{reader.line_num}: {exc}") from exc
    return records


def load_salesforce(path) -> list[Record]:
    return _load_contacts(path, "sf", SALESFORCE_FIELDS, _salesforce_time)


def load_hubspot(path) -> list[Record]:
    return _load_contacts(path, "hs", HUBSPOT_FIELDS, _hubspot_time)


def load_exports(paths) -> tuple[list[Record], list[Record]]:
    """Detect supported CSV formats and combine files from each CRM."""
    records = {"sf": {}, "hs": {}}
    sources = set()
    for path in paths:
        path = Path(path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            headers = set(next(csv.reader(stream), []))
        if "Id" in headers and "hs_object_id" not in headers:
            source, batch = "sf", load_salesforce(path)
        elif "hs_object_id" in headers and "Id" not in headers:
            source, batch = "hs", load_hubspot(path)
        else:
            raise ValueError(f"{path.name}: choose a supported CRM contact CSV.")
        sources.add(source)
        for record in batch:
            previous = records[source].get(record.uid)
            if previous is not None and previous.raw != record.raw:
                raise ValueError(f"{path.name}: record {record.source_id} has conflicting rows. "
                                 "Choose files from the same export.")
            records[source][record.uid] = record
    if len(sources) != 2:
        raise ValueError("Choose at least one contact CSV from each supported CRM.")
    return list(records["sf"].values()), list(records["hs"].values())


def load_run(data_dir, run=None) -> tuple[list[Record], list[Record]]:
    """Load a pair of exports directly from a directory or a named run subdirectory."""
    directory = Path(data_dir)
    if run is not None:
        directory /= run
    return (
        load_salesforce(directory / "salesforce_contacts.csv"),
        load_hubspot(directory / "hubspot_contacts.csv"),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, help="Directory containing the CSV exports")
    parser.add_argument("--run", help="Optional subdirectory containing a named run")
    args = parser.parse_args()
    try:
        salesforce, hubspot = load_run(args.data_dir, args.run)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Loaded {len(salesforce)} Salesforce and {len(hubspot)} HubSpot contacts.")


if __name__ == "__main__":
    main()
