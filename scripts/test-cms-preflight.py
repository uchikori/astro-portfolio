"""Offline regression tests for the pre-build public CMS guard."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("release", Path(__file__).with_name("check-candidate-release.py"))
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def response(field, ids, next_page=False, cursor=None, status=200):
    result = Mock(status_code=status)
    result.json.return_value = {"data": {field: {"nodes": [{"databaseId": i} for i in ids], "pageInfo": {"hasNextPage": next_page, "endCursor": cursor}}}}
    return result


class CmsPreflightTests(unittest.TestCase):
    def query(self, *responses):
        with patch.object(release.requests, "Session") as session:
            session.return_value.post.side_effect = responses
            return release.public_ids()

    def test_offline(self):
        with self.assertRaisesRegex(RuntimeError, "Start the site in Local"):
            self.query(release.requests.exceptions.ConnectionError())

    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError, "Start the site in Local"):
            self.query(release.requests.exceptions.Timeout())

    def test_complete_collections(self):
        self.assertEqual(self.query(response("allWebTips", [1], True, "next"), response("allWebTips", [2]), response("posts", [3])), {"web-tips": {1, 2}, "works": {3}})

    def test_empty_collection(self):
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.query(response("allWebTips", []))

    def test_invalid_response(self):
        item = response("allWebTips", [1])
        item.json.return_value["data"]["allWebTips"]["pageInfo"] = {}
        with self.assertRaisesRegex(RuntimeError, "Invalid CMS response"):
            self.query(item)

    def test_invalid_http_status(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 302"):
            self.query(response("allWebTips", [1], status=302))

    def test_repeated_cursor(self):
        with self.assertRaisesRegex(RuntimeError, "pagination"):
            self.query(response("allWebTips", [1], True, "next"), response("allWebTips", [2], True, "next"))

    def test_duplicate_id(self):
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            self.query(response("allWebTips", [1, 1]))


if __name__ == "__main__":
    unittest.main()
