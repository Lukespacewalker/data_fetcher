import json
import unittest
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from PySide6.QtCore import QDate
from sqlalchemy import create_engine

from modules.fetcher import Fetcher, NoMatchesError, lab_dict
from modules.lab_mapping import LabMappingError, read_lab_mapping


def excel_number_xml(path, address):
    with ZipFile(path) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    cell = sheet.find(f".//{{*}}c[@r='{address}']")
    return cell.findtext("{*}v") if cell is not None and cell.get("t") == "n" else None


class SQLiteFetcher(Fetcher):
    def __init__(self):
        self.engine = create_engine("sqlite://")
        self.has_gotten_key = False
        self.lab_mapping = {}

    def call_database(self, sql, params=None, *, expanding=None):
        # SQLite uses a different separator syntax for the same aggregate.
        sql = sql.replace('group_concat(agent SEPARATOR "; ")', "group_concat(agent, '; ')")
        return super().call_database(sql, params, expanding=expanding)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.fetcher = SQLiteFetcher()
        self.addCleanup(self.fetcher.close)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output_dir = Path(temp.name) / "outputs"
        template = Path(temp.name) / "template.xlsx"
        pd.DataFrame({"Title": [""], "Template-only": ["keep this"]}).to_excel(template, index=False)
        self.fetcher.change_template(template)
        self.start = QDate(2026, 11, 19)
        self.end = QDate(2026, 11, 20)

        with self.fetcher.engine.begin() as conn:
            conn.connection.driver_connection.executescript("""
                CREATE TABLE patient (hn, pname, fname, lname, sex, cid, birthday);
                CREATE TABLE opdscreen (
                    hn, vn, vstdate, smoking_type_id, drinking_type_id,
                    bw, height, waist, bps, bpd, pulse, rr, cc
                );
                CREATE TABLE xray_report (vn, report_text);
                CREATE TABLE opd_ill_history (hn, cc_persist_disease);
                CREATE TABLE smoking_type (smoking_type_name, smoking_type_id);
                CREATE TABLE drinking_type (drinking_type_name, drinking_type_id);
                CREATE TABLE lab_head (vn, lab_order_number);
                CREATE TABLE lab_order (lab_order_number, lab_items_code, lab_items_name_ref, lab_order_result);
                CREATE TABLE opd_allergy (hn, agent);
                INSERT INTO patient VALUES
                    ('00A1', 'Mr.', 'Sample', 'One', '1', '001', '1990-01-01'),
                    ('00A2', 'Ms.', 'Sample', 'Two', '2', '002', '1991-01-01');
                INSERT INTO opdscreen (hn, vn, vstdate, bw, cc) VALUES
                    ('00A1', 'V-000', '2026-11-16', 50, 'sample''s visit'),
                    ('00A1', 'V-002', '2026-11-19', 0, 'sample''s visit'),
                    ('00A2', 'V-001', '2026-11-20', 60, 'sample''s visit'),
                    ('00A2', 'V-003', '2026-11-21', 70, 'sample''s visit');
                INSERT INTO xray_report VALUES ('V-000', ' CXR �clear '), ('V-003', 'CXR future');
                INSERT INTO opd_ill_history VALUES ('00A1', ' A,B/C ');
                INSERT INTO lab_head VALUES ('V-002', 1);
                INSERT INTO lab_order VALUES
                    (1, 879, 'LDL computed', '90'),
                    (1, 1135, 'LDL direct', '95'),
                    (1, 1198, 'Urine epithelia', '1-2');
                INSERT INTO opd_allergy VALUES ('00A1', 'Example A'), ('00A1', 'Example B');
            """)

    def test_excel_respects_visit_dates_and_preserves_report_fields(self):
        filename = self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
        self.assertEqual(filename, "output_sample's2026-11-192026-11-20.xlsx")
        result = pd.read_excel(self.output_dir / filename, index_col=0, dtype=str, keep_default_na=False)
        self.assertEqual(result.columns[0], "cc")
        self.assertEqual(result["VisitNumber"].tolist(), ["V-001", "V-002"])
        self.assertEqual(result["VisitDate"].tolist(), ["2026-11-20", "2026-11-19"])
        self.assertEqual(result["HospitalNumber"].tolist(), ["00A2", "00A1"])
        self.assertEqual(result["Image-ChestXray"].tolist(), ["", "CXR clear"])
        self.assertEqual(result["HX-UnderlyingDisease"].tolist(), ["-", "A;B;C"])
        self.assertEqual(result["HX-Allergy"].tolist(), ["-", "Example A; Example B"])
        self.assertEqual(result["PE-Weight"].tolist(), ["60", ""])
        self.assertEqual(result["Lipid-LDL"].tolist(), ["", "95"])
        self.assertEqual(result["UA-Sq.Epi"].tolist(), ["", "1-2"])
        self.assertEqual(result["Template-only"].tolist(), ["", "keep this"])

    def test_legacy_export_normalizes_numeric_specific_gravity_and_retains_unparsed_values(self):
        with self.fetcher.engine.begin() as conn:
            conn.exec_driver_sql("INSERT INTO lab_order VALUES (1, 1145, 'Specific gravity', 1.015)")

        for result, expected, cell_type in (
            ("1.015", 1.015, "n"),
            (1.015, 1.015, "n"),
            ("1.0149999999999999", 1.015, "n"),
            ("1.010", 1.01, "n"),
            ("1.0151", 1.0151, "n"),
            ("<1.0149999999999999", "<1.0149999999999999", "s"),
            ("N/A", "N/A", "s"),
        ):
            with self.subTest(result=result):
                with self.fetcher.engine.begin() as conn:
                    conn.exec_driver_sql(
                        "UPDATE lab_order SET lab_order_result = ? WHERE lab_items_code = 1145", (result,)
                    )
                name = self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
                path = self.output_dir / name
                workbook = load_workbook(path)
                try:
                    data = workbook.active
                    columns = {cell.value: cell.column for cell in data[1]}
                    gravity = data.cell(3, columns["UA-Sp.gr"])
                    ldl = data.cell(3, columns["Lipid-LDL"])
                    self.assertEqual((gravity.value, gravity.data_type), (expected, cell_type))
                    if expected == 1.015:
                        self.assertEqual(excel_number_xml(path, gravity.coordinate), "1.015")
                    self.assertIsNone(data.cell(2, columns["UA-Sp.gr"]).value)
                    self.assertEqual((ldl.value, ldl.data_type), (95, "n"))
                finally:
                    workbook.close()

    def test_omitting_end_date_preserves_open_ended_search(self):
        filename = self.fetcher.get_data("sample's", QDate(2026, 11, 21), output_dir=self.output_dir)
        result = pd.read_excel(self.output_dir / filename)
        self.assertEqual(result["VisitNumber"].tolist(), ["V-003"])

    def test_xray_fallback_preserves_labs_from_alternate_matching_visit(self):
        with self.fetcher.engine.begin() as conn:
            conn.connection.driver_connection.executescript("""
                UPDATE opdscreen SET cc = 'different reason' WHERE vn = 'V-000';
                INSERT INTO opdscreen (hn, vn, vstdate, bw, cc)
                    VALUES ('00A2', 'V-004', '2026-11-20', 60, 'sample''s visit');
                INSERT INTO lab_head VALUES ('V-004', 2);
                INSERT INTO lab_order VALUES (2, 981, 'Hemoglobin', '12.5');
                INSERT INTO xray_report VALUES ('V-004', 'Current report');
            """)

        filename = self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
        result = pd.read_excel(self.output_dir / filename, dtype=str).set_index("HospitalNumber")
        self.assertEqual(result.loc["00A1", "Image-ChestXray"], "CXR clear")
        self.assertEqual(result.loc["00A2", "VisitNumber"], "V-001")
        self.assertEqual(result.loc["00A2", "CBC-Hb"], "12.5")
        self.assertEqual(result.loc["00A2", "Image-ChestXray"], "Current report")

    def test_no_results_does_not_create_output(self):
        with self.assertRaises(NoMatchesError):
            self.fetcher.get_data("absent", self.start, self.end, output_dir=self.output_dir)
        self.assertFalse(self.output_dir.exists())

    def test_local_mapping_uses_reported_text_from_the_selected_visit(self):
        mapping_file = self.output_dir.parent / "lab-mapping.json"
        mapping_file.write_text(json.dumps({
            "Stool-OccultBlood": {"code": "7020", "name": "Stool test"},
            "Sero-AntiHBs": {"code": "0073", "name": "Antibody test"},
        }), encoding="utf-8")
        with self.fetcher.engine.begin() as conn:
            conn.connection.driver_connection.executescript("""
                INSERT INTO opdscreen (hn, vn, vstdate, bw, cc)
                    VALUES ('00A2', 'V-004', '2026-11-20', 60, 'sample''s visit');
                INSERT INTO lab_head VALUES ('V-004', 2);
                INSERT INTO lab_order VALUES
                    (1, 7020, 'Stool test', 'Qualitative sample'),
                    (1, '7020', 'STOOL-TEST', 'Qualitative sample'),
                    (1, '0073', 'Antibody test', '< 5.0 mIU/mL'),
                    (1, 73, 'Antibody test', 'Other code'),
                    (1, 7020, 'Stool test', '  '),
                    (1, 7020, 'Stool test', NULL),
                    (2, 7020, 'Stool test', 'Other visit'),
                    (2, 7020, 'Other name', 'Other result');
            """)
        template = Path(__file__).resolve().parents[1] / "templates" / "HealthInsight.xlsx"
        self.fetcher.change_template(template)
        name = self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
        path = self.output_dir / name
        unmapped = pd.read_excel(path, dtype=str).set_index("VisitNumber")
        self.assertTrue(unmapped["Stool-OccultBlood"].isna().all())

        self.fetcher.lab_mapping = read_lab_mapping(mapping_file, lab_dict.keys())
        self.fetcher.change_template(template)
        self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
        workbook = load_workbook(path)
        try:
            data = workbook["Data"]
            columns = {cell.value: cell.column for cell in data[1]}
            visits = {data.cell(row, columns["VisitNumber"]).value: row for row in (2, 3)}
            self.assertEqual(set(visits), {"V-001", "V-002"})
            selected = visits["V-002"]
            for field, expected in (("Stool-OccultBlood", "Qualitative sample"), ("Sero-AntiHBs", "< 5.0 mIU/mL")):
                cell = data.cell(selected, columns[field])
                self.assertEqual((cell.value, cell.data_type), (expected, "s"))
                self.assertIsNone(data.cell(visits["V-001"], columns[field]).value)
            self.assertIsNone(data.cell(selected, columns["Sero-AntiHAVIgG"]).value)
            self.assertEqual(data.cell(selected, columns["Lipid-LDL"]).value, 95)
        finally:
            workbook.close()

        previous = path.read_bytes()
        for name, message in (("Other test", "ชื่อรายการตรวจ"), (None, "ชื่อรายการตรวจ"),
                              ("Stool test", "มากกว่าหนึ่งค่า")):
            with self.subTest(name=name):
                with self.fetcher.engine.begin() as conn:
                    conn.exec_driver_sql("INSERT INTO lab_order VALUES (1, 7020, ?, 'Distinct sample')", (name,))
                with self.assertRaisesRegex(LabMappingError, message):
                    self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
                self.assertEqual(path.read_bytes(), previous)
                with self.fetcher.engine.begin() as conn:
                    conn.exec_driver_sql("DELETE FROM lab_order WHERE lab_order_result = 'Distinct sample'")

    def test_local_mapping_rejects_unknown_fields_and_duplicate_codes(self):
        path = self.output_dir.parent / "lab-mapping.json"
        self.assertEqual(read_lab_mapping(path, lab_dict.keys()), {})
        for payload in (
            '{"Unknown": {"code": "7020", "name": "Other"}}',
            '{"Stool-OccultBlood": {"code": "981", "name": "Already assigned"}}',
            '{"Stool-OccultBlood": {"code": "7020", "name": " - "}}',
            '{"Stool-OccultBlood": {"code": "7020", "code": "7021", "name": "Repeated key"}}',
            '{"Stool-OccultBlood": {"code": "7020", "name": "First"}, "Sero-AntiHBs": {"code": "7020", "name": "Second"}}',
        ):
            with self.subTest(payload=payload):
                path.write_text(payload, encoding="utf-8")
                with self.assertRaises(LabMappingError):
                    read_lab_mapping(path, lab_dict.keys())

    def test_healthinsight_preserves_uncalculated_ldl_as_a_note(self):
        note = "ไม่คำนวณค่า TG มากกว่า 400"
        with self.fetcher.engine.begin() as conn:
            conn.exec_driver_sql("INSERT INTO lab_head VALUES ('V-001', 3)")
            conn.exec_driver_sql("UPDATE lab_order SET lab_order_result = ? WHERE lab_items_code = 879", (note,))
            conn.exec_driver_sql("INSERT INTO lab_order VALUES (3, 879, 'LDL computed', ?)", (note,))
            conn.exec_driver_sql("INSERT INTO lab_order VALUES (3, 567, 'Triglycerides', '450')")

        template = Path(__file__).resolve().parents[1] / "templates" / "HealthInsight.xlsx"
        self.fetcher.change_template(template)
        result = self.fetcher.export_data("sample's", self.start, self.end, output_dir=self.output_dir)
        self.assertEqual(result.issue_count, 1)
        workbook = load_workbook(self.output_dir / result.filename)
        try:
            data = workbook["Data"]
            columns = {cell.value: cell.column for cell in data[1]}
            self.assertEqual(data.cell(2, columns["VisitNumber"]).value, "V-001")
            self.assertEqual(data.cell(2, columns["Lipid-TG"]).value, 450)
            calculated = data.cell(2, columns["Lipid-LDL"])
            self.assertIsNone(calculated.value)
            self.assertEqual(calculated.comment.text, note)
            self.assertEqual(
                list(workbook["Import Issues"].values)[1],
                (2, calculated.coordinate, "Lipid-LDL", note, "HOSxP แจ้งว่าคำนวณ LDL ไม่ได้"),
            )
            self.assertEqual(data.cell(3, columns["VisitNumber"]).value, "V-002")
            direct = data.cell(3, columns["Lipid-LDL"])
            self.assertEqual((direct.value, direct.data_type), (95, "n"))
            self.assertIsNone(direct.comment)
        finally:
            workbook.close()

    def test_failed_export_leaves_the_previous_workbook_intact(self):
        filename = self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
        workbook = self.output_dir / filename
        original = workbook.read_bytes()

        def fail_after_writing(_frame, path, **_kwargs):
            path.write_bytes(b"partial workbook")
            raise OSError("Write failed")

        with patch.object(pd.DataFrame, "to_excel", fail_after_writing):
            with self.assertRaisesRegex(OSError, "Write failed"):
                self.fetcher.get_data("sample's", self.start, self.end, output_dir=self.output_dir)
        self.assertEqual(workbook.read_bytes(), original)
        self.assertEqual(list(self.output_dir.iterdir()), [workbook])

    def test_mysql_url_preserves_credentials_without_opening_a_connection(self):
        fetcher = Fetcher("sample@example", "A@b:/#", "127.0.0.1", "3306", "example")
        self.addCleanup(fetcher.close)
        self.assertEqual(fetcher.engine.url.username, "sample@example")
        self.assertEqual(fetcher.engine.url.password, "A@b:/#")
        self.assertEqual(fetcher.engine.url.port, 3306)


