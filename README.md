# PSS — Vimm PS3 catalog metadata importer / PKGi validator

PSS imports **catalog metadata only** from the public Vimm PS3 Vault listing and writes JSON/CSV indexes. It does not resolve, extract, proxy, or publish game-file download URLs.

## Why Vimm cannot be a direct PKGi source

Vimm's PS3 Vault is a disc-title catalog. Its PS3 entries are disc-image or archive-based content, not PlayStation Network installable .pkg packages. PKGi PS3 installs .pkg files and expects records in this format:

    contentid,type,name,description,rap,url,size,checksum

Putting an ISO, .dec.iso, .7z, or JB-folder URL into PKGi's url field does not convert it into a PKG. PKGi would receive the wrong file type and could not install it. See the [PKGi PS3 database specification](https://github.com/bucanero/pkgi-ps3/blob/master/docs/README.md).

## What this tool does

- Reads the Vimm PS3 Vault listing with bounded pagination and response sizes.
- Collects numeric PS3 Vault title IDs, title labels, and title-page URLs only.
- Filters out links to other platform vaults, external hosts, and download endpoints.
- Writes vimm-ps3-catalog.json and vimm-ps3-catalog.csv as a metadata-only companion catalog.
- Marks all Vimm entries as pkgi_compatible: false; it does not create PKGi download records from Vimm.
- Can export a separate manifest of direct HTTPS .pkg URLs when the operator explicitly asserts that they have the rights to use/distribute those packages.
- Routes valid package records to the correct PKGi database by type (pkgi_games.txt, pkgi_dlcs.txt, pkgi_apps.txt, etc.).
- Writes rejected manifest rows to pkgi-rejected.json with a reason.
- Does not infer, generate, or distribute RAP/license data.
- Does not bypass Cloudflare or other access controls. If Vimm returns a challenge, it stops.

## Requirements

Python 3.10+. Standard library only.

## Install and import the Vimm PS3 catalog

From the repository root, install the local package once:

    python -m pip install -e .

Then run the importer:

    python -m pss.vimm_pkgi --output-dir out --max-pages 10

This creates:

- out/vimm-ps3-catalog.json
- out/vimm-ps3-catalog.csv

The result is a searchable metadata catalog, not a Vimm download source for PKGi.

## Export a separate authorized PKGi manifest

Create authorized-pkgs.json with direct .pkg package URLs that you have the right to use/distribute:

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

Run both the Vimm importer and PKGi exporter:

    python -m pss.vimm_pkgi --output-dir out --pkg-manifest authorized-pkgs.json

Or export the separate PKG manifest without contacting Vimm:

    python -m pss.vimm_pkgi --skip-vimm --output-dir out --pkg-manifest authorized-pkgs.json

PKGi records are written to the database matching the validated type. Type 0 and 1 use pkgi_games.txt; type 2-9 use their corresponding database files. The rights_confirmed flag is an operator assertion, not an automated rights check. The example fields are placeholders, not real package links or licenses.

## Tests

    $env:PYTHONPATH = "src"
    python -m unittest discover -s tests -v

## References

- [Vimm's Lair — PS3 Vault](https://vimm.net/vault/PS3)
- [PKGi PS3](https://github.com/bucanero/pkgi-ps3)

PSS is independent and is not affiliated with Vimm's Lair, Sony, or PKGi.
