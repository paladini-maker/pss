#!/usr/bin/env python3
"""Metadata-only Vimm PS3 Vault importer and strict PKGi .pkg manifest exporter."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

DEFAULT_URL = "https://vimm.net/vault/PS3/A"
USER_AGENT = "PSS-VimmCatalogImporter/1.2 (+metadata-only; no game-file downloads)"
MAX_HTML_BYTES = 8 * 1024 * 1024
CONTENT_ID_RE = re.compile(r"^[A-Z0-9]{6}-[A-Z0-9_]{1,64}-[A-Z0-9]{1,32}$", re.I)
SHA256_RE = re.compile(r"^[a-f0-9]{64}$", re.I)
VAULT_ITEM_PATH_RE = re.compile(r"^/vault/(\d+)$", re.I)
VIMM_SECTION_PATH_RE = re.compile(r"^/vault/PS3/([A-Z])$", re.I)
DOWNLOADS_OFFLINE_RE = re.compile(
    r"downloads?\s+in\s+(?:the\s+)?vault[^.]{0,220}\boffline\b",
    re.I,
)

DOWNLOADS_RESTORED_RE = re.compile(
    r"the vault has been scrubbed and all files are back online|"
    r"all files (?:are )?back online|"
    r"vault downloads? (?:are |is )?back online",
    re.I,
)


def downloads_are_offline(html: str) -> bool:
    """Resolve Vimm status in document order; a newer restore notice wins."""
    updates = list(re.finditer(r"\bupdate\s*:", html, re.I))
    current = html[updates[-1].start():] if updates else html
    if DOWNLOADS_RESTORED_RE.search(current):
        return False
    if DOWNLOADS_OFFLINE_RE.search(current):
        return True
    if DOWNLOADS_RESTORED_RE.search(html):
        return False
    return bool(DOWNLOADS_OFFLINE_RE.search(html))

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
    region: str = ""
    version: str = ""
    languages: str = ""
    rating: str = ""
    platform: str = "PS3"
    source: str = "Vimm's Lair"
    file_format: str = "7z archive (disc image)"
    pkgi_compatible: bool = False


class ListingParser(HTMLParser):
    """Read visible title anchors from listing table rows; ignore hidden decoys."""

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base = urllib.parse.urlparse(base_url)
        self.entries: dict[str, VaultEntry] = {}
        self.in_row = False
        self.cell_index = -1
        self.cell_text: list[str] = []
        self.row_cells: list[str] = []
        self.row_regions: list[str] = []
        self.row_title: str | None = None
        self.row_title_href: str | None = None
        self.anchor_text: list[str] | None = None

    @staticmethod
    def _is_hidden(attrs: dict[str, str | None]) -> bool:
        style = (attrs.get("style") or "").replace(" ", "").lower()
        return (
            "hidden" in attrs
            or (attrs.get("aria-hidden") or "").lower() == "true"
            or "display:none" in style
            or "visibility:hidden" in style
        )

    def handle_starttag(self, tag: str, attrs):
        attr = dict(attrs)
        tag = tag.lower()

        if tag == "tr":
            self.in_row = True
            self.cell_index = -1
            self.cell_text = []
            self.row_cells = []
            self.row_regions = []
            self.row_title = None
            self.row_title_href = None
            self.anchor_text = None
            return

        if not self.in_row:
            return

        if tag == "td":
            self.cell_index += 1
            self.cell_text = []
            return

        if tag == "img" and self.cell_index == 1:
            region = (attr.get("title") or "").strip()
            if region and region not in self.row_regions:
                self.row_regions.append(region)
            return

        if tag == "a" and self.cell_index == 0 and not self._is_hidden(attr):
            href = (attr.get("href") or "").strip()
            absolute = urllib.parse.urljoin(
                urllib.parse.urlunparse(self.base), href
            )
            parsed = urllib.parse.urlparse(absolute)
            if (
                parsed.scheme == "https"
                and parsed.hostname == self.base.hostname
                and VAULT_ITEM_PATH_RE.fullmatch(parsed.path.rstrip("/"))
            ):
                self._pending_href = urllib.parse.urlunparse(
                    (parsed.scheme, parsed.netloc, parsed.path, "", "", "")
                )
                self.anchor_text = []

    def handle_data(self, data: str):
        if self.in_row and self.cell_index >= 0:
            self.cell_text.append(data)
        if self.anchor_text is not None:
            self.anchor_text.append(data)

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if not self.in_row:
            return

        if tag == "a" and self.anchor_text is not None:
            title = " ".join(" ".join(self.anchor_text).split())
            if title and self.row_title is None:
                self.row_title = title
                self.row_title_href = getattr(self, "_pending_href", None)
            self.anchor_text = None
            return

        if tag == "td":
            self.row_cells.append(" ".join(" ".join(self.cell_text).split()))
            self.cell_text = []
            return

        if tag == "tr":
            if self.row_title and self.row_title_href:
                parsed = urllib.parse.urlparse(self.row_title_href)
                match = VAULT_ITEM_PATH_RE.fullmatch(parsed.path.rstrip("/"))
                if match:
                    vimm_id = match.group(1)
                    self.entries[vimm_id] = VaultEntry(
                        vimm_id=vimm_id,
                        title=self.row_title,
                        page_url=self.row_title_href,
                        region=", ".join(self.row_regions),
                        version=self.row_cells[2] if len(self.row_cells) > 2 else "",
                        languages=self.row_cells[3] if len(self.row_cells) > 3 else "",
                        rating=self.row_cells[4] if len(self.row_cells) > 4 else "",
                    )
            self.in_row = False
            self.cell_index = -1
            self.cell_text = []
            self.row_cells = []
            self.row_regions = []
            self.row_title = None
            self.row_title_href = None
            self.anchor_text = None


def default_listing_urls() -> list[str]:
    """Return the PS3 Vault's actual numbered and A-Z listing routes."""
    urls = [f"https://vimm.net/vault/PS3/{letter}" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    urls.append("https://vimm.net/vault/?p=list&system=PS3&section=number")
    return urls


def validate_listing_url(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "vimm.net"
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("Only HTTPS pages on vimm.net are accepted")

    path = parsed.path.rstrip("/") or "/"
    is_letter = bool(VIMM_SECTION_PATH_RE.fullmatch(path))
    query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    is_number_section = (
        path == "/vault/"
        and query.get("p") == "list"
        and query.get("system", "").upper() == "PS3"
        and query.get("section", "").lower() == "number"
    )
    if not (is_letter or is_number_section):
        raise ValueError(
            "Use a PS3 listing section URL (/vault/PS3/A-Z or the numbered PS3 list)"
        )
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
            raw = response.read(MAX_HTML_BYTES + 1)
            if len(raw) > MAX_HTML_BYTES:
                raise RuntimeError(
                    f"Vimm listing exceeded the {MAX_HTML_BYTES // 1024 // 1024} MiB safety limit"
                )
            return raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Vimm returned HTTP {exc.code}; no challenge bypass is attempted"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Vimm: {exc.reason}") from exc


def fetch_vimm_homepage(timeout: int = 25) -> str:
    """Read Vimm's public status notice; never solve or evade a bot challenge."""
    req = urllib.request.Request(
        "https://vimm.net/",
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"Vimm homepage returned HTTP {response.status}")
            final = urllib.parse.urlparse(response.geturl())
            if final.scheme != "https" or final.hostname != "vimm.net":
                raise RuntimeError("Vimm homepage redirected outside the official HTTPS host")
            charset = response.headers.get_content_charset() or "utf-8"
            raw = response.read(MAX_HTML_BYTES + 1)
            if len(raw) > MAX_HTML_BYTES:
                raise RuntimeError("Vimm homepage exceeded the status-page size limit")
            html = raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Vimm homepage returned HTTP {exc.code}; no challenge bypass is attempted"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not read Vimm homepage status: {exc.reason}") from exc

    lower = html.lower()
    if "cf-chl-" in lower or ("cloudflare" in lower and "challenge" in lower):
        raise RuntimeError("Vimm returned an anti-bot challenge; no bypass is attempted")
    return html


