#!/usr/bin/env python3
"""Metadata-only Vimm PS3 Vault importer and strict PKGi .pkg manifest exporter."""
from __future__ import annotations

import argparse
import csv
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
USER_AGENT = "PSS-VimmCatalogImporter/1.0 (+metadata-only; no game-file downloads)"
CONTENT_ID_RE = re.compile(r"^[A-Z0-9]{6}-[A-Z0-9_]{1,64}-[A-Z0-9]{1,32}$", re.I)
SHA256_RE = re.compile(r"^[a-f0-9]{64}$", re.I)


@dataclass(frozen=True)
class VaultEntry:
    title: str
    page_url: str
    platform: str = "PS3"
    source: str = "Vimm's Lair"
    file_format: str = "unknown; inspect title page"
    pkgi_compatible: bool = False


class ListingParser(HTMLParser):
    """Collect Vimm vault title links only; never resolve file/download URLs."""

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base = urllib.parse.urlparse(base_url)
        self.entries: dict[str, VaultEntry] = {}
        self.next_page: str | None = None
        self.href: str | None = None
        self.rel = ""
        self.text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attr = dict(attrs)
        self.href = attr.get("href") or ""
        self.rel = (attr.get("rel") or "").lower()
        self.text = []

    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() != "a" or self.href is None:
            return
        label = " ".join(" ".join(self.text).split())
        absolute = urllib.parse.urljoin(urllib.parse.urlunparse(self.base), self.href)
        parsed = urllib.parse.urlparse(absolute)
        path = parsed.path.rstrip("/")
        same_host = parsed.scheme == "https" and parsed.hostname == self.base.hostname
        if same_host and path.startswith("/vault/") and path.lower() != "/vault/ps3":
            if label and len(label) <= 180 and label.lower() not in {
                "next", "previous", "home", "ps3", "playstation 3", "the vault"
            }:
                clean = urllib.parse.urlunparse(
                    (parsed.scheme, parsed.netloc, parsed.path, "", parsed.query, "")
                )
                self.entries[clean] = VaultEntry(label, clean)
        if same_host and path.lower().startswith("/vault/ps3") and (
            "next" in self.rel or label.lower() in {"next", "older", "next page", "›", ">"}
        ):
            self.next_page = absolute
        self.href = None
        self.rel = ""
        self.text = []


def fetch_listing(url: str, timeout: int = 25) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "vimm.net":
        raise ValueError("Only HTTPS pages on vimm.net are accepted")
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"Vimm returned HTTP {response.status}")
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read(8 * 1024 * 1024).decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Vimm returned HTTP {exc.code}; no challenge bypass is attempted"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Vimm: {exc.reason}") from exc


def import_catalog(start_url: str = DEFAULT_URL, max_pages: int = 10) -> list[VaultEntry]:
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
        nxt = urllib.parse.urlparse(parser.next_page)
        if nxt.hostname != "vimm.net" or not nxt.path.lower().startswith("/vault/ps3"):
            break
        current = parser.next_page
    return sorted(entries.values(), key=lambda item: item.title.casefold())


def write_catalog(entries: list[VaultEntry], out: Path, source_url: str):
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "pss.vimm-catalog.v1",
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
                "title", "platform", "page_url", "file_format",
                "pkgi_compatible", "source",
            ],
        )
        writer.writeheader()
        writer.writerows(asdict(entry) for entry in entries)


def safe_text(value: Any) -> str:
    return " ".join(
        str(value or "").replace(",", " ").replace("\r", " ").replace("\n", " ").split()
    )


def export_pkgi(manifest_path: Path, out: Path) -> tuple[int, list[dict[str, str]]]:
    """Export only separately supplied, rights-confirmed direct HTTPS PKG URLs."""
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read PKG manifest: {exc}") from exc
    if not isinstance(manifest, list):
        raise ValueError("PKG manifest must be a JSON array")

    out.mkdir(parents=True, exist_ok=True)
    rows: list[str] = []
    rejected: list[dict[str, str]] = []
    for index, item in enumerate(manifest):
        reason = ""
        if not isinstance(item, dict):
            reason = "entry must be an object"
        elif item.get("rights_confirmed") is not True:
            reason = "rights_confirmed must be true"
        else:
            url = str(item.get("pkg_url") or "").strip()
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme != "https" or not parsed.hostname:
                reason = "pkg_url must be an absolute HTTPS URL"
            elif not parsed.path.lower().endswith(".pkg"):
                reason = "PKGi installs PKG packages; URL does not point to a .pkg file"
            elif not CONTENT_ID_RE.fullmatch(str(item.get("content_id") or "")):
                reason = "missing or invalid content_id"
            elif not isinstance(item.get("size"), int) or item["size"] <= 0:
                reason = "size must be a positive integer"
            elif item.get("sha256") and not SHA256_RE.fullmatch(str(item["sha256"])):
                reason = "sha256 must contain exactly 64 hexadecimal characters"
            elif not safe_text(item.get("name")):
                reason = "name is required"
            else:
                rows.append(",".join([
                    str(item["content_id"]),
                    str(int(item.get("type", 1))),
                    safe_text(item["name"]),
                    safe_text(item.get("description")),
                    "",  # RAP data is never inferred or generated.
                    url,
                    str(item["size"]),
                    str(item.get("sha256", "")).upper(),
                ]))
        if reason:
            name = item.get("name", "") if isinstance(item, dict) else ""
            rejected.append({"index": str(index), "name": str(name), "reason": reason})

    (out / "pkgi_games.txt").write_text(
        "\n".join(rows) + ("\n" if rows else ""), encoding="utf-8"
    )
    (out / "pkgi-rejected.json").write_text(
        json.dumps(rejected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return len(rows), rejected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Import Vimm PS3 metadata and validate PKGi .pkg manifest rows"
    )
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--output-dir", type=Path, default=Path("out"))
    parser.add_argument("--pkg-manifest", type=Path)
    args = parser.parse_args(argv)
    try:
        entries = import_catalog(args.url, args.max_pages)
        write_catalog(entries, args.output_dir, args.url)
        print(f"Vimm metadata entries: {len(entries)}")
        print(f"Catalog written to: {args.output_dir.resolve()}")
        print("PKGi rows from Vimm: 0 (disc-image/archive entries are not installable PKGs).")
        if args.pkg_manifest:
            accepted, rejected = export_pkgi(args.pkg_manifest, args.output_dir)
            print(f"Separate PKG manifest: {accepted} accepted, {len(rejected)} rejected")
        else:
            print("No PKGi list generated; use --pkg-manifest for authorized direct .pkg files.")
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
