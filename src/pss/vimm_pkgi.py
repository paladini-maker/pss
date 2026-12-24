#!/usr/bin/env python3
"""Metadata-only Vimm PS3 Vault importer and strict PKGi .pkg manifest exporter."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

DEFAULT_URL = "https://vimm.net/vault/PS3"
USER_AGENT = "PSS-VimmCatalogImporter/1.1 (+metadata-only; no game-file downloads)"
MAX_HTML_BYTES = 8 * 1024 * 1024
CONTENT_ID_RE = re.compile(r"^[A-Z0-9]{6}-[A-Z0-9_]{1,64}-[A-Z0-9]{1,32}$", re.I)
SHA256_RE = re.compile(r"^[a-f0-9]{64}$", re.I)
VAULT_ITEM_PATH_RE = re.compile(r"^/vault/(\d+)$", re.I)

# PKGi uses separate database files for these content types. Unknown (0) and
# game (1) records are kept in pkgi_games.txt.
TYPE_DATABASES = {
    0: "pkgi_games.txt",
    1: "pkgi_games.txt",
    2: "pkgi_dlcs.txt",
    3: "pkgi_themes.txt",
    4: "pkgi_avatars.txt",
    5: "pkgi_demos.txt",
    6: "pkgi_updates.txt",
    7: "pkgi_emulators.txt",
    8: "pkgi_apps.txt",
    9: "pkgi_tools.txt",
}
DATABASE_FILES = tuple(dict.fromkeys(TYPE_DATABASES.values()))


@dataclass(frozen=True)
class VaultEntry:
    vimm_id: str
    title: str
    page_url: str
    platform: str = "PS3"
    source: str = "Vimm's Lair"
    file_format: str = "unknown; title page not inspected"
    pkgi_compatible: bool = False


class ListingParser(HTMLParser):
    """Collect PS3 Vault title-page links only; never resolve file URLs."""

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base = urllib.parse.urlparse(base_url)
        self.entries: dict[str, VaultEntry] = {}
        self.next_page: str | None = None
        self.href: str | None = None
        self.rel = ""
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs):
        if tag.lower() != "a":
            return
        attr = dict(attrs)
        self.href = attr.get("href") or ""
        self.rel = (attr.get("rel") or "").lower()
        self.text = []

    def handle_data(self, data: str):
        if self.href is not None:
            self.text.append(data)

    def handle_endtag(self, tag: str):
        if tag.lower() != "a" or self.href is None:
            return

        label = " ".join(" ".join(self.text).split())
        absolute = urllib.parse.urljoin(urllib.parse.urlunparse(self.base), self.href)
        parsed = urllib.parse.urlparse(absolute)
        path = parsed.path.rstrip("/")
        same_host = parsed.scheme == "https" and parsed.hostname == self.base.hostname

        # Vimm title records use numeric /vault/<id> paths. Requiring that
        # shape prevents navigation links for PS1/PS2/PSP/etc. being mixed in.
        match = VAULT_ITEM_PATH_RE.fullmatch(path)
        if same_host and match and label and len(label) <= 180:
            clean_url = urllib.parse.urlunparse(
                (parsed.scheme, parsed.netloc, parsed.path, "", "", "")
            )
            vimm_id = match.group(1)
            self.entries[vimm_id] = VaultEntry(vimm_id, label, clean_url)

        # Pagination stays on the PS3 listing route; never follow a title or
        # download URL as a next-page link.
        is_ps3_listing = same_host and path.lower() == "/vault/ps3"
        is_next = "next" in self.rel or label.lower() in {
            "next", "older", "next page", "›", ">"
        }
        if is_ps3_listing and is_next:
            self.next_page = urllib.parse.urlunparse(
                (parsed.scheme, parsed.netloc, parsed.path, "", parsed.query, "")
            )

        self.href = None
        self.rel = ""
        self.text = []


def validate_listing_url(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "vimm.net"
        or parsed.path.rstrip("/").lower() != "/vault/ps3"
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("Only HTTPS Vimm PS3 Vault listing URLs are accepted")
    return parsed


def fetch_listing(url: str, timeout: int = 25) -> str:
    validate_listing_url(url)
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"Vimm returned HTTP {response.status}")
            # Do not follow a redirect to another host or another vault section.
            validate_listing_url(response.geturl())
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read(MAX_HTML_BYTES + 1)[:MAX_HTML_BYTES].decode(
                charset, errors="replace"
            )
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Vimm returned HTTP {exc.code}; no challenge bypass is attempted"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Vimm: {exc.reason}") from exc


def import_catalog(start_url: str = DEFAULT_URL, max_pages: int = 10) -> list[VaultEntry]:
    validate_listing_url(start_url)
    if not 1 <= max_pages <= 50:
        raise ValueError("max_pages must be between 1 and 50")

    current = start_url
    visited: set[str] = set()
    entries: dict[str, VaultEntry] = {}
    for _ in range(max_pages):
        if current in visited:
            break
        visited.add(current)
        html = fetch_listing(current)
        lower = html.lower()
        if "cf-chl-" in lower or ("cloudflare" in lower and "challenge" in lower):
            raise RuntimeError("Vimm returned an anti-bot challenge; no bypass is attempted")

        parser = ListingParser(current)
        parser.feed(html)
        entries.update(parser.entries)
        if not parser.next_page:
            break
        # Validate every pagination target before requesting it.
        validate_listing_url(parser.next_page)
        current = parser.next_page

    return sorted(entries.values(), key=lambda item: (item.title.casefold(), item.vimm_id))


def write_catalog(entries: list[VaultEntry], out: Path, source_url: str):
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "pss.vimm-catalog.v2",
        "source": "Vimm's Lair PS3 Vault",
        "source_url": source_url,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "Metadata-only index; no game-file URLs are collected.",
        "pkgi_compatible": False,
        "items": [asdict(entry) for entry in entries],
    }
    (out / "vimm-ps3-catalog.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (out / "vimm-ps3-catalog.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "vimm_id", "title", "platform", "page_url", "file_format",
                "pkgi_compatible", "source",
            ],
        )
        writer.writeheader()
        writer.writerows(asdict(entry) for entry in entries)


def safe_text(value: Any) -> str:
    """Normalize a PKGi text field; PKGi's DB format forbids commas/newlines."""
    return " ".join(
        str(value or "").replace(",", " ").replace("\r", " ").replace("\n", " ").split()
    )


