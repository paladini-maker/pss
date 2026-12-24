import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pss.vimm_pkgi import (
    ListingParser,
    export_pkgi,
    import_catalog,
    validate_listing_url,
)


class ListingParserTests(unittest.TestCase):
    def test_only_collects_numeric_same_host_vault_title_pages(self):
        html = '''
        <a href="/vault/PS3">PS3</a>
        <a href="/vault/12345">Example Game</a>
        <a href="https://vimm.net/vault/67890">Another Game</a>
        <a href="/vault/PS2">PS2 Vault</a>
        <a href="/vault/12345/download">Download</a>
        <a href="https://vimm.net/files/game.iso">Download</a>
        <a href="https://evil.example/vault/999">External</a>
        '''
        parser = ListingParser("https://vimm.net/vault/PS3")
        parser.feed(html)
        self.assertEqual({x.title for x in parser.entries.values()}, {"Example Game", "Another Game"})
        self.assertEqual({x.vimm_id for x in parser.entries.values()}, {"12345", "67890"})
        self.assertTrue(all(x.pkgi_compatible is False for x in parser.entries.values()))

    def test_next_page_link(self):
        parser = ListingParser("https://vimm.net/vault/PS3")
        parser.feed('<a rel="next" href="/vault/PS3?page=2">Next</a>')
        self.assertEqual(parser.next_page, "https://vimm.net/vault/PS3?page=2")

    def test_listing_url_rejects_other_platforms_and_hosts(self):
        for url in (
            "https://vimm.net/vault/PS2",
            "http://vimm.net/vault/PS3",
            "https://evil.example/vault/PS3",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_listing_url(url)

    def test_import_catalog_deduplicates_across_pages(self):
        page_one = '<a href="/vault/100">Alpha</a><a rel="next" href="/vault/PS3?page=2">Next</a>'
        page_two = '<a href="/vault/100">Alpha Updated</a><a href="/vault/200">Beta</a>'
        with patch("pss.vimm_pkgi.fetch_listing", side_effect=[page_one, page_two]):
            entries = import_catalog(max_pages=2)
        self.assertEqual([entry.vimm_id for entry in entries], ["100", "200"])
        self.assertEqual(entries[0].title, "Alpha Updated")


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
