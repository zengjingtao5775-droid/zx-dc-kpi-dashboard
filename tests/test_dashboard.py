import json
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]


class DashboardTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

    def test_unmet_reasons_match_employee_kpi_and_month_under_each_chart(self):
        workbook = BytesIO()
        kpis = pd.DataFrame(
            [
                ["Modelist", "Jiao Chen", "TP PAP RFT", 0.4, 0.4, 0.95],
                ["Modelist", "Mengli Jiang", "TP PAP RFT", 0, "NA", 1],
            ],
            columns=["JOB", "NAME", "KPI", "2026/9", "2026/10", "2026/11"],
        )
        reasons = pd.DataFrame(
            [
                ["Modelist", "Jiao Chen", "TP PAP RFT", "2026/09", "First <reason>"],
                ["Modelist", "Jiao Chen", "TP PAP RFT", "2026/10", "Next month reason"],
                ["Modelist", "Jiao Chen", "TP PAP RFT", "2026/11", "At target"],
                ["Modelist", "Jiao Chen", "TP TF RFT", "2026/09", "Other KPI"],
                ["Designer", "Jiao Chen", "TP PAP RFT", "2026/09", "Other role"],
                ["Modelist", "Mengli Jiang", "TP PAP RFT", "2026/10", "Inapplicable"],
            ],
            columns=["岗位", "员工", "KPI", "月份", "原因"],
        )
        with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
            kpis.to_excel(writer, sheet_name="DATABASE for Dashboard", index=False)
            reasons.to_excel(writer, sheet_name="未达标原因", index=False)

        with patch("google_source.download_google_sheet", return_value=workbook.getvalue()):
            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()

        self.assertEqual(len(app.exception), 0)
        panels = [item.value for item in app.markdown if item.value.startswith('<ul style=')]
        self.assertEqual(len(panels), 2)
        self.assertIn("First &lt;reason&gt;", panels[0])
        self.assertLess(panels[0].index("Next month reason"), panels[0].index("First &lt;reason&gt;"))
        self.assertIn("实际 0.0%", panels[1])
        self.assertIn("原因未填写", panels[1])
        self.assertNotIn("First &lt;reason&gt;", panels[1])
        for excluded in ("At target", "Other KPI", "Other role", "Inapplicable"):
            self.assertNotIn(excluded, "".join(panels))

    def test_role_filter_opens_employee_trend(self):
        workbook = BytesIO()
        rows = [
            ["Modelist", "Jiao Chen", "TP BOM RFT", 0.96, 0],
            ["Modelist", "Mengli Jiang", "TP PAP RFT", 1, 0.94],
            ["ME", "Cancan Gong", "SOT RFT", 1, 0.95],
            ["Designer", "Louis Diao", "3D RFT", 1, 0.9],
            ["PIS", "Bethy Tang", "SSS RFT", 0, "NA"],
        ]
        with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
            pd.DataFrame(rows, columns=["JOB", "NAME", "KPI", "2026/8", "2026/9"]).to_excel(
                writer, sheet_name="DATABASE for Dashboard", index=False
            )

        for role, name, module in (
            ("ME", "Cancan Gong", "SOT RFT"),
            ("Designer", "Louis Diao", "3D RFT"),
            ("PIS", "Bethy Tang", "SSS RFT"),
        ):
            with self.subTest(role=role):
                def role_filter(label, options, **kwargs):
                    return [role] if label == "职位" else [name]

                with patch("google_source.download_google_sheet", return_value=workbook.getvalue()), patch(
                    "streamlit.multiselect", side_effect=role_filter
                ):
                    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
                    app.session_state["selected_kpi_module"] = "TP RFT"
                    app.run()
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(app.session_state["selected_kpi_module"], module)
                self.assertIn(f"#### {name}", [item.value for item in app.markdown])
                charts = app.get("plotly_chart")
                self.assertEqual(len(charts), 1)
                spec = json.loads(charts[0].proto.spec)
                self.assertTrue(any(
                    values[1] == name
                    for trace in spec["data"]
                    for values in trace.get("customdata", [])
                ))
                self.assertTrue(all("lines" in trace["mode"] for trace in spec["data"]))


if __name__ == "__main__":
    unittest.main()
