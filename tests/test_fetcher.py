import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd
from PySide6.QtCore import QDate
from sqlalchemy import create_engine

from modules.fetcher import Fetcher, NoMatchesError


class SQLiteFetcher(Fetcher):
    def __init__(self):
        self.engine = create_engine("sqlite://")
        self.has_gotten_key = False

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