def import_catalog(
    start_url: str | None = None,
    max_pages: int = 27,
    delay: float = 0.5,
    status: dict[str, Any] | None = None,
) -> list[VaultEntry]:
    """Import the numeric and A-Z PS3 listings, not the homepage's featured rows."""
    urls = [validate_listing_url(start_url).geturl()] if start_url else default_listing_urls()
    if not 1 <= max_pages <= len(default_listing_urls()):
        raise ValueError(f"max_pages must be between 1 and {len(default_listing_urls())}")
    if delay < 0 or delay > 10:
        raise ValueError("delay must be between 0 and 10 seconds")
    urls = urls[:max_pages] if start_url is None else urls

    homepage = fetch_vimm_homepage()
    homepage_lower = homepage.lower()
    if "cf-chl-" in homepage_lower or (
        "cloudflare" in homepage_lower and "challenge" in homepage_lower
    ):
        raise RuntimeError("Vimm returned an anti-bot challenge; no bypass is attempted")
    downloads_offline = downloads_are_offline(homepage)
    if status is not None:
        status["downloads_offline"] = downloads_offline

    entries: dict[str, VaultEntry] = {}
    for index, url in enumerate(urls):
        if index and delay:
            time.sleep(delay)
        html = fetch_listing(url)
        lower = html.lower()
        if "cf-chl-" in lower or ("cloudflare" in lower and "challenge" in lower):
            raise RuntimeError("Vimm returned an anti-bot challenge; no bypass is attempted")
        if downloads_are_offline(html):
            downloads_offline = True
            if status is not None:
                status["downloads_offline"] = True

        parser = ListingParser(url)
        parser.feed(html)
        entries.update(parser.entries)

    return sorted(entries.values(), key=lambda item: (item.title.casefold(), item.vimm_id))