def _validate_pkg_record(item: Any) -> tuple[str | None, dict[str, str] | None]:
    if not isinstance(item, dict):
        return "entry must be an object", None
    if item.get("rights_confirmed") is not True:
        return "rights_confirmed must be true", None

    url = str(item.get("pkg_url") or "").strip()
    parsed = urllib.parse.urlparse(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or not parsed.path.lower().endswith(".pkg")
    ):
        return "pkg_url must be an absolute HTTPS URL ending in .pkg", None

    content_id = str(item.get("content_id") or "").strip()
    if not CONTENT_ID_RE.fullmatch(content_id):
        return "missing or invalid content_id", None

    content_type = item.get("type", 1)
    if (
        isinstance(content_type, bool)
        or not isinstance(content_type, int)
        or content_type not in TYPE_DATABASES
    ):
        return "type must be an integer from 0 through 9", None

    size = item.get("size")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        return "size must be a positive integer", None

    digest = str(item.get("sha256") or "").strip()
    if digest and not SHA256_RE.fullmatch(digest):
        return "sha256 must contain exactly 64 hexadecimal characters", None

    name = safe_text(item.get("name"))
    if not name:
        return "name is required", None

    return None, {
        "content_id": content_id,
        "type": str(content_type),
        "name": name,
        "description": safe_text(item.get("description")),
        "rap": "",  # RAP data is never inferred or generated.
        "url": url,
        "size": str(size),
        "checksum": digest.upper(),
    }


def export_pkgi(manifest_path: Path, out: Path) -> tuple[int, list[dict[str, str]]]:
    """Export only separately supplied, rights-confirmed direct HTTPS PKG URLs."""
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read PKG manifest: {exc}") from exc
    if not isinstance(manifest, list):
        raise ValueError("PKG manifest must be a JSON array")

    out.mkdir(parents=True, exist_ok=True)
    grouped: dict[str, list[dict[str, str]]] = {name: [] for name in DATABASE_FILES}
    rejected: list[dict[str, str]] = []

    for index, item in enumerate(manifest):
        reason, record = _validate_pkg_record(item)
        if reason:
            name = item.get("name", "") if isinstance(item, dict) else ""
            rejected.append({"index": str(index), "name": str(name), "reason": reason})
            continue

        assert record is not None
        filename = TYPE_DATABASES[int(record["type"])]
        grouped[filename].append(record)

    for filename, records in grouped.items():
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, lineterminator="\n")
        for record in records:
            writer.writerow([
                record["content_id"], record["type"], record["name"],
                record["description"], record["rap"], record["url"],
                record["size"], record["checksum"],
            ])
        (out / filename).write_text(stream.getvalue(), encoding="utf-8")

    (out / "pkgi-rejected.json").write_text(
        json.dumps(rejected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return sum(len(records) for records in grouped.values()), rejected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import Vimm PS3 metadata and validate a separate PKGi .pkg manifest"
    )
    parser.add_argument("--url", default=DEFAULT_URL, help="Vimm PS3 Vault listing URL")
    parser.add_argument("--max-pages", type=int, default=10, help="Maximum listing pages (1-50)")
    parser.add_argument("--output-dir", type=Path, default=Path("out"))
    parser.add_argument("--pkg-manifest", type=Path, help="Separate authorized direct-PKG manifest")
    parser.add_argument(
        "--skip-vimm", action="store_true",
        help="Skip the Vimm catalog request and export only --pkg-manifest",
    )
    args = parser.parse_args(argv)

    if args.skip_vimm and not args.pkg_manifest:
        parser.error("--skip-vimm requires --pkg-manifest")

    try:
        if not args.skip_vimm:
            entries = import_catalog(args.url, args.max_pages)
            write_catalog(entries, args.output_dir, args.url)
            print(f"Vimm metadata entries: {len(entries)}")
            print(f"Vimm catalog written to: {args.output_dir.resolve()}")
            print("PKGi rows sourced from Vimm: 0 (disc-image/archive records are not installable PKGs).")

        if args.pkg_manifest:
            accepted, rejected = export_pkgi(args.pkg_manifest, args.output_dir)
            print(f"Separate PKG manifest: {accepted} accepted, {len(rejected)} rejected")
            for filename in DATABASE_FILES:
                with (args.output_dir / filename).open(encoding="utf-8") as database:
                    count = sum(1 for _ in database)
                if count:
                    print(f"  {filename}: {count}")
        elif args.skip_vimm:
            print("No PKG manifest supplied; nothing to export.")
        else:
            print("No PKGi database generated; provide --pkg-manifest for authorized direct .pkg files.")
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
