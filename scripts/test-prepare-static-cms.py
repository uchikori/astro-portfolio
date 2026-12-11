"""Integration tests with small synthetic site and CMS trees; no live site writes."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("prepare_static_cms", Path(__file__).with_name("prepare-static-cms.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PrepareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = (base / "dist").resolve()
        self.uploads = (base / "uploads").resolve()
        self.manifest = base / "manifest.json"
        self.root.mkdir()
        self.uploads.mkdir()
        (self.root / "web-tips/10").mkdir(parents=True)
        (self.root / "web-tips/10/index.html").write_text("article", encoding="utf-8")
        (self.uploads / "2026").mkdir()
        (self.uploads / "2026/画像.png").write_bytes(b"sample image")
        (self.uploads / "2026/private.png").write_bytes(b"not referenced")

    def test_rewrite_only_referenced_assets(self):
        old = "http://shin-pf.local/wp-content/uploads/2026/画像.png"
        source = (
            '<meta property="og:image" content="' + old + '">'
            '<script type="application/ld+json">' + json.dumps({"image": [old], "headline": "test"}, ensure_ascii=False) + "</script>"
            '<img alt="keep &amp; preserve" src="' + old + '" srcset="' + old + ' 1x, https://other.example/test.png 2x">'
            '<a href="http://shin-pf.local/web-tips/10?x=1&amp;y=2#abc">link</a>'
            '<a href="https://external.example/">external</a>'
        )
        page = self.root / "index.html"
        page.write_text(source, encoding="utf-8")
        module.prepare(self.root, self.uploads, self.manifest)
        result = page.read_text(encoding="utf-8")
        media = "/cms-media/2026/%E7%94%BB%E5%83%8F.png"
        self.assertIn('content="https://www.uchiwa-design.net' + media + '"', result)
        self.assertIn('"image":["https://www.uchiwa-design.net' + media + '"]', result)
        self.assertIn('src="' + media + '"', result)
        self.assertIn('srcset="' + media + ' 1x, https://other.example/test.png 2x"', result)
        self.assertIn('href="/web-tips/10/?x=1&amp;y=2#abc"', result)
        self.assertIn('alt="keep &amp; preserve"', result)
        self.assertIn('href="https://external.example/"', result)
        self.assertNotIn("shin-pf.local", result)
        self.assertEqual((self.root / "cms-media/2026/画像.png").read_bytes(), b"sample image")
        self.assertFalse((self.root / "cms-media/2026/private.png").exists())
        self.assertEqual((self.uploads / "2026/画像.png").read_bytes(), b"sample image")
        self.assertEqual(json.loads(self.manifest.read_text(encoding="utf-8")), {})

    def test_missing_media_aborts_before_mutation(self):
        page = self.root / "index.html"
        source = '<img src="http://shin-pf.local/wp-content/uploads/2026/missing.png">'
        page.write_text(source, encoding="utf-8")
        with self.assertRaises(ValueError):
            module.prepare(self.root, self.uploads, self.manifest)
        self.assertEqual(page.read_text(encoding="utf-8"), source)
        self.assertFalse(self.manifest.exists())

    def test_reject_path_escape(self):
        mapper = module.Mapper(self.root, self.uploads)
        with self.assertRaises(ValueError):
            mapper.url("http://shin-pf.local/wp-content/uploads/%2e%2e/secret.png")

    def test_old_video_reference_blocks_removal(self):
        page = self.root / "index.html"
        page.write_text('<img src="http://shin-pf.local/wp-content/uploads/2026/画像.png"><video src="/movie/kv.mp4"></video>', encoding="utf-8")
        (self.root / "movie").mkdir()
        (self.root / "movie/kv.mp4").write_bytes(b"original")
        (self.root / "movie/kv_converted.mp4").write_bytes(b"converted")
        with self.assertRaises(ValueError):
            module.prepare(self.root, self.uploads, self.manifest)
        self.assertEqual((self.root / "movie/kv.mp4").read_bytes(), b"original")
        self.assertFalse((self.root / "cms-media").exists())


if __name__ == "__main__":
    unittest.main()
