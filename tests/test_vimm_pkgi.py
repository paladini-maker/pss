import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pss.vimm_pkgi import (
    ListingParser,
    VaultEntry,
    default_listing_urls,
    export_pkgi,
    import_catalog,
    validate_listing_url,
    write_catalog,
    downloads_are_offline,
)


class ListingParserTests(unittest.TestCase):
    def test_parses_visible_ps3_catalog_row_and_metadata(self):
        html = '''
        <table class="hovertable">
          <tr><th>Title</th><th>Region</th><th>Version</th><th>Languages</th><th>Rating</th></tr>
          <tr>
            <td><a href="/vault/999999" style="display:none">9</a>
                <img src="/images/icons/disc.svg"/>
                <a href="/vault/12345">Example &amp; Game</a></td>
            <td><img class="flag" title="USA"/><img class="flag" title="Argentina"/></td>
            <td>1.02</td><td>en es fr</td><td><a href="/vault/?p=rating&amp;id=12345">8.7</a></td>
          </tr>
          <tr>
            <td><a href="/vault/67890">Another Game</a></td>
            <td><img title="Europe"/></td><td>1.0</td><td>en</td><td>7.5</td>
          </tr>
        </table>
        '''
        parser = ListingParser("https://vimm.net/vault/PS3/A")
        parser.feed(html)
        self.assertEqual(set(parser.entries), {"12345", "67890"})
        item = parser.entries["12345"]
        self.assertEqual(item.title, "Example & Game")
        self.assertEqual(item.region, "USA, Argentina")
        self.assertEqual(item.version, "1.02")
        self.assertEqual(item.languages, "en es fr")
        self.assertEqual(item.rating, "8.7")
        self.assertFalse(item.pkgi_compatible)
        self.assertEqual(item.page_url, "https://vimm.net/vault/12345")

    def test_ignores_hidden_and_non_title_links(self):
        html = '''
        <table><tr>
          <td>
            <a href="/vault/111" style="display:none">Hidden decoy</a>
            <a href="/vault/222" aria-hidden="true">Hidden too</a>
            <a href="/vault/PS2">PS2</a>
            <a href="https://evil.example/vault/333">External</a>
            <a href="/vault/444">Visible Title</a>
          </td>
          <td></td><td>1.0</td><td>-</td><td>8.0</td>
        </tr></table>
        '''
        parser = ListingParser("https://vimm.net/vault/PS3/A")
        parser.feed(html)
        self.assertEqual(list(parser.entries), ["444"])

    def test_default_listing_routes_cover_number_and_a_to_z(self):
        urls = default_listing_urls()
        self.assertEqual(len(urls), 27)
        self.assertEqual(urls[0], "https://vimm.net/vault/PS3/A")
        self.assertEqual(urls[25], "https://vimm.net/vault/PS3/Z")
        self.assertEqual(urls[26], "https://vimm.net/vault/?p=list&system=PS3&section=number")

    def test_listing_url_accepts_only_ps3_sections(self):
        valid = (
            "https://vimm.net/vault/PS3/A",
            "https://vimm.net/vault/PS3/Z",
            "https://vimm.net/vault/?p=list&system=PS3&section=number",
        )
        invalid = (
            "https://vimm.net/vault/PS3",
            "https://vimm.net/vault/PS2/A",
            "http://vimm.net/vault/PS3/A",
            "https://evil.example/vault/PS3/A",
            "https://vimm.net/vault/12345",
            "https://vimm.net/vault/?p=list&system=PS2&section=number",
        )
        for url in valid:
            with self.subTest(url=url):
                validate_listing_url(url)
        for url in invalid:
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_listing_url(url)

    def test_import_catalog_scans_sections_and_deduplicates(self):
        html = '''
        <table><tr><td><a href="/vault/100">Alpha</a></td>
        <td><img title="USA"/></td><td>1.0</td><td>en</td><td>9.0</td></tr></table>
        '''
        status = {}
        with patch("pss.vimm_pkgi.fetch_vimm_homepage", return_value="<html>Vault is online.</html>"), patch(
            "pss.vimm_pkgi.fetch_listing", side_effect=[html, html, html]
        ) as fetch:
            entries = import_catalog(max_pages=3, delay=0, status=status)
        self.assertEqual(len(entries), 1)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in fetch.call_args_list],
            default_listing_urls()[:3],
        )
        self.assertFalse(status.get("downloads_offline", False))

    def test_detects_vimm_download_outage_status(self):
        html = '''
        <p>All downloads in The Vault are temporarily offline.</p>
        <table><tr><td><a href="/vault/100">Alpha</a></td>
        <td></td><td>1.0</td><td>en</td><td>9.0</td></tr></table>
        '''
        status = {}
        with patch("pss.vimm_pkgi.fetch_vimm_homepage", return_value="<html>Vault is online.</html>"), patch(
            "pss.vimm_pkgi.fetch_listing", return_value=html
        ):
            import_catalog(max_pages=1, delay=0, status=status)
        self.assertTrue(status["downloads_offline"])

    def test_restoration_update_overrides_historical_offline_notice(self):
        html = '''
        <p>Downloads in The Vault will continue to be offline while work is finished.</p>
        <p>Update: The Vault has been scrubbed and all files are back online.</p>
        '''
        self.assertFalse(downloads_are_offline(html))

    def test_new_offline_update_overrides_older_restoration_notice(self):
        html = '''
        <p>Update: The Vault has been scrubbed and all files are back online.</p>
        <p>Update: Downloads in The Vault are temporarily offline again.</p>
        '''
        self.assertTrue(downloads_are_offline(html))

    def test_detects_offline_notice_on_homepage(self):
        html = '''
        <p>Downloads in The Vault will continue to be offline while work is finished.</p>
        '''
        listing = '''
        <table><tr><td><a href="/vault/100">Alpha</a></td>
        <td></td><td>1.0</td><td>en</td><td>9.0</td></tr></table>
        '''
        status = {}
        with patch("pss.vimm_pkgi.fetch_vimm_homepage", return_value=html), patch(
            "pss.vimm_pkgi.fetch_listing", return_value=listing
        ):
            import_catalog(max_pages=1, delay=0, status=status)
        self.assertTrue(status["downloads_offline"])

    def test_rejects_cloudflare_challenge_on_homepage_without_bypass(self):
        challenge = "<html><title>Cloudflare challenge</title><div id='cf-chl-widget'></div></html>"
        with patch("pss.vimm_pkgi.fetch_vimm_homepage", return_value=challenge):
            with self.assertRaisesRegex(RuntimeError, "anti-bot challenge"):
                import_catalog(max_pages=1, delay=0, status={})

    def test_writer_defaults_to_offline_and_writes_versioned_v5(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entry = VaultEntry(
                vimm_id="100",
                title="Alpha",
                page_url="https://vimm.net/vault/100",
            )
            write_catalog([entry], root, "https://vimm.net/vault/PS3")
            payload = json.loads((root / "vimm-ps3-catalog-v6.json").read_text(encoding="utf-8"))
            self.assertTrue(payload["downloads_offline"])
            self.assertIn("metadata-only", payload["purpose"])
            self.assertTrue((root / "vimm-ps3-catalog-v5.json").exists())
            self.assertTrue((root / "vimm-ps3-catalog-v4.json").exists())


class PkgiExportTests(unittest.TestCase):
    def test_rejects_disc_image_and_unconfirmed_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([
                {
                    "rights_confirmed": True,
                    "name": "Disc image",
                    "content_id": "UP0000-ABCDE_00-0000000000000000",
                    "pkg_url": "https://example.org/game.iso",
                    "size": 123,
                },
                {
                    "rights_confirmed": False,
                    "name": "Unconfirmed",
                    "content_id": "UP0000-ABCDE_00-0000000000000000",
                    "pkg_url": "https://example.org/app.pkg",
                    "size": 123,
                },
            ]), encoding="utf-8")
            accepted, rejected = export_pkgi(manifest, root / "out")
            self.assertEqual(accepted, 0)
            self.assertEqual(len(rejected), 2)
            self.assertEqual((root / "out" / "pkgi_games.txt").read_text(), "")

    def test_exports_each_pkg_type_to_its_pkgi_database(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([
                {
                    "rights_confirmed": True,
                    "name": "Homebrew Game",
                    "content_id": "UP0000-ABCDE_00-0000000000000000",
                    "type": 1,
                    "pkg_url": "https://downloads.example.org/game.pkg",
                    "size": 2048,
                },
                {
                    "rights_confirmed": True,
                    "name": "Homebrew Utility",
                    "content_id": "UP0000-ABCDE_00-0000000000000001",
                    "type": 8,
                    "pkg_url": "https://downloads.example.org/tool.pkg",
                    "size": 4096,
                },
            ]), encoding="utf-8")
            accepted, rejected = export_pkgi(manifest, root / "out")
            self.assertEqual((accepted, rejected), (2, []))
            game_lines = (root / "out" / "pkgi_games.txt").read_text().splitlines()
            app_lines = (root / "out" / "pkgi_apps.txt").read_text().splitlines()
            self.assertEqual(len(game_lines), 1)
            self.assertEqual(len(app_lines), 1)
            self.assertEqual(game_lines[0].split(",")[1], "1")
            self.assertEqual(app_lines[0].split(",")[1], "8")

    def test_rejects_invalid_type_and_malformed_manifest_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            valid_base = {
                "rights_confirmed": True,
                "content_id": "UP0000-ABCDE_00-0000000000000000",
                "pkg_url": "https://downloads.example.org/tool.pkg",
                "size": 2048,
                "name": "Example",
            }
            invalid_type = {**valid_base, "type": 99}
            boolean_type = {**valid_base, "type": True}
            manifest.write_text(json.dumps([invalid_type, boolean_type, "not an object"]), encoding="utf-8")
            accepted, rejected = export_pkgi(manifest, root / "out")
            self.assertEqual(accepted, 0)
            self.assertEqual(len(rejected), 3)
            self.assertIn("type must be an integer", rejected[0]["reason"])

    def test_accepts_rights_confirmed_direct_pkg_and_normalizes_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([{
                "rights_confirmed": True,
                "name": "Example, App",
                "content_id": "UP0000-ABCDE_00-0000000000000000",
                "type": 8,
                "description": "Example\ndescription",
                "pkg_url": "https://downloads.example.org/app.pkg",
                "size": 2048,
                "sha256": "a" * 64,
            }]), encoding="utf-8")
            accepted, rejected = export_pkgi(manifest, root / "out")
            self.assertEqual(accepted, 1)
            self.assertEqual(rejected, [])
            line = (root / "out" / "pkgi_apps.txt").read_text().strip()
            fields = line.split(",")
            self.assertEqual(fields[2], "Example App")
            self.assertEqual(fields[3], "Example description")
            self.assertTrue(line.endswith("," + "A" * 64))


if __name__ == "__main__":
    unittest.main()
