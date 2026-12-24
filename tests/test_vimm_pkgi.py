import json
import tempfile
import unittest
from pathlib import Path

from pss.vimm_pkgi import ListingParser, export_pkgi


class ListingParserTests(unittest.TestCase):
    def test_only_collects_same_host_vault_title_pages(self):
        html = '''
        <a href="/vault/PS3">PS3</a>
        <a href="/vault/12345">Example Game</a>
        <a href="https://vimm.net/vault/67890">Another Game</a>
        <a href="https://vimm.net/files/game.iso">Download</a>
        <a href="https://evil.example/vault/999">External</a>
        '''
        parser = ListingParser("https://vimm.net/vault/PS3")
        parser.feed(html)
        self.assertEqual({x.title for x in parser.entries.values()}, {"Example Game", "Another Game"})
        self.assertTrue(all(x.pkgi_compatible is False for x in parser.entries.values()))

    def test_next_page_link(self):
        parser = ListingParser("https://vimm.net/vault/PS3")
        parser.feed('<a rel="next" href="/vault/PS3?page=2">Next</a>')
        self.assertEqual(parser.next_page, "https://vimm.net/vault/PS3?page=2")


class PkgiExportTests(unittest.TestCase):
    def test_rejects_disc_image_and_unconfirmed_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([
                {"rights_confirmed": True, "name": "Disc image", "content_id": "UP0000-ABCDE_00-0000000000000000", "pkg_url": "https://example.org/game.iso", "size": 123},
                {"rights_confirmed": False, "name": "Unconfirmed", "content_id": "UP0000-ABCDE_00-0000000000000000", "pkg_url": "https://example.org/app.pkg", "size": 123},
            ]), encoding="utf-8")
            accepted, rejected = export_pkgi(manifest, root / "out")
            self.assertEqual(accepted, 0)
            self.assertEqual(len(rejected), 2)
            self.assertEqual((root / "out" / "pkgi_games.txt").read_text(), "")

    def test_accepts_rights_confirmed_direct_pkg(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps([{
                "rights_confirmed": True,
                "name": "Example App",
                "content_id": "UP0000-ABCDE_00-0000000000000000",
                "type": 8,
                "description": "Example description",
                "pkg_url": "https://downloads.example.org/app.pkg",
                "size": 2048,
                "sha256": "a" * 64,
            }]), encoding="utf-8")
            accepted, rejected = export_pkgi(manifest, root / "out")
            self.assertEqual(accepted, 1)
            self.assertEqual(rejected, [])
            line = (root / "out" / "pkgi_games.txt").read_text().strip()
            self.assertEqual(line.split(",")[1], "8")
            self.assertTrue(line.endswith("," + "A" * 64))


if __name__ == "__main__":
    unittest.main()
