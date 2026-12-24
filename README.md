# PSS — Vimm PS3 catalog metadata importer / PKGi validator

PSS imports **catalog metadata only** from the Vimm PS3 Vault listing and writes JSON/CSV indexes. It does not extract, resolve, proxy, or publish game-file download URLs.

## Why Vimm cannot be a normal PKGi source

Vimm's PS3 Vault is a disc-title catalog. PS3 items are disc-image / JB-folder style content (sometimes inside an archive), not PlayStation Network installable `.pkg` files. PKGi PS3 expects package records in this format:

```text
contentid,type,name,description,rap,url,size,checksum
```

Putting an ISO, `.dec.iso`, `.7z`, or JB-folder URL into PKGi's `url` field does not convert it into a PKG. PKGi would download a non-PKG file and the PS3 package installer could not install it.

## What this tool does

- Reads Vimm's public PS3 Vault listing page(s), with bounded pagination and request sizes.
- Collects title-page labels and URLs only; it never visits title pages or download endpoints.
- Writes `vimm-ps3-catalog.json` and `vimm-ps3-catalog.csv` as a metadata-only companion catalog.
- Creates a PKGi `pkgi_games.txt` only from a separate manifest containing direct HTTPS `.pkg` URLs, valid Content IDs, file sizes, optional SHA-256, and an explicit `rights_confirmed: true` assertion.
- Reports rejected manifest rows in `pkgi-rejected.json`.
- Does not infer, generate, or distribute RAP/license data.
- Does not bypass Cloudflare or other access controls. If Vimm returns a challenge, it stops.

## Requirements

Python 3.10+. Standard library only.

## Use

```powershell
python src/pss/vimm_pkgi.py --output-dir out --max-pages 10
```

The output is a metadata catalog, **not a Vimm download source for PKGi**. A PKGi database is intentionally not generated from Vimm entries.

## Optional: export a separate authorized PKG manifest

Create `authorized-pkgs.json` with direct `.pkg` package URLs that you have the right to use/distribute:

```json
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
```

Then run:

```powershell
python src/pss/vimm_pkgi.py --output-dir out --pkg-manifest authorized-pkgs.json
```

This creates `out/pkgi_games.txt` in PKGi's eight-column format. The example fields are placeholders, not real package links or licenses. The `rights_confirmed` flag is an operator assertion, not an automated rights check.

## Tests

```powershell
python -m unittest discover -s tests -v
```

## References

- [Vimm's Lair — PS3 Vault](https://vimm.net/vault/PS3)
- [PKGi PS3](https://github.com/bucanero/pkgi-ps3)

PSS is independent and is not affiliated with Vimm's Lair, Sony, or PKGi.
