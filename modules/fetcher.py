import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError
from PySide6.QtCore import QDate
from sqlalchemy import URL, bindparam, create_engine, text

from modules.lab_mapping import LabItem, LabMappingError, lab_item_name_key


_GROUPED_NUMBER = re.compile(r"[+-]?[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_NUMBER_LITERAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_MAX_HEALTHINSIGHT_DECIMAL = Decimal("79228162514264337593543950335")
_SPECIFIC_GRAVITY = "UA-Sp.gr"
_LDL = "Lipid-LDL"
_TG_ABOVE_LIMIT = (
    r"(?:ค่า\s*)?(?:ไขมัน\s*)?(?:ไตรกลีเซอไรด์|triglycerides?|TG)\s*"
    r"(?:เกิน|สูงกว่า|มากกว่า|>|above|over|greater\s+than|exceeds?)\s*"
    r"[0-9]+(?:\.[0-9]+)?(?:\s*(?:mg\s*/\s*dL|mmol\s*/\s*L))?"
)
_LDL_UNAVAILABLE = (
    r"(?:LDL(?:-C)?\s*:?\s*)?"
    r"(?:ไม่สามารถ\s*คำนวณ(?:\s*ค่า)?(?:\s*LDL(?:-C)?)?(?:\s*ได้)?"
    r"|คำนวณ(?:\s*(?:ค่า\s*)?LDL(?:-C)?)?\s*ไม่(?:ได้|สำเร็จ)"
    r"|(?:(?:cannot|can not|can't|could not|unable to)\s+(?:be\s+)?calculated?"
    r"|not\s+calcul(?:ated|able))(?:\s+LDL(?:-C)?)?)"
)
_LDL_CALCULATION_NOTE = re.compile(
    rf"(?:{_TG_ABOVE_LIMIT}[\s,;:]*)?{_LDL_UNAVAILABLE}"
    rf"(?:\s*(?:[,;:]?\s*(?:เนื่องจาก|เพราะ|due to|because(?: of)?|when)?\s*{_TG_ABOVE_LIMIT}"
    rf"|\(\s*{_TG_ABOVE_LIMIT}\s*\)))?[.!]?"
    rf"|ไม่\s*คำนวณ\s*{_TG_ABOVE_LIMIT}[.!]?",
    re.IGNORECASE,
)
_INVALID_XLSX_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_XLSX_TEXT_LIMIT = 32767
_ISSUE_DETAILS_LIMIT = 1_048_574  # Reserve a row each for the header and overflow notice.
_ISSUE_WRAP = Alignment(vertical="top", wrap_text=True)
_EXPORT_DATA_TYPES = {"Text", "Number", "Date (YYYY-MM-DD)", "Date/Time"}
_TEMPLATE_DATA_TYPES = _EXPORT_DATA_TYPES | {"Number (0–5)", "Boolean (0 or 1)"}
_REQUIRED_HEALTHINSIGHT_FIELDS = {"Title", "Name", "Surname", "BirthDate", "Gender", "HospitalNumber", "CitizenId"}


class NoMatchesError(Exception):
    """The selected complaint and dates returned no visits."""


@dataclass(frozen=True)
class ExportResult:
    filename: str
    issue_count: int


def _issue_text(value) -> str:
    text = _INVALID_XLSX_TEXT.sub(lambda match: f"\\u{ord(match[0]):04X}", str(value))
    if len(text) > _XLSX_TEXT_LIMIT:
        indication = " … (ตัดข้อความที่เกินขนาดเซลล์)"
        return text[:_XLSX_TEXT_LIMIT - len(indication)] + indication
    return text


def _create_import_issues(workbook):
    sheet = workbook.create_sheet("Import Issues")
    sheet.append(("แถวใน Data", "เซลล์", "คอลัมน์", "ค่าจาก HOSxP", "เหตุผลที่เว้นว่าง"))
    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False
    sheet.row_dimensions[1].height = 23
    for cell, width in zip(sheet[1], (16, 12, 27, 52, 62), strict=True):
        sheet.column_dimensions[cell.column_letter].width = width
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="233B50")
        cell.alignment = Alignment(vertical="center")
    return sheet


