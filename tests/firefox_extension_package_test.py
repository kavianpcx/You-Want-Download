"""Verify the Mozilla submission bundle without publishing or claiming signing."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class FirefoxExtensionPackageTest(unittest.TestCase):
    def test_exact_package_and_privileges(self):
        def package(destination):
            return Path(subprocess.check_output(
                [sys.executable, ROOT / "scripts/build-firefox-extension.py", "--output", destination],
                text=True).strip())

        with tempfile.TemporaryDirectory() as work:
            output = package(Path(work) / "first")
            rebuilt = package(Path(work) / "second")
            self.assertEqual(output.read_bytes(), rebuilt.read_bytes())
            self.assertTrue(output.name.endswith("-Firefox-UNSIGNED.zip"))
            original_root = ROOT / "browser-extension"
            chromium = json.loads((original_root / "manifest.json").read_bytes())
            with ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(set(archive.namelist()), {
                    "manifest.json", "appicon-128.png", "appicon-16.png", "appicon-32.png",
                    "appicon-48.png", "appicon.png", "links.js", "review.css", "review.html",
                    "review.js", "selection-button.js", "worker.js",
                })
                firefox = json.loads(archive.read("manifest.json"))
                self.assertNotIn("key", firefox)
                self.assertEqual(firefox["background"], {"scripts": ["worker.js"], "type": "module"})
                gecko = firefox["browser_specific_settings"]["gecko"]
                self.assertEqual(gecko["id"], "browser-extension@you-want-download.kavianpcx.github.io")
                self.assertEqual(gecko["data_collection_permissions"], {"required": ["websiteActivity"]})
                self.assertNotIn("update_url", gecko)
                for key in ("permissions", "content_scripts", "version", "icons", "action"):
                    self.assertEqual(firefox[key], chromium[key], key)
                for path in archive.namelist():
                    if path != "manifest.json":
                        self.assertEqual(archive.read(path), (original_root / path).read_bytes(), path)


    def test_self_hosted_update_url_requires_explicit_https(self):
        with tempfile.TemporaryDirectory() as work:
            args = [sys.executable, ROOT / "scripts/build-firefox-extension.py",
                    "--output", work, "--update-url"]
            trusted = "https://updates.example.org/ywd/firefox/updates.json"
            output = subprocess.check_output([*args, trusted], text=True).strip()
            with ZipFile(output) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest["browser_specific_settings"]["gecko"]["update_url"], trusted)
            for unsafe in ("http://updates.example.org/manifest.json", "https:///x",
                           "https://user@updates.example.org/file", "https://updates.example.org/x#fragment",
                           "https://updates.example.org/manifest.json\n", "https://updates.example.org\\file"):
                with self.subTest(unsafe=unsafe):
                    result = subprocess.run([*args, unsafe], capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("update feed must be a plain HTTPS URL", result.stderr)


if __name__ == "__main__":
    unittest.main()