def write_catalog(
    entries: list[VaultEntry],
    out: Path,
    source_url: str,
    downloads_offline: bool = True,
):
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "pss.vimm-catalog.v3",
        "source": "Vimm's Lair PS3 Vault",
        "source_url": source_url,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "downloads_offline": downloads_offline,
        "source_status": (
            "Vimm's homepage reports Vault downloads offline; item pages are not treated as downloadable."
            if downloads_offline else
            "Vimm's homepage does not report a Vault-wide download outage; availability must still be verified per official item page."
        ),
        "purpose": "Metadata-only index linking to official item pages. No file URLs, POST tokens, cookies, or anti-bot challenge data are stored.",
        "pkgi_compatible": False,
        "item_count": len(entries),
        "items": [asdict(entry) for entry in entries],
    }
    json_text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    # Versioned filenames avoid stale static-host/CDN responses. Keep older
    # paths for compatibility with existing consumers.
    (out / "vimm-ps3-catalog-v6.json").write_text(
        json_text, encoding="utf-8"
    )
    (out / "vimm-ps3-catalog-v5.json").write_text(
        json_text, encoding="utf-8"
    )
    (out / "vimm-ps3-catalog-v4.json").write_text(
        json_text, encoding="utf-8"
    )
    (out / "vimm-ps3-catalog-v3.json").write_text(
        json_text, encoding="utf-8"
    )
    (out / "vimm-ps3-catalog.json").write_text(
        json_text, encoding="utf-8"
    )
    with (out / "vimm-ps3-catalog.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "vimm_id", "title", "region", "version", "languages", "rating",
                "platform", "page_url", "file_format", "pkgi_compatible", "source",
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
        description="Import Vimm PS3 listing metadata and validate a separate PKGi .pkg manifest"
    )
    parser.add_argument(
        "--url", default=None,
        help="Import one specific Vimm PS3 section instead of all 27 sections",
    )
    parser.add_argument(
        "--max-pages", "--max-sections", dest="max_pages", type=int, default=27,
        help="Maximum number of sections to scan (1-27; default: 27)",
    )
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between listing requests in seconds")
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
            status: dict[str, Any] = {"downloads_offline": True}
            entries = import_catalog(args.url, args.max_pages, args.delay, status)
            write_catalog(
                entries,
                args.output_dir,
                args.url or "https://vimm.net/vault/PS3",
                bool(status.get("downloads_offline")),
            )
            print(f"Vimm PS3 metadata entries: {len(entries)}")
            print(f"Catalog written to: {args.output_dir.resolve()}")
            if status.get("downloads_offline"):
                print("Vimm reports Vault downloads offline; PSS records metadata only.")
            print("No Vimm download URLs were collected or exported.")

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