def _healthinsight_limit(number: Decimal) -> str:
    # HealthInsight parses Excel comparison text as a .NET decimal.
    if number.is_zero():
        return "0"
    if number.adjusted() < -28 or number.copy_abs() > _MAX_HEALTHINSIGHT_DECIMAL:
        raise ValueError("HealthInsight decimal limit exceeded")
    bound = format(number, "f")
    if "." in bound:
        bound = bound.rstrip("0").rstrip(".")
    digits, _, fraction = bound.lstrip("-").partition(".")
    if len(fraction) > 28 or Decimal(digits + fraction) > _MAX_HEALTHINSIGHT_DECIMAL:
        raise ValueError("HealthInsight cannot store the exact comparison bound")
    return bound


def _healthinsight_value(field: str, data_type: str, value):
    if pd.isna(value) or (isinstance(value, str) and not value.strip()):
        return None

    if field == "Gender":
        # HOSxP uses 1 for male and 2 for female. HealthInsight uses 0 and 1.
        return {1: 0, 2: 1}[Decimal(str(value).strip())]

    if data_type == "Text":
        text_value = str(value)
        if len(text_value) > _XLSX_TEXT_LIMIT:
            raise ValueError("Excel text limit exceeded")
        if _INVALID_XLSX_TEXT.search(text_value):
            raise ValueError("Text contains characters Excel cannot store")
        return text_value

    if data_type == "Number":
        number_text = str(value).strip()
        qualifier = ""
        if number_text.startswith(("<", ">")):
            qualifier, number_text = number_text[0], number_text[1:].strip()
        if _GROUPED_NUMBER.fullmatch(number_text):
            number_text = number_text.replace(",", "")
        if qualifier and not _NUMBER_LITERAL.fullmatch(number_text):
            raise ValueError("Invalid HealthInsight comparison bound")
        if field == _SPECIFIC_GRAVITY and not _NUMBER_LITERAL.fullmatch(number_text):
            raise ValueError("Invalid specific gravity number")
        number = Decimal(number_text)
        if not number.is_finite():
            raise ValueError("Excel number must be finite")
        if qualifier:
            return qualifier + _healthinsight_limit(number)
        # HealthInsight converts Excel's double-precision number to a .NET decimal.
        if number and (number.adjusted() < -28 or abs(float(number)) >= float(_MAX_HEALTHINSIGHT_DECIMAL)):
            raise ValueError("Excel number exceeds the range HealthInsight can import")
        if field == _SPECIFIC_GRAVITY:
            # Discard binary tails beyond Excel's 15 significant digits before exporting.
            return Decimal(format(number, ".15g"))
        return number

    if data_type in {"Date (YYYY-MM-DD)", "Date/Time"}:
        stamp = value if isinstance(value, date) else datetime.fromisoformat(str(value))
        if isinstance(stamp, datetime) and stamp.tzinfo is not None:
            raise ValueError("Excel date and time must be timezone-free")
        return stamp.date() if data_type == "Date (YYYY-MM-DD)" and isinstance(stamp, datetime) else stamp

    raise ValueError("Unsupported HealthInsight data type")


def _legacy_specific_gravity(value):
    try:
        return _healthinsight_value(_SPECIFIC_GRAVITY, "Number", value)
    except (InvalidOperation, ValueError):
        return value


lab_dict = {
    981: "CBC-Hb",
    983: "CBC-Hct",
    985: "CBC-MCV",
    967: "CBC-WBCCount",
    995: "CBC-PlateletCount",
    977: "CBC-Basophils",
    975: "CBC-Eosinophils",
    971: "CBC-Lymphocytes",
    973: "CBC-Monocytes",
    969: "CBC-Neutrophils",
    1035: "CBC-RBCMorphology",
    1139: "UA-Color",
    1145: _SPECIFIC_GRAVITY,
    1156: "UA-Glucose",
    1576: "UA-Protein",
    1152: "UA-Ph",
    1176: "UA-WBC",
    1172: "UA-RBC",
    1198: "UA-Sq.Epi",
    540: "Sugar-FBS",
    559: "Sugar-HbA1C",
    566: "Lipid-TC",
    568: "Lipid-HDL",
    1135: _LDL,
    879: _LDL,
    567: "Lipid-TG",
    538: "Kidney-BUN",
    539: "Kidney-Cr",
    1547: "Kidney-GFR",
    542: "Kidney-UricAcid",
    555: "Liver-SGOT",
    556: "Liver-SGPT",
    554: "Liver-ALP",
    # "":"Stool-RectalSwab",
    1357: "Stool-Parasite",
    1347: "Stool-WBC",
    1342: "Stool-RBC",
    # "":"Stool-OccultBlood",
}


