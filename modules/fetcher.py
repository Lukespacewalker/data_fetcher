import re
from datetime import date, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd
from PySide6.QtCore import QDate
from sqlalchemy import URL, bindparam, create_engine, text


class NoMatchesError(Exception):
    """The selected complaint and dates returned no visits."""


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
    1145: "UA-Sp.gr",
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
    1135: "Lipid-LDL",
    879: "Lipid-LDL",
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
    def __init__(self, username: str, password: str, address: str, port: str | int, database_name: str):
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

    def getkey(self):
        smoking_query = '''
            SELECT smoking_type_name,smoking_type_id FROM smoking_type
        '''
        self.smoking_df = self.call_database(smoking_query)
        drinking_query = '''
            SELECT drinking_type_name,drinking_type_id FROM drinking_type
        '''
        self.drinking_df = self.call_database(drinking_query)

    def change_template(self, path: Path):
        self.template = pd.read_excel(path)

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

        missing_xray_hns = main_df.loc[main_df["report_text"].isna(), "hn"].unique().tolist()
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
                main_df = main_df.groupby("hn", as_index=False).first()
                xray_by_hn = xray_df.groupby("hn")["report_text"].first()
                main_df["report_text"] = (
                    main_df["report_text"].astype("string").fillna(main_df["hn"].map(xray_by_hn))
                )

        lab_df = self.call_database('''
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
        lab_df = lab_df.loc[lab_df["lab_items_code"].isin(lab_dict)].sort_values(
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
            disease.str.replace(",", ";").str.replace("/", ";").str.strip().replace("", "-").fillna("-")
        )
        main_df["HX-Allergy"] = main_df["HX-Allergy"].astype("string").fillna("-")
        main_df["HX-Smoking"] = main_df["HX-Smoking"].astype("string").str.replace("ไม่เคยสูบ", "-")
        main_df["HX-Alcohol"] = main_df["HX-Alcohol"].astype("string").str.replace("ไม่ดื่ม", "-")
        main_df["Image-ChestXray"] = main_df["Image-ChestXray"].astype("string").str.replace("�", "").str.strip()
        zero_as_missing = ["PE-Weight", "PE-Waist", "PE-SBP", "PE-DBP", "PE-Pulse", "PE-RR"]
        main_df[zero_as_missing] = main_df[zero_as_missing].replace(0, np.nan)
        if "Lipid-LDL" in main_df:
            main_df["Lipid-LDL"] = pd.to_numeric(main_df["Lipid-LDL"], errors="coerce")
        if {"UA-Sq.Epi", "UA-Color"}.issubset(main_df.columns):
            epi = main_df["UA-Sq.Epi"].astype(object)
            main_df["UA-Sq.Epi"] = epi.mask(main_df["UA-Color"].notna() & epi.isna(), "-")

        return main_df.astype(object).where(main_df.notna(), "")

    def get_data(
        self,
        cc: str,
        start_date: QDate,
        end_date: QDate | None = None,
        *,
        output_dir: Path = Path("outputs"),
    ) -> str:
        output = self.main(cc, start_date.toPython(), end_date.toPython() if end_date is not None else None)
        out = self.template.reindex(self.template.index.union(output.index))
        for col in output.columns:
            out[col] = output[col]
        out.insert(0, "cc", out.pop("cc"))
        name = re.sub(r"[^\u0E00-\u0E7Fa-zA-Z'. ]", "_", cc)
        dates = start_date.toString("yyyy-MM-dd")
        if end_date is not None:
            dates += end_date.toString("yyyy-MM-dd")
        filename = f"output_{name[:255 - len('output_.xlsx') - len(dates)]}{dates}.xlsx"

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output_dir, suffix=".xlsx", delete=False) as file:
            temporary_path = Path(file.name)
        try:
            out.sort_values(by="VisitNumber").to_excel(temporary_path, engine="openpyxl")
            temporary_path.replace(output_dir / filename)
        finally:
            temporary_path.unlink(missing_ok=True)
        return filename
