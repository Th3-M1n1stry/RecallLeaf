import json
import unittest

from public_memory.importer import prepare_import


class ImportTest(unittest.TestCase):
    def test_explicit_text_never_interprets_markdown(self):
        markup = "# Sample\n<script>not executable</script>\n[example](https://example.invalid)"
        result = prepare_import("fictional.md", markup.encode(), "text")
        self.assertEqual(result[0]["body"], markup)
        self.assertEqual(result[0]["provenance"]["source_type"], "txt")
        self.assertEqual(result[0]["attachment"]["data"], markup.encode())
        self.assertEqual(prepare_import("sample.txt", b"plain", "text")[0]["title"], "sample")

    def test_arbitrary_original_no_detection_or_parsing(self):
        for name, original in [("sample.dat", b"\x00\x13\xff"), ("sample.dat", b"looks like text"), ("sample.json", b'{"data":[1,2]}'), ("sample.zip", b"PK\x03\x04virtual")]:
            item = prepare_import(name, original, "original")[0]
            self.assertEqual(item["attachment"]["data"], original)
            self.assertEqual(item["attachment"]["media_type"], "application/octet-stream")
            self.assertNotEqual(item["body"], original.decode("utf-8", "replace"))

    def test_structured_chat_with_source(self):
        record = {"title": "Example dialogue", "body": "A: hi\nB: hello", "provenance": {"source_name": "Fictional chat", "source_type": "chat", "external_id": "sample-1"}}
        produced = prepare_import("chat.json", json.dumps({"schema_version": 1, "records": [record]}).encode(), "records")
        self.assertEqual(produced, [record])
        no_source = prepare_import("sample.json", json.dumps({"schema_version": 1, "records": [{"title": "Sample", "body": "Text"}]}).encode(), "records")
        self.assertEqual(no_source[0]["provenance"]["source_name"], "sample.json")
        self.assertNotIn("attachment", no_source[0])

    def test_malformed_or_paths_rejected(self):
        for name, data, mode in [
            ("../../sample.md", b"x", "original"),
            ("C:\\sample.md", b"x", "original"),
            ("sample.exe", b"x", "guess"),
            ("sample.md", b"", "text"),
            ("sample.dat", b"\x00\xff", "text"),
            ("large.dat", b"x" * (8 * 1024 * 1024 + 1), "original"),
            ("sample.json", b"[]", "records"),
            ("sample.json", b'{"schema_version":2,"records":[{"title":"t","body":"b"}]}', "records"),
            ("sample.json", b'{"schema_version":1,"records":[{"title":"t","body":"b","path":"sample"}]}', "records"),
        ]:
            with self.subTest(name=name, mode=mode):
                with self.assertRaises(ValueError):
                    prepare_import(name, data, mode)


if __name__ == "__main__":
    unittest.main()