class Fetcher:
    def __init__(
        self, username: str, password: str, address: str, port: str | int, database_name: str,
        *, lab_mapping: dict[str, LabItem] | None = None,
    ):
        url = URL.create(
            "mysql+mysqlconnector",
            username=username,
            password=password,
            host=address,
            port=int(port),
            database=database_name,
        )
        self.engine = create_engine(url, connect_args={"connection_timeout": 10})
        self.has_gotten_key = False
        self._healthinsight_template = None
        self.lab_mapping = lab_mapping or {}

    def getkey(self):
        smoking_query = '''
            SELECT smoking_type_name,smoking_type_id FROM smoking_type
        '''
        self.smoking_df = self.call_database(smoking_query)
        drinking_query = '''
            SELECT drinking_type_name,drinking_type_id FROM drinking_type
        '''
        self.drinking_df = self.call_database(drinking_query)

    def change_template(self, source: Path | bytes):
        template = source if isinstance(source, bytes) else Path(source).read_bytes()
        with pd.ExcelFile(BytesIO(template), engine="openpyxl") as excel:
            sheets = excel.sheet_names
            if not {"Data", "Data Dictionary"}.issubset(sheets):
                self.template = pd.read_excel(excel)
                self._healthinsight_template = None
                return

        if sheets != ["Data", "Data Dictionary"]:
            raise ValueError("Invalid HealthInsight workbook sheets")
        workbook = load_workbook(BytesIO(template), read_only=True)
        try:
            data_rows = workbook["Data"].values
            headers = next(data_rows, None)
            if any(value is not None for row in data_rows for value in row):
                raise ValueError("HealthInsight template Data sheet must be blank below its headers")

            dictionary = list(workbook["Data Dictionary"].iter_rows(min_row=2, max_col=4, values_only=True))
            data_types = {name: data_type for name, _, _, data_type in dictionary}
            if (
                tuple(data_types) != headers
                or len(dictionary) != len(data_types)
                or data_types.get("Index") != "Number"
                or data_types.get("VisitNumber") != "Text"
            ):
                raise ValueError("HealthInsight Data headers do not match the dictionary")
            if not set(data_types.values()) <= _TEMPLATE_DATA_TYPES:
                raise ValueError("HealthInsight Data Dictionary contains an unsupported type")
            for item in self.lab_mapping.values():
                if data_types.get(item.field) != "Text":
                    raise LabMappingError(f"เทมเพลต HealthInsight ต้องมีช่องข้อความ {item.field}")
        finally:
            workbook.close()
        self._healthinsight_template = template
        self._healthinsight_columns = {
            name: (column, data_types[name]) for column, name in enumerate(headers, start=1)
        }

    def close(self):
        self.engine.dispose()

    def call_database(self, sql: str, params: dict | None = None, *, expanding: str | None = None):
        statement = text(sql)
        if expanding:
            statement = statement.bindparams(bindparam(expanding, expanding=True))
        with self.engine.connect() as conn:
            result = conn.execute(statement, params)
            return pd.DataFrame.from_records(result.fetchall(), columns=list(result.keys()))

    def main(self, cc: str, start_date: date, end_date: date | None = None):
        end_date_clause = 'AND OPD.vstdate <= :end_date' if end_date is not None else ''
        date_params = {"start_date": start_date.isoformat()}
        if end_date is not None:
            date_params["end_date"] = end_date.isoformat()

        main_df = self.call_database(f'''
            SELECT PT.pname,PT.fname,PT.lname,PT.sex,OPD.hn,PT.cid,PT.birthday,OPD.vn,OPD.vstdate,OPDILL.cc_persist_disease,OPD.smoking_type_id,OPD.drinking_type_id,OPD.bw,OPD.height,OPD.waist,OPD.bps,OPD.bpd,OPD.pulse,OPD.rr,XR.report_text,OPD.cc FROM opdscreen OPD
                INNER JOIN patient PT ON PT.hn = OPD.hn
                LEFT JOIN xray_report XR ON XR.vn = OPD.vn
                LEFT JOIN opd_ill_history OPDILL ON OPDILL.hn = OPD.hn
                WHERE OPD.vstdate >= :start_date {end_date_clause} AND OPD.cc LIKE :complaint
        ''', {**date_params, "complaint": f"%{cc}%"})
        if main_df.empty:
            raise NoMatchesError

        if not self.has_gotten_key:
            self.getkey()
            self.has_gotten_key = True

        lab_results = self.call_database('''
            SELECT OPD.vn,LO.lab_items_code,LO.lab_items_name_ref,LO.lab_order_result FROM opdscreen OPD
                LEFT JOIN lab_head LH ON LH.vn = OPD.vn
                INNER JOIN lab_order LO ON LO.lab_order_number = LH.lab_order_number
                WHERE OPD.vn IN :vns AND LO.lab_order_result IS NOT NULL
        ''', {"vns": main_df["vn"].unique().tolist()}, expanding="vns")
        allergy_df = self.call_database('''
            SELECT hn, group_concat(agent SEPARATOR "; ") as agent FROM opd_allergy
                WHERE hn IN :hns
                GROUP BY hn
        ''', {"hns": main_df["hn"].unique().tolist()}, expanding="hns")

        lab_order = {code: index for index, code in enumerate(lab_dict)}
        lab_df = lab_results.loc[lab_results["lab_items_code"].isin(lab_dict)].sort_values(
            by="lab_items_code", key=lambda codes: codes.map(lab_order), kind="stable",
        )
        lab_df["lab_items_code"] = lab_df["lab_items_code"].map(lab_dict)

        lab_df['lab_items_code'] = pd.Categorical(
            lab_df['lab_items_code'], ordered=True, categories=lab_df['lab_items_code'].unique())

        lab_df = lab_df.drop_duplicates(subset=["vn", "lab_items_code"]).pivot(
            index="vn", columns="lab_items_code", values="lab_order_result")

        main_df = main_df \
            .merge(self.smoking_df, on="smoking_type_id", how="left") \
            .merge(self.drinking_df, on="drinking_type_id", how="left") \
            .drop(columns=["smoking_type_id", "drinking_type_id"])
        if not allergy_df.empty:
            main_df = main_df.merge(allergy_df, on="hn", how="left")
        else:
            main_df["agent"] = np.nan
        if not lab_df.empty:
            main_df = main_df.merge(lab_df, on="vn", how="left")

        main_df = main_df.groupby("hn", as_index=False).first()
        if self.lab_mapping and self._healthinsight_template is not None:
            supplement = self.supplemental_labs(lab_results, main_df["vn"])
            if not supplement.empty:
                main_df = main_df.merge(supplement, on="vn", how="left", validate="one_to_one")

        missing_xray_hns = main_df.loc[main_df["report_text"].isna(), "hn"].tolist()
        if missing_xray_hns:
            xray_df = self.call_database(f'''
                    SELECT OPD.hn,XR.report_text FROM opdscreen OPD
                    LEFT JOIN xray_report XR ON XR.vn = OPD.vn
                    WHERE OPD.hn IN :hns AND OPD.vstdate >= :start_date {end_date_clause}
                        AND (XR.report_text LIKE '%CXR%' OR XR.report_text LIKE '%CHEST%')
            ''', {
                **date_params,
                "start_date": (start_date - timedelta(days=3)).isoformat(),
                "hns": missing_xray_hns,
            }, expanding="hns")
            if not xray_df.empty:
                xray_by_hn = xray_df.groupby("hn")["report_text"].first()
                main_df["report_text"] = (
                    main_df["report_text"].astype("string").fillna(main_df["hn"].map(xray_by_hn))
                )

        main_df = main_df.rename(columns={
            "pname": "Title",
            "fname": "Name",
            "lname": "Surname",
            "sex": "Gender",
            "hn": "HospitalNumber",
            "cid": "CitizenId",
            "birthday": "BirthDate",
            "vn": "VisitNumber",
            "vstdate": "VisitDate",
            "cc_persist_disease": "HX-UnderlyingDisease",
            "smoking_type_name": "HX-Smoking",
            "drinking_type_name": "HX-Alcohol",
            "agent": "HX-Allergy",
            "bw": "PE-Weight",
            "height": "PE-Height",
            "waist": "PE-Waist",
            "bps": "PE-SBP",
            "bpd": "PE-DBP",
            "pulse": "PE-Pulse",
            "rr": "PE-RR",
            "report_text": "Image-ChestXray",
        })

        disease = main_df["HX-UnderlyingDisease"].astype("string")
        main_df["HX-UnderlyingDisease"] = (
            disease.str.replace(",", ";").str.replace("/", ";").str.strip()
        )
        main_df["Image-ChestXray"] = main_df["Image-ChestXray"].astype("string").str.replace("�", "").str.strip()
        zero_as_missing = ["PE-Weight", "PE-Waist", "PE-SBP", "PE-DBP", "PE-Pulse", "PE-RR"]
        main_df[zero_as_missing] = main_df[zero_as_missing].replace(0, np.nan)
        if self._healthinsight_template is None:
            main_df["HX-UnderlyingDisease"] = main_df["HX-UnderlyingDisease"].replace("", "-").fillna("-")
            main_df["HX-Allergy"] = main_df["HX-Allergy"].astype("string").fillna("-")
            main_df["HX-Smoking"] = main_df["HX-Smoking"].astype("string").str.replace("ไม่เคยสูบ", "-")
            main_df["HX-Alcohol"] = main_df["HX-Alcohol"].astype("string").str.replace("ไม่ดื่ม", "-")
            if _LDL in main_df:
                main_df[_LDL] = pd.to_numeric(main_df[_LDL], errors="coerce")
            if {"UA-Sq.Epi", "UA-Color"}.issubset(main_df.columns):
                epi = main_df["UA-Sq.Epi"].astype(object)
                main_df["UA-Sq.Epi"] = epi.mask(main_df["UA-Color"].notna() & epi.isna(), "-")

        return main_df.astype(object).where(main_df.notna(), "")

    def supplemental_labs(self, results: pd.DataFrame, visits: pd.Series) -> pd.DataFrame:
        rows = results.loc[results["vn"].isin(visits)].copy()
        # Driver results can be integer IDs or text IDs with leading zeros.
        codes = rows["lab_items_code"].map(
            lambda value: str(value).removesuffix(".0") if isinstance(value, float) else str(value).strip()
        )
        rows["item"] = codes.map(self.lab_mapping)
        rows = rows.loc[rows["item"].notna() & rows["lab_order_result"].notna()]
        values = []
        for vn, name, result, item in rows[["vn", "lab_items_name_ref", "lab_order_result", "item"]].itertuples(
            index=False, name=None
        ):
            value = str(result)
            if not value.strip():
                continue
            actual_name = lab_item_name_key(name) if isinstance(name, str) else ""
            if not actual_name or actual_name != lab_item_name_key(item.name):
                raise LabMappingError(f"ชื่อรายการตรวจของ {item.field} ไม่ตรงกับ lab-mapping.json")
            values.append((vn, item.field, value))

        labs = pd.DataFrame(values, columns=["vn", "field", "result"]).drop_duplicates()
        conflicts = labs.loc[labs.duplicated(["vn", "field"]), "field"]
        if not conflicts.empty:
            raise LabMappingError(f"พบผลแล็บ {conflicts.iloc[0]} มากกว่าหนึ่งค่าใน visit เดียวกัน")
        return labs.pivot(index="vn", columns="field", values="result")

    def _write_healthinsight(self, output: pd.DataFrame, path: Path) -> int:
        columns = self._healthinsight_columns
        fields = output.columns.drop(["cc", "Index"], errors="ignore")
        if not fields.is_unique or not set(fields).issubset(columns):
            raise ValueError("HOSxP report fields do not match the HealthInsight template")

        bindings = [(field, *columns[field]) for field in fields]
        if any(data_type not in _EXPORT_DATA_TYPES for _, _, data_type in bindings):
            raise ValueError("An exported HealthInsight column uses an unsupported type")
        rows = output.sort_values(by="VisitNumber", kind="stable")[fields].itertuples(index=False, name=None)
        workbook = load_workbook(BytesIO(self._healthinsight_template))
        issue_count = 0
        issues = None
        try:
            data = workbook["Data"]
            for row, values in enumerate(rows, start=2):
                data.cell(row=row, column=columns["Index"][0], value=row - 1)
                for (field, column, data_type), value in zip(bindings, values):
                    reason = "HOSxP แจ้งว่าคำนวณ LDL ไม่ได้"
                    try:
                        if (
                            field == _LDL and data_type == "Number" and isinstance(value, str)
                            and _LDL_CALCULATION_NOTE.fullmatch(value.strip())
                        ):
                            data.cell(row=row, column=column).comment = Comment(_issue_text(value), "HOSxP", width=360)
                        else:
                            converted = _healthinsight_value(field, data_type, value)
                            if (converted is None or converted == "-") and field in _REQUIRED_HEALTHINSIGHT_FIELDS:
                                reason = "ขาดข้อมูลในช่องบังคับสำหรับนำเข้า HealthInsight"
                            elif converted is None:
                                continue
                            else:
                                cell = data.cell(row=row, column=column, value=converted)
                                if isinstance(converted, str):
                                    cell.data_type = "s"
                                elif data_type == "Date (YYYY-MM-DD)":
                                    cell.number_format = "yyyy-mm-dd"
                                elif data_type == "Date/Time":
                                    cell.number_format = "yyyy-mm-dd hh:mm:ss"
                                continue
                    except (IllegalCharacterError, InvalidOperation, KeyError, OverflowError, ValueError):
                        reason = f"ค่าต้นทางไม่ตรงกับชนิดข้อมูล {data_type} ของ HealthInsight"
                        if field in _REQUIRED_HEALTHINSIGHT_FIELDS:
                            reason += " ช่องนี้จำเป็นสำหรับนำเข้า"

                    issue_count += 1
                    if issues is None:
                        issues = _create_import_issues(workbook)
                    if issue_count <= _ISSUE_DETAILS_LIMIT:
                        address = f"{get_column_letter(column)}{row}"
                        original = None if pd.isna(value) else _issue_text(value)
                        issues.append((row, address, field, original, reason))
                        raw = issues.cell(row=issue_count + 1, column=4)
                        if original is not None:
                            raw.data_type = "s"
                        raw.alignment = _ISSUE_WRAP
                        issues.cell(row=issue_count + 1, column=5).alignment = _ISSUE_WRAP
            if issues is not None:
                issues.auto_filter.ref = issues.dimensions
                if issue_count > _ISSUE_DETAILS_LIMIT:
                    extra = issue_count - _ISSUE_DETAILS_LIMIT
                    issues.append((None, None, None, None, f"รายการที่เกินขนาดชีตและไม่ได้แสดงอีก {extra:,} เซลล์"))
            workbook.save(path)
        finally:
            workbook.close()
        return issue_count

    def _write_legacy(self, output: pd.DataFrame, path: Path):
        out = self.template.reindex(self.template.index.union(output.index))
        for col in output.columns:
            values = output[col]
            out[col] = values.map(_legacy_specific_gravity) if col == _SPECIFIC_GRAVITY else values
        out.insert(0, "cc", out.pop("cc"))
        out.sort_values(by="VisitNumber").to_excel(path, engine="openpyxl")

    def get_data(
        self,
        cc: str,
        start_date: QDate,
        end_date: QDate | None = None,
        *,
        output_dir: Path = Path("outputs"),
    ) -> str:
        return self.export_data(cc, start_date, end_date, output_dir=output_dir).filename

    def export_data(
        self,
        cc: str,
        start_date: QDate,
        end_date: QDate | None = None,
        *,
        output_dir: Path = Path("outputs"),
    ) -> ExportResult:
        output = self.main(cc, start_date.toPython(), end_date.toPython() if end_date is not None else None)
        name = re.sub(r"[^\u0E00-\u0E7Fa-zA-Z'. ]", "_", cc)
        dates = start_date.toString("yyyy-MM-dd")
        if end_date is not None:
            dates += end_date.toString("yyyy-MM-dd")
        filename = f"output_{name[:255 - len('output_.xlsx') - len(dates)]}{dates}.xlsx"

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output_dir, suffix=".xlsx", delete=False) as file:
            temporary_path = Path(file.name)
        issue_count = 0
        try:
            if self._healthinsight_template is not None:
                issue_count = self._write_healthinsight(output, temporary_path)
            else:
                self._write_legacy(output, temporary_path)
            temporary_path.replace(output_dir / filename)
        finally:
            temporary_path.unlink(missing_ok=True)
        return ExportResult(filename, issue_count)
