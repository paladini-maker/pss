# PSS — PS3 browser catalog

PSS is a static multi-source catalogue designed for the legacy PlayStation 3 web browser. It uses plain HTML/CSS/ES5 JavaScript with no frameworks or build step.

## Sources

### Vimm's Lair — PS3 Vault

PSS indexes title metadata from Vimm's PS3 listing and includes a dedicated **Direct download** column. The current snapshot has no verified direct download URLs, so every entry correctly displays "NO DISPONIBLE" rather than pretending a title page is a file download.

**Security status (checked 2026-12-25):** Vimm suffered a security incident on 2026-12-21. A volunteer moderator reported that malicious files had replaced download links and that the site was offline while the damage was assessed, with no ETA for restoration. Do not publish or use Vimm download links until the site confirms recovery and the individual destinations and file types can be independently verified.

Each metadata record has optional `download_url` and `download_verified` fields. The PS3 browser UI only displays a download link when `download_verified` is explicitly `true` and the URL uses HTTPS on `vimm.net` or one of its subdomains. This hostname check is not a malware scan; an operator must verify the returned file and redirect chain before setting the flag. The current importer does not yet collect direct download URLs from item pages.

The catalogue is divided into 26 alphabetic sections plus a numeric section. Refresh it from a PC with:

    python -m pip install -e .
    python -m pss.vimm_pkgi --output-dir data --max-sections 27

This updates:
- \`data/vimm-ps3-catalog.json\`
- \`data/vimm-ps3-catalog.csv\`

The importer collects title IDs, names, region, version, languages and ratings. The current snapshot contains 1,178 unique visible title entries across the 27 listing sections. Vimm separately reported 4,400 of 4,524 known PS3 media (97.3%) in its Vault completion status. These are different measures. Direct download URL extraction remains disabled until Vimm confirms the security incident is resolved and file destinations can be validated.

It writes both the canonical versioned web asset `data/vimm-ps3-catalog-v3.json` and the compatibility path `data/vimm-ps3-catalog.json`. The website reads the versioned path to avoid stale CDN copies of the original empty file.

### MiNERVA Archive — Redump PS3

The website links to MiNERVA's public Redump PlayStation 3 directory and its DAT metadata file. The DAT identifies 4,477 entries and is dated 2026-02-27. The parent Redump directory listed the PS3 folder as 38.40 TB when checked on 2026-12-25; that is the directory's aggregate size, not a single downloadable file.

MiNERVA uses BitTorrent distribution. These are not ordinary direct HTTP downloads. The PSS page links to MiNERVA's directory and documentation; it does not scrape or republish torrent files, magnet links, disc keys, or commercial game downloads.

### Swarm — PS3 torrent client

The page links to the independent [Swarm PS3 project](https://github.com/mohasi/ps3-dev/tree/main/apps/swarm), its [tutorial](https://github.com/mohasi/ps3-dev/blob/main/apps/swarm/TUTORIAL.md), and the published [Swarm PKG build 191](https://github.com/mohasi/ps3-dev/releases/download/191-3541f8d/swarm.pkg) (release dated 2026-09-11). Swarm is a separate homebrew application; it is not part of PSS or the PS3 browser. Browser-to-app magnet handoff is not assumed or guaranteed. Check the project's release notes and tutorial before installing; this link is a third-party homebrew package, not a PSS build.

### Brewology — PS3 Homebrew Store

The page links to Brewology's PS3 homebrew store for applications and tools distributed as PKG packages. PSS does not mirror those files.

## Website

Entry point: \`index.html\`.

Features:
- Lightweight Vimm metadata search and pagination.
- Region filtering.
- External source links for Vimm, MiNERVA, Swarm and Brewology.
- Direct HTTPS PKG links from \`data/authorized-downloads.json\`, limited to packages whose publisher permits distribution.
- Conservative browser code: XMLHttpRequest and ES5 JavaScript; no fetch, modules, frameworks, CSS Grid or Flexbox.

## Enable GitHub Pages

No custom GitHub Actions workflow is needed.

1. Open **Settings → Pages**.
2. Choose **Deploy from a branch**.
3. Choose branch **main**, folder **/(root)**.
4. Save.

Expected project URL:

    https://paladini-maker.github.io/pss/

## Direct homebrew PKG downloads

Edit \`data/authorized-downloads.json\` only for packages the publisher permits you to redistribute. Example:

    {
      "schema": "pss.authorized-downloads.v1",
      "items": [
        {
          "rights_confirmed": true,
          "name": "Example homebrew app",
          "description": "Optional description",
          "pkg_url": "https://downloads.example.org/example.pkg",
          "size": 12345678
        }
      ]
    }

The site links directly to the HTTPS .pkg URL and does not rehost it. The rights flag is a publisher/operator assertion, not an automated rights check. GitHub Pages is for the website and small metadata files, not large packages.

PS3 browser download behavior varies by firmware and server response headers. The page cannot guarantee where the console saves a downloaded file or whether Package Manager will list it.

## PKGi manifest validation

PSS can separately validate a manifest of direct HTTPS .pkg URLs and route package records to the appropriate PKGi database file. It never derives packages or license data from Vimm or MiNERVA.

Example:

    [
      {
        "rights_confirmed": true,
        "content_id": "UP0000-NPXX99999_00-0000112223333000",
        "type": 8,
        "name": "Example homebrew app",
        "description": "Optional description",
        "pkg_url": "https://downloads.example.org/example.pkg",
        "size": 12345678,
        "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
      }
    ]

Run:

    python -m pss.vimm_pkgi --skip-vimm --output-dir out --pkg-manifest authorized-pkgs.json

Type 0 and 1 use \`pkgi_games.txt\`; types 2–9 use their corresponding database files. Rejected records go to \`pkgi-rejected.json\`. PSS does not infer, generate or distribute RAP/license data.

## Tests

    $env:PYTHONPATH = "src"
    python -m unittest discover -s tests -v

## References

- [Vimm's Lair PS3 Vault](https://vimm.net/vault/PS3)
- [MiNERVA PS3 Redump directory](https://minerva-archive.org/browse/Redump/Sony%20-%20PlayStation%203/)
- [MiNERVA FAQ](https://minerva-archive.org/faq/)
- [Swarm PS3 client](https://github.com/mohasi/ps3-dev/tree/main/apps/swarm)
- [Swarm PKG build 191](https://github.com/mohasi/ps3-dev/releases/download/191-3541f8d/swarm.pkg)
- [Swarm tutorial](https://github.com/mohasi/ps3-dev/blob/main/apps/swarm/TUTORIAL.md)
- [Brewology PS3 Store](https://store.brewology.com/ps3/)
- [PKGi PS3](https://github.com/bucanero/pkgi-ps3)

PSS is independent and is not affiliated with Vimm's Lair, MiNERVA, Brewology, Sony, or PKGi.
