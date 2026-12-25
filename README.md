# PSS — PS3 browser catalog

PSS is a static multi-source catalogue designed for the legacy PlayStation 3 web browser. It uses plain HTML/CSS/ES5 JavaScript with no frameworks or build step.

## Sources

### Vimm's Lair — PS3 Vault

PSS indexes title metadata from Vimm's PS3 listing. Each row links to that exact title's official Vimm page and provides an **Open download** button.

**Recovery status (checked 2026-12-25):** Vimm's Vault is reachable again. Its recent-upload PS3 page reports 4,479 of 4,524 known media (99.01%) and a Redump scan dated 2026-12-24. We confirmed that several recent PS3 item pages now expose a working-looking download form, while other older sample pages still display "Download unavailable". Availability is therefore per title, not a blanket promise for every catalogue entry.

**Why PSS does not store a direct file URL:** Vimm's current download flow is not a permanent GET link. A title page renders a form that sends a POST to `dl3.vimm.net` with a `mediaId` and a `token`. We fetched the same title page more than once and observed a different token on a fresh render. Saving that token in a static JSON file would make the button dependent on an expired or stale value. The PSS button therefore opens the exact Vimm title page, where Vimm creates the current form and handles its own download flow. This is the most reliable behavior available to a GitHub Pages-only site; it is not a one-click direct-file URL.

Do not replace this with a guessed `?mediaId=` GET URL: that is not Vimm's current download method. A true one-click relay would require a dynamic service and fresh first-party form context; GitHub Pages alone cannot provide that.

The catalogue is divided into 26 alphabetic sections plus a numeric section. Refresh it from a PC with:

    python -m pip install -e .
    python -m pss.vimm_pkgi --output-dir data --max-sections 27

This updates:
- \`data/vimm-ps3-catalog.json\`
- \`data/vimm-ps3-catalog.csv\`

The importer collects title IDs, names, region, version, languages and ratings. The current snapshot contains 1,178 unique visible title entries across the 27 listing sections. Vimm's public PS3 page separately reports 4,479 of 4,524 known media (99.01%) as of 2026-12-25. These are different measures. PSS retains 1,178 unique visible title entries; it does not mirror or cache game archives.

It writes the current cache-busted web asset `data/vimm-ps3-catalog-v4.json`, retains `data/vimm-ps3-catalog-v3.json` for compatibility, and also updates `data/vimm-ps3-catalog.json`. The website reads the v4 path so old browser/CDN copies of v3 cannot hide the refreshed status.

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
