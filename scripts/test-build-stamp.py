"""Offline tests for public build identity and actual image counters."""
from pathlib import Path
import tempfile
import unittest
from build_stamp import stamp, read, meta_bytes, validate
from release_progress import image_count


class StampTests(unittest.TestCase):
    def test_unique_identity_and_every_page(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ids = []
            for name in ("a", "b"):
                output = root / name
                output.mkdir()
                for file in ("index.html", "404.html"):
                    (output / file).write_bytes(b"<html><head></head><body>same</body></html>")
                info = stamp(output)
                self.assertEqual(read(output), info)
                for page in output.glob("*.html"):
                    self.assertIn(meta_bytes(info), page.read_bytes())
                ids.append(info["build_id"])
                with self.assertRaisesRegex(RuntimeError, "Fresh"):
                    stamp(output)
            self.assertNotEqual(*ids)

    def test_invalid_info(self):
        with self.assertRaises(ValueError):
            validate({"build_id": "invalid", "built_at": "bad"})

    def test_actual_counter(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "build.log"
            path.write_bytes(b"Unrelated (99/100)\n/_astro/test.webp (1/9002)\n/_astro/next.webp (421/9002)\n")
            self.assertEqual(image_count(path), (421, 9002))
            path.write_bytes(b"Unrelated (99/100)")
            self.assertIsNone(image_count(path))


if __name__ == "__main__":
    unittest.main()
