import unittest
from datetime import datetime
from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from openpyxl import Workbook
from openpyxl.styles import Font

from modules.healthinsight_template import (
    TEMPLATE_URL,
    TemplateError,
    download_template,
    install_template,
    read_template,
)


DICTIONARY = (
    ("HospitalNumber", "Hospital number", None, "Text", "00007"),
    ("BirthDate", "Date of birth", None, "Date (YYYY-MM-DD)", datetime(1990, 1, 15)),
)


def make_template(definitions=DICTIONARY, *, styled=False, populated=False, reversed_dictionary=False):
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    data.append([row[0] for row in definitions])
    if populated:
        data["B12"] = "synthetic"
    dictionary = workbook.create_sheet("Data Dictionary")
    dictionary.append(("Column Name", "Description", "Unit", "Data Type", "Example"))
    for row in reversed(definitions) if reversed_dictionary else definitions:
        dictionary.append(row)
    if styled:
        workbook.properties.title = "Different document title"
        data["A1"].font = Font(bold=True)
        data["E5"].font = Font(italic=True)
    output = BytesIO()
    try:
        workbook.save(output)
        return output.getvalue()
    finally:
        workbook.close()


class TemplateValidationTests(unittest.TestCase):
    def test_compare_schema_ignores_document_metadata_and_style(self):
        original = make_template()
        styled = make_template(styled=True)
        self.assertNotEqual(original, styled)
        schema = read_template(original)
        self.assertEqual(schema, read_template(styled))
        self.assertEqual(schema.headers, ("HospitalNumber", "BirthDate"))
        self.assertEqual(schema.dictionary, DICTIONARY)

    def test_compare_dictionary_content_and_column_order(self):
        original = read_template(make_template())
        changed_unit = tuple(
            ("HospitalNumber", "Hospital number", "Test unit", "Text", "00007")
            if row[0] == "HospitalNumber"
            else row
            for row in DICTIONARY
        )
        self.assertNotEqual(original, read_template(make_template(changed_unit)))
        self.assertNotEqual(original, read_template(make_template(tuple(reversed(DICTIONARY)))))

    def test_bad_legacy_corrupt_duplicate_dictionary_and_populated_files(self):
        legacy = Workbook()
        legacy.active.title = "Template"
        legacy.active.append(["HospitalNumber"])
        legacy_file = BytesIO()
        legacy.save(legacy_file)
        legacy.close()
        for bad in (
            legacy_file.getvalue(),
            b"not an Excel file",
            make_template((DICTIONARY[0], DICTIONARY[0])),
            make_template(reversed_dictionary=True),
            make_template(populated=True),
        ):
            with self.subTest(kind=bad[:4], size=len(bad)):
                with self.assertRaises(TemplateError):
                    read_template(bad)

    def test_install_validates_before_replacing_and_cleans_up_on_failed_replace(self):
        original = make_template()
        updated = make_template(styled=True)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "templates" / "HealthInsight.xlsx"
            install_template(path, original)
            with self.assertRaises(TemplateError):
                install_template(path, b"bad workbook")
            with patch.object(Path, "replace", side_effect=PermissionError("in use")):
                with self.assertRaises(PermissionError):
                    install_template(path, updated)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])
            install_template(path, updated)
            self.assertEqual(path.read_bytes(), updated)
            self.assertEqual(read_template(path), read_template(updated))


class Response(BytesIO):
    def __init__(self, content, *, content_type="application/octet-stream", url=TEMPLATE_URL, status=200):
        super().__init__(content)
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.url = url
        self.status = status

    def geturl(self):
        return self.url


class TemplateDownloadTests(unittest.TestCase):
    def test_download_uses_anonymous_get_and_validates_payload(self):
        workbook = make_template()
        with patch("modules.healthinsight_template.build_opener") as build_opener:
            build_opener.return_value.open.return_value = Response(workbook)
            content, schema = download_template()
        args, kwargs = build_opener.return_value.open.call_args
        request = args[0]
        self.assertEqual(request.full_url, TEMPLATE_URL)
        self.assertEqual(request.get_method(), "GET")
        self.assertIsNone(request.data)
        self.assertFalse(request.has_header("Authorization"))
        self.assertTrue(request.get_header("User-agent").startswith("Data-Fetcher/"))
        self.assertGreater(kwargs["timeout"], 0)
        self.assertEqual(content, workbook)
        self.assertEqual(schema, read_template(workbook))

    def test_rejects_other_routes_html_and_oversized_downloads(self):
        for response, error in (
            (Response(b"", url="https://checkup.doctortons.com/other"), OSError),
            (Response(b"", status=404), OSError),
            (Response(b"<html>error</html>", content_type="text/html"), TemplateError),
            (Response(b"x" * 257), TemplateError),
        ):
            with self.subTest(url=response.url, status=response.status, length=len(response.getbuffer())):
                with patch("modules.healthinsight_template.build_opener") as build_opener:
                    build_opener.return_value.open.return_value = response
                    with patch("modules.healthinsight_template.MAX_TEMPLATE_BYTES", 256):
                        with self.assertRaises(error):
                            download_template()
