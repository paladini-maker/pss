# PSS — PS3 browser catalog and Vimm metadata importer

PSS provides a small static website designed for the legacy PlayStation 3 web browser, plus a Vimm PS3 Vault metadata importer. The website is served as plain HTML/CSS/ES5 JavaScript and has no framework, account, tracker, or build dependency.

**Important:** Vimm's PS3 Vault is a disc-title catalog. PSS indexes its public metadata only; it does not resolve, mirror, extract, proxy, or publish commercial game-file download URLs. The direct-download section is for authorized homebrew or other PKG packages that you have the right to distribute.

## Website

The entry point is \`index.html\` in the repository root.

Features:
- Lightweight title search and pagination.
- Vimm PS3 title metadata loaded from \`data/vimm-ps3-catalog.json\`.
- Direct HTTPS links to authorized \`.pkg\` files loaded from \`data/authorized-downloads.json\`.
- Conservative browser code: XMLHttpRequest and ES5 JavaScript; no fetch, modules, frameworks, CSS Grid, or Flexbox.
- Large controls and high-contrast layout for TV viewing.

### Enable GitHub Pages

No custom GitHub Actions workflow is needed. In the repository:

1. Open **Settings → Pages**.
2. Under **Build and deployment**, select **Deploy from a branch**.
3. Select branch **main** and folder **/(root)**.
4. Click **Save**.

GitHub Pages will publish the root \`index.html\`. The expected project-site URL is:

    https://paladini-maker.github.io/pss/

The site is public. Do not place private files, credentials, or personal data in the published repository. GitHub Pages may take a short time to publish after the setting is saved.

### Populate the Vimm metadata catalog

Python 3.10+ is required only to refresh the catalog from a PC; the PS3 itself needs only the website.

From a clone of this repository:

    python -m pip install -e .
    python -m pss.vimm_pkgi --output-dir data --max-pages 50

This updates:

- \`data/vimm-ps3-catalog.json\`
- \`data/vimm-ps3-catalog.csv\`

Commit and push those two updated files to \`main\`; Pages will serve the new catalog on its next publish. If Vimm blocks the request or returns an anti-bot challenge, the importer stops instead of bypassing it. It collects title labels and IDs only.

## Why Vimm cannot be a direct PKGi source

Vimm's PS3 Vault contains disc-title metadata. Disc images and archives such as ISO, \`.dec.iso\`, \`.7z\`, or JB-folder content are not PlayStation Network installable \`.pkg\` packages. PKGi PS3 expects a package database in this format:

    contentid,type,name,description,rap,url,size,checksum

Putting an ISO or archive URL into PKGi's \`url\` field does not convert it into a PKG. PKGi would receive the wrong file type and could not install it. See the [PKGi PS3 database specification](https://github.com/bucanero/pkgi-ps3/blob/master/docs/README.md).

## Publish authorized direct PKG downloads on the website

Edit \`data/authorized-downloads.json\` and add only packages you have the right to distribute:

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

The website links directly to the HTTPS \`.pkg\` URL; it does not rehost the package. The \`rights_confirmed\` field is the publisher's assertion, not an automated rights check. Use a stable direct file URL that does not require login, cookies, JavaScript challenges, or an intermediate download page. Large files should be hosted by a file host that permits direct public downloads; GitHub Pages is for the website and small metadata files, not large game packages.

The browser's download/save behavior varies by PS3 firmware and server response headers. The web page cannot guarantee where the PS3 browser stores a downloaded package or whether the system's Package Manager will list it.

## Optional: create a PKGi database from a separate authorized manifest

PSS can validate a separate manifest of direct HTTPS \`.pkg\` URLs and route each row to the correct PKGi database. It never derives package links or license data from Vimm.

Example \`authorized-pkgs.json\`:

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

    python -m pss.vimm_pkgi --output-dir out --pkg-manifest authorized-pkgs.json

Or skip Vimm and export only the separate manifest:

    python -m pss.vimm_pkgi --skip-vimm --output-dir out --pkg-manifest authorized-pkgs.json

Type 0 and 1 use \`pkgi_games.txt\`; type 2-9 use their corresponding database files. Rejected rows are written to \`pkgi-rejected.json\`. PSS does not infer, generate, or distribute RAP/license data.

## Tests

    $env:PYTHONPATH = "src"
    python -m unittest discover -s tests -v

## References

- [Vimm's Lair — PS3 Vault](https://vimm.net/vault/PS3)
- [PKGi PS3](https://github.com/bucanero/pkgi-ps3)
- [GitHub Pages: publishing from a branch](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

PSS is independent and is not affiliated with Vimm's Lair, Sony, or PKGi.
