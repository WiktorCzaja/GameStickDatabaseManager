# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import re

from collections import Counter
from pathlib import Path

from app.core.export_planner import load_export_records
from app.core.platform_mapping import PLATFORM_MAPPING


def parse_export_list(content):

    pattern = re.compile(
        rb"<([^<>\r\n]+)>[ \t]+"
        rb"<([^<>\r\n]*)>[ \t]+"
        rb"<([^<>\r\n]*)>[ \t]*"
    )

    entries = []

    for number, line in enumerate(
        content.splitlines(), start=1
    ):

        legacy_entry = (
            "<Tecmo Super Cricket Final 3.zip> "
            "<Tecmo Super Cricket Final 3> "
            "<Tecmo超级板球最终版3>>"
        ).encode("utf-8")

        if line == legacy_entry:
            line = line[:-1]

        match = pattern.fullmatch(line)

        if match is None:
            raise ValueError(
                f"Nieprawidlowy wpis: linia {number}"
            )

        entries.append(tuple(
            value.decode("utf-8")
            for value in match.groups()
        ))

    return Counter(entries)


def validate_export_lists(database_path, list_directory):

    records = load_export_records(database_path)

    root = Path(list_directory).resolve()

    results = []

    for category, mapping in sorted(
        PLATFORM_MAPPING.items()
    ):

        path = root / mapping[1]

        expected = Counter(
            (
                record["filename"],
                record["en_name"],
                record["cn_name"],
            )
            for record in records.values()
            if record["class_type"] == category
        )

        actual = parse_export_list(
            path.read_bytes()
        )

        missing = expected - actual
        unexpected = actual - expected

        results.append({
            "category": category,
            "filename": path.name,
            "expected": sum(expected.values()),
            "actual": sum(actual.values()),
            "missing": list(missing.elements()),
            "unexpected": list(unexpected.elements()),
            "status": (
                "OK"
                if not missing and not unexpected
                else "ERROR"
            ),
        })

    return {
        "lists": results,
        "games": len(records),
        "status": (
            "OK"
            if all(
                item["status"] == "OK"
                for item in results
            )
            else "ERROR"
        ),
    }
