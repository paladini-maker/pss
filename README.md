# PSS — PS3 browser catalog

PSS is a static multi-source catalogue designed for the legacy PlayStation 3 web browser. It uses plain HTML/CSS/ES5 JavaScript with no frameworks or build step.

## Sources

### Vimm's Lair — PS3 Vault

PSS indexes title metadata from Vimm's PS3 listing. Each row links to that exact title's official Vimm page. The action label changes with the verified Vault-wide status: when downloads are offline it reads **Title page · downloads offline**, rather than implying a working download.

**Status (checked 2026-12-25):** Vimm's homepage says downloads in The Vault remain offline following the 2026-12-21 security incident. The PS3 Vault listing is readable, but the PS3 title pages checked during this update display **Download unavailable**. The main PS3 Vault page shows 4,520 of 4,524 known media (99.91%); the recent-upload view showed 4,479 of 4,524, so the two Vimm views currently disagree. The PSS snapshot contains 1,178 metadata entries; it is not a full archive mirror.

**Why PSS cannot provide a one-click Vimm file download right now:** Vimm's Vault downloads are currently shut off, and the item pages checked show no active download form. The site also uses Cloudflare Turnstile to block automated access. There is no current file URL or active first-party form for PSS to submit. PSS therefore does not proxy the Vault, evade Turnstile, forge POST tokens, or claim that a title-page link is a direct file. When Vimm officially restores downloads, its supported browser flow can be re-evaluated against live pages.

Do not replace this with a guessed `?mediaId=` GET URL or an unverified relay. A dynamic service cannot create a valid download while Vimm itself has downloads disabled, and it must not bypass the site's anti-bot controls.

The catalogue is divided into 26 alphabetic sections plus a numeric section. Refresh it from a PC with:

    python -m pip install -e .
    python -m pss.vimm_pkgi --output-dir data --max-sections 27

This updates:
- \`data/vimm-ps3-catalog.json\`
- \`data/vimm-ps3-catalog.csv\`

The importer collects title IDs, names, region, version, languages and ratings. The current snapshot contains 1,178 unique visible title entries across the 27 listing sections. On 2026-12-25, Vimm's main PS3 page reported 4,520 of 4,524 known media while its recent-upload view reported 4,479; these are inconsistent source-page totals and neither is the count of PSS metadata rows. PSS does not mirror or cache game archives.

It checks Vimm's public homepage for the Vault-wide outage notice before scanning listings, and stops rather than bypassing Cloudflare challenges. It writes `data/vimm-ps3-catalog-v5.json`, retaining v4, v3 and the unversioned compatibility path. The website reads v5 so cached earlier status cannot hide the current outage.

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

## Optional Vimm download gateway

PSS includes a separate Cloudflare Worker in `worker/`. When configured, it reads the current official Vimm title form and submits the same hidden POST fields to `dl3.vimm.net`. It does not guess file URLs or generate tokens. If Vimm shows its Vault-wide outage, a title has no active form, or a human-verification challenge appears, the Worker stops and sends the user to the official item page.

The Worker is not hosted by GitHub Pages. Deploy it from a PC with Node.js:

    cd worker
    npm install
    npx wrangler login
    npm test
    npm run deploy

After Wrangler prints the `workers.dev` URL, edit `data/download-config.json`:

    {
      "schema": "pss.download-config.v1",
      "vimm_download_gateway": "https://pss-vimm-download.<your-workers-subdomain>.workers.dev"
    }

Commit the real Worker URL to `main`. PSS will use the gateway only when this URL is configured and the catalogue status says downloads are not offline. The initial config deliberately leaves it blank.

The Worker source and its local tests are in [worker/](worker/README.md). The live gateway still depends on Vimm restoring downloads and publishing the official form on each requested title.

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
