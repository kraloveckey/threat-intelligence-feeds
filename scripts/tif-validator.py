#!/usr/bin/env python3
"""
tif-validator.py – validates threat-intelligence-feeds.csv for correct format and categories.
Run from the scripts/ directory:  python3 tif-validator.py
"""

import csv
import io
import os
import re
import sys

VALID_CATEGORIES = [
    'SSL', 'IP', 'DNS', 'URL', 'MD5', 'SHA1', 'SHA256', 'HASH',
    'CVEID', 'RANSOMWARELEAK', 'JA3', 'MISP',
    'IOC', 'BLOCKLIST', 'REPO', 'RESTRICTED', 'GEOIP',
    'RSS', 'FRAMEWORK', 'OSINT', 'SANDBOX',
]

EXPECTED_COLUMNS = ['Vendor', 'Description', 'Category', 'Url', 'FeedStatus']
VALID_STATUSES = {'', 'Active', 'Offline', 'Restricted', 'N/A'}
CONFLICT_MARKER = re.compile(r'^\s*(?:<{7}|={7}|>{7}|\|{7})(?:\s|$)')

CSV_FILE = os.path.join(os.path.dirname(__file__), '..', 'threat-intelligence-feeds.csv')

BANNER = """\
╔══════════════════════════════════════════════════╗
║         Threat Intel Feeds – CSV Validator       ║
╚══════════════════════════════════════════════════╝
Validating: {}
""".format(os.path.abspath(CSV_FILE))


def validate_csv(csv_file: str) -> int:
    errors = 0
    seen_urls: set[str] = set()

    try:
        with open(csv_file, newline='', encoding='utf-8') as f:
            content = f.read()
    except (OSError, UnicodeError) as exc:
        print(f"[ERROR] Cannot read UTF-8 CSV: {exc}")
        return 1

    # Inspect raw lines too: tabs and merge markers can hide in quoted fields.
    for line_number, text in enumerate(content.splitlines(), start=1):
        if '\t' in text:
            print(f"[ERROR] Line {line_number}: Tab character found; use semicolons between fields.")
            errors += 1
        if CONFLICT_MARKER.match(text):
            print(f"[ERROR] Line {line_number}: Unresolved merge conflict marker.")
            errors += 1

    reader = csv.reader(io.StringIO(content, newline=''), delimiter=';', strict=True)
    row_count = 0
    try:
        header = next(reader, None)
        if header is None:
            print("[ERROR] Empty CSV.")
            return errors + 1
        if header != EXPECTED_COLUMNS:
            print(f"[ERROR] Line 1: Expected header {';'.join(EXPECTED_COLUMNS)!r}; got {header!r}.")
            return errors + 1

        while True:
            start_line = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            row_count += 1
            line = f"Line {start_line}"
            if len(values) != len(EXPECTED_COLUMNS):
                print(f"[ERROR] {line}: Expected 5 columns, got {len(values)}.")
                errors += 1
                continue

            vendor, description, category, url = (value.strip() for value in values[:4])
            status = values[4]

            for name, value in [('Vendor', vendor), ('Description', description),
                                ('Category', category), ('Url', url)]:
                if not value:
                    print(f"[ERROR] {line}: {name} is empty")
                    errors += 1
            if category and category not in VALID_CATEGORIES:
                print(f"[ERROR] {line}: Invalid category '{category}'. Valid: {VALID_CATEGORIES}")
                errors += 1
            if url and not url.startswith(('http://', 'https://')):
                print(f"[ERROR] {line}: URL does not start with http(s): {url}")
                errors += 1
            if status not in VALID_STATUSES:
                print(f"[ERROR] {line}: Invalid FeedStatus {status!r}. "
                      "Use Active, Offline, Restricted, N/A, or leave empty.")
                errors += 1

            dup_key = f"{category}|{url}"
            if category and url and dup_key in seen_urls:
                print(f"[ERROR] {line}: Duplicate entry (category+url): {url}")
                errors += 1
            seen_urls.add(dup_key)
    except csv.Error as exc:
        print(f"[ERROR] Line {reader.line_num}: Malformed CSV: {exc}")
        errors += 1

    if row_count == 0:
        print("[ERROR] CSV contains no feed records.")
        errors += 1

    return errors


def main():
    print(BANNER)
    if not os.path.exists(CSV_FILE):
        print(f"[ERROR] File not found: {CSV_FILE}")
        sys.exit(1)

    errors = validate_csv(CSV_FILE)
    if errors == 0:
        print("✅  CSV is valid — no issues found.")
    else:
        print(f"\n❌  Validation finished with {errors} issue(s).")
        sys.exit(1)


if __name__ == '__main__':
    main()