class HealthInsightExportTests(unittest.TestCase):
    headers = {
        "Index": "Number",
        "Name": "Text",
        "BirthDate": "Date (YYYY-MM-DD)",
        "Gender": "Number",
        "HospitalNumber": "Text",
        "CitizenId": "Text",
        "VisitNumber": "Text",
        "VisitDate": "Date/Time",
        "PE-Weight": "Number",
        "Lipid-LDL": "Number",
        "HX-Allergy": "Text",
        "Image-ChestXray": "Text",
        "Department": "Text",
        "CBC-WBCCount": "Number",
        "UA-Sp.gr": "Number",
    }

    def setUp(self):
        self.fetcher = SQLiteFetcher()
        self.addCleanup(self.fetcher.close)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output_dir = Path(temp.name) / "outputs"
        self.start = QDate(2026, 11, 19)
        self.source = pd.DataFrame([
            {"Name": "=1+1", "BirthDate": date(2000, 1, 2), "Gender": 1.0, "HospitalNumber": "0001",
             "CitizenId": "0000000000001", "VisitNumber": "0002", "VisitDate": datetime(2026, 11, 19, 8, 15),
             "PE-Weight": 64.25, "Lipid-LDL": "95.5", "HX-Allergy": "#N/A", "cc": "Example"},
            {"Name": "ผู้ทดสอบ", "BirthDate": date(2001, 3, 4), "Gender": "2", "HospitalNumber": "0002",
             "CitizenId": "0000000000002", "VisitNumber": "0001", "VisitDate": date(2026, 11, 19),
             "PE-Weight": None, "Lipid-LDL": "", "Image-ChestXray": "+ synthetic finding", "cc": "Example"},
        ])

    def template(self, *, data_row=None):
        book = Workbook()
        book.active.title = "Data"
        book.active.append(list(self.headers))
        if data_row is not None:
            book.active.append(data_row)
        book.active["A1"].font = Font(bold=True)
        dictionary = book.create_sheet("Data Dictionary")
        dictionary.append(["Column Name", "Description", "Unit", "Data Type", "Example"])
        for name, data_type in self.headers.items():
            dictionary.append([name, f"Definition of {name}", None, data_type, "Example"])
        dictionary["B2"].font = Font(italic=True)
        stream = BytesIO()
        book.save(stream)
        book.close()
        return stream.getvalue()

    def export(self):
        return self.output_dir / self.export_result().filename

    def export_result(self):
        with patch.object(self.fetcher, "main", return_value=self.source):
            return self.fetcher.export_data("Example", self.start, output_dir=self.output_dir)

    def test_writes_only_declared_fields_using_excel_types_and_preserves_dictionary(self):
        template = self.template()
        self.fetcher.change_template(template)
        with BytesIO(template) as stream:
            original = load_workbook(stream)
        self.addCleanup(original.close)
        exported = load_workbook(self.export())
        self.addCleanup(exported.close)
        data = exported["Data"]
        self.assertEqual(exported.sheetnames, ["Data", "Data Dictionary"])
        self.assertEqual([cell.value for cell in data[1]], list(self.headers))
        self.assertEqual(data.max_row, 3)
        self.assertEqual([cell.value for cell in data["A"][1:]], [1, 2])
        self.assertEqual([cell.value for cell in data["D"][1:]], [1, 0])
        self.assertEqual([cell.value for cell in data["G"][1:]], ["0001", "0002"])
        self.assertEqual(data["E3"].value, "0001")
        self.assertEqual(data["F3"].value, "0000000000001")
        self.assertEqual(data["B3"].value, "=1+1")
        self.assertEqual(data["K3"].value, "#N/A")
        self.assertEqual(data["L2"].value, "+ synthetic finding")
        self.assertTrue(all(data[cell].data_type == "s" for cell in ("B3", "E3", "F3", "G3", "K3", "L2")))
        self.assertEqual(data["C3"].value, datetime(2000, 1, 2))
        self.assertEqual(data["H2"].value, datetime(2026, 11, 19))
        self.assertEqual(data["H3"].value, datetime(2026, 11, 19, 8, 15))
        self.assertTrue(data["C3"].is_date and data["H2"].is_date and data["H3"].is_date)
        self.assertEqual(data["I3"].value, 64.25)
        self.assertEqual(data["J3"].value, 95.5)
        self.assertTrue(all(data[cell].data_type == "n" for cell in ("A2", "D2", "I3", "J3")))
        self.assertIsNone(data["I2"].value)
        self.assertIsNone(data["M2"].value)
        self.assertTrue(data["A1"].font.bold)
        self.assertEqual(list(exported["Data Dictionary"].values), list(original["Data Dictionary"].values))
        self.assertTrue(exported["Data Dictionary"]["B2"].font.italic)

    def test_reports_invalid_cells_without_dropping_other_values(self):
        self.fetcher.change_template(self.template())
        for field, invalid in (
            ("Gender", "9"), ("Gender", ">1"), ("Lipid-LDL", "<=95"), ("Lipid-LDL", "≥95"),
            ("Lipid-LDL", "<95 mg/dL"), ("Lipid-LDL", ">1e-29"),
            ("Lipid-LDL", ">79228162514264337593543950336"), ("Lipid-LDL", ">0.12345678901234567890123456789"),
            ("Lipid-LDL", "Direct LDL 137 mg/dL; calculated LDL not calculated because TG > 400 mg/dL"),
            ("Lipid-LDL", "=1+1"), ("Lipid-LDL", "#N/A"),
        ):
            invalid_source = self.source.copy()
            invalid_source.at[0, field] = invalid
            with self.subTest(field=field, invalid=invalid), patch.object(self, "source", invalid_source):
                result = self.export_result()
                self.assertEqual(result.issue_count, 1)
                path = self.output_dir / result.filename
                workbook = load_workbook(path)
                try:
                    self.assertEqual(workbook.sheetnames, ["Data", "Data Dictionary", "Import Issues"])
                    address = "D3" if field == "Gender" else "J3"
                    self.assertIsNone(workbook["Data"][address].value)
                    self.assertIsNone(workbook["Data"][address].comment)
                    self.assertEqual(workbook["Data"]["G3"].value, "0002")
                    self.assertEqual(workbook["Data"]["I3"].value, 64.25)
                    issue_sheet = workbook["Import Issues"]
                    self.assertEqual(list(issue_sheet.values)[1][:4], (3, address, field, invalid))
                    self.assertEqual(issue_sheet["D2"].data_type, "s")
                    self.assertIn("Number", issue_sheet["E2"].value)
                finally:
                    workbook.close()
                self.assertEqual(list(self.output_dir.iterdir()), [path])

    def test_reports_multiple_issues_including_invalid_excel_characters(self):
        self.fetcher.change_template(self.template())
        self.source.loc[0, "Name"] = "ชื่อ\u0001ตัวอย่าง"
        self.source["CBC-WBCCount"] = ["6,85.25", "12.5"]
        result = self.export_result()
        workbook = load_workbook(self.output_dir / result.filename)
        try:
            self.assertEqual(result.issue_count, 2)
            data = workbook["Data"]
            self.assertEqual(data["N2"].value, 12.5)
            self.assertIsNone(data["B3"].value)
            self.assertIsNone(data["N3"].value)
            self.assertEqual(data["J3"].value, 95.5)
            self.assertEqual([row[:4] for row in list(workbook["Import Issues"].values)[1:]], [
                (3, "B3", "Name", "ชื่อ\\u0001ตัวอย่าง"),
                (3, "N3", "CBC-WBCCount", "6,85.25"),
            ])
        finally:
            workbook.close()

        self.source.loc[0, "Name"] = "ชื่อ ตัวอย่าง"
        self.source.loc[0, "CBC-WBCCount"] = "6850.25"
        clean = self.export_result()
        self.assertEqual(clean.issue_count, 0)
        workbook = load_workbook(self.output_dir / clean.filename)
        try:
            self.assertEqual(workbook.sheetnames, ["Data", "Data Dictionary"])
        finally:
            workbook.close()

    def test_writes_grouped_and_decimal_lab_results_as_excel_numbers(self):
        self.fetcher.change_template(self.template())
        self.source["CBC-WBCCount"] = ["6,850.25", "12.5"]
        self.source.loc[1, "Lipid-LDL"] = "1,234"
        workbook = load_workbook(self.export())
        try:
            data = workbook["Data"]
            cells = [(data["N2"], 12.5), (data["N3"], 6850.25), (data["J2"], 1234)]
            for cell, expected in cells:
                self.assertEqual((cell.value, cell.data_type), (expected, "n"))
        finally:
            workbook.close()

        for malformed in ("68,50", "6,85.25", "6.850,25", "0,123", "1,000e-500", "1e-29", "1,000e26"):
            with self.subTest(malformed=malformed):
                self.source.loc[0, "CBC-WBCCount"] = malformed
                result = self.export_result()
                self.assertEqual(result.issue_count, 1)
                workbook = load_workbook(self.output_dir / result.filename)
                try:
                    self.assertIsNone(workbook["Data"]["N3"].value)
                    self.assertEqual(workbook["Import Issues"]["D2"].value, malformed)
                finally:
                    workbook.close()

    def test_specific_gravity_preserves_numeric_cells_and_exact_comparison_bounds(self):
        self.fetcher.change_template(self.template())
        cases = [
            ("1.015", 1.015, "n"),
            (1.015, 1.015, "n"),
            (Decimal("1.015"), 1.015, "n"),
            ("1.0149999999999999", 1.015, "n"),
            ("1.010", 1.01, "n"),
            ("1.0151", 1.0151, "n"),
            ("<1.0149999999999999", "<1.0149999999999999", "s"),
            ("1.234e-28", 1.234e-28, "n"),
            (None, None, "n"),
        ]
        self.source = pd.DataFrame({
            "VisitNumber": [f"{index:04d}" for index in range(len(cases))],
            "UA-Sp.gr": [result for result, _, _ in cases],
            "Lipid-LDL": ["95.5"] * len(cases),
        })
        path = self.export()
        workbook = load_workbook(path)
        try:
            data = workbook["Data"]
            columns = {cell.value: cell.column for cell in data[1]}
            for row, (_, expected, cell_type) in enumerate(cases, start=2):
                with self.subTest(row=row):
                    gravity = data.cell(row, columns["UA-Sp.gr"])
                    self.assertEqual((gravity.value, gravity.data_type), (expected, cell_type))
                    if expected == 1.015:
                        self.assertEqual(excel_number_xml(path, gravity.coordinate), "1.015")
            other = data.cell(2, columns["Lipid-LDL"])
            self.assertEqual((other.value, other.data_type), (95.5, "n"))
        finally:
            workbook.close()

    def test_writes_strict_lab_comparisons_as_explicit_excel_text(self):
        self.fetcher.change_template(self.template())
        self.source["CBC-WBCCount"] = ["> 6,850.25", "< .5"]
        self.source.loc[0, "Lipid-LDL"] = "<9.5e1"
        workbook = load_workbook(self.export())
        try:
            data = workbook["Data"]
            for address, expected in (("N2", "<0.5"), ("N3", ">6850.25"), ("J3", "<95")):
                self.assertEqual((data[address].value, data[address].data_type), (expected, "s"))
        finally:
            workbook.close()

    def test_template_must_be_blank_below_its_headers(self):
        with self.assertRaisesRegex(ValueError, "must be blank"):
            self.fetcher.change_template(self.template(data_row=[1, "Previous row"]))

    def test_reports_missing_required_values_but_keeps_other_values(self):
        self.fetcher.change_template(self.template())
        self.source.at[0, "Name"] = "-"
        self.source.at[0, "HospitalNumber"] = None
        result = self.export_result()
        self.assertEqual(result.issue_count, 2)
        workbook = load_workbook(self.output_dir / result.filename)
        try:
            self.assertEqual([row[:4] for row in list(workbook["Import Issues"].values)[1:]], [
                (3, "B3", "Name", "-"), (3, "E3", "HospitalNumber", None),
            ])
            self.assertEqual(workbook["Data"]["J3"].value, 95.5)
        finally:
            workbook.close()

    def test_rejects_unknown_type_in_the_template_before_exporting(self):
        bad_headers = {**self.headers, "CBC-WBCCount": "Unsupported metadata type"}
        with patch.object(self, "headers", bad_headers):
            with self.assertRaisesRegex(ValueError, "unsupported type"):
                self.fetcher.change_template(self.template())
        self.assertFalse(self.output_dir.exists())
