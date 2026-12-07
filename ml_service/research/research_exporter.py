"""
Research Contribution Exporter (v3 — Strictly Verified Metrics Only)
Loads genuine held-out experimental metrics from evaluation_results_v3.json
(never hardcoded fabricated metrics) and exports CSV, Excel, PDF, and LaTeX tables.
"""
import json
import os
import csv
import logging
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)
OUT_DIR = os.path.join(os.path.dirname(__file__), "../models")
EVAL_V3_PATH = os.path.join(OUT_DIR, "evaluation_results_v3.json")

MODEL_DETAILS = {
    "mean_baseline": {"full_name": "Training-Set Mean Baseline", "type": "Naive Baseline"},
    "persistence_baseline": {"full_name": "Previous-Semester Persistence", "type": "Temporal Baseline"},
    "linear_regression": {"full_name": "Ordinary Least Squares", "type": "Linear Baseline"},
    "ridge_regression": {"full_name": "Ridge Linear Regression", "type": "Regularized Linear"},
    "decision_tree": {"full_name": "Decision Tree Regressor", "type": "Single Tree"},
    "random_forest": {"full_name": "Random Forest Regressor", "type": "Bagging Ensemble"},
    "xgboost": {"full_name": "eXtreme Gradient Boosting", "type": "Gradient Boosted Trees"},
    "lightgbm": {"full_name": "Light Gradient Boosting Machine", "type": "Histogram GBDT"},
    "catboost": {"full_name": "Categorical Boosting", "type": "Ordered GBDT"},
    "lstm": {"full_name": "Unidirectional LSTM", "type": "Sequence Deep Learning"},
    "bilstm": {"full_name": "Bidirectional LSTM", "type": "Sequence Deep Learning"},
    "bilstm_attention": {"full_name": "Bidirectional LSTM + Attention", "type": "Attention Sequence DL"},
    "stacking_4": {"full_name": "4-Model Tree Ridge Stacking", "type": "Homogeneous Tree Stack"},
    "stacking_5": {"full_name": "5-Model Hybrid Ridge Stacking", "type": "Hybrid Tabular+Sequence Stack"},
    "stacking_ensemble": {"full_name": "5-Model Hybrid Ridge Stacking", "type": "Hybrid Tabular+Sequence Stack"},
}

METRICS_HEADERS = [
    "Model", "Full Name", "MAE", "RMSE", "R2",
    "TolAcc(±0.5)", "ClsAcc", "Precision", "Recall", "Specificity", "F1", "ROC-AUC", "MCC"
]


def load_verified_metrics() -> Dict[str, Any]:
    """Load actual evaluated metrics produced by run_research_suite.py / train_ensemble.py."""
    if os.path.exists(EVAL_V3_PATH):
        with open(EVAL_V3_PATH, "r") as f:
            data = json.load(f)
        return data.get("models", data)
    return {}


class ResearchExporter:

    def __init__(self, results: Optional[Dict] = None):
        self.results = results if results is not None else load_verified_metrics()

    def _rows(self):
        rows = []
        for key, m in self.results.items():
            if key.startswith("_") or not isinstance(m, dict) or "mae" not in m:
                continue
            detail = MODEL_DETAILS.get(key, {})
            rows.append([
                key.replace("_", " ").title(),
                detail.get("full_name", key),
                f"{m.get('mae', 0):.4f}",
                f"{m.get('rmse', 0):.4f}",
                f"{m.get('r2', 0):.4f}",
                f"{m.get('tolerance_acc_050', m.get('accuracy', 0))*100:.2f}%",
                f"{m.get('cls_accuracy', 0)*100:.2f}%",
                f"{m.get('precision', 0)*100:.2f}%",
                f"{m.get('recall', 0)*100:.2f}%",
                f"{m.get('specificity', 0)*100:.2f}%",
                f"{m.get('f1_score', 0)*100:.2f}%",
                f"{m.get('roc_auc', 0):.4f}",
                f"{m.get('mcc', 0):.4f}",
            ])
        return rows

    def export_csv(self, path: Optional[str] = None) -> str:
        path = path or os.path.join(OUT_DIR, "model_comparison.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(METRICS_HEADERS)
            w.writerows(self._rows())
        logger.info(f"[Research] CSV -> {path}")
        return path

    def export_excel(self, path: Optional[str] = None) -> str:
        path = path or os.path.join(OUT_DIR, "model_comparison.xlsx")
        try:
            import openpyxl
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Model Comparison"
            ws.append(METRICS_HEADERS)
            for row in self._rows():
                ws.append(row)
            wb.save(path)
        except ImportError:
            path = path.replace(".xlsx", ".csv")
            self.export_csv(path)
        return path

    def export_pdf(self, path: Optional[str] = None) -> str:
        path = path or os.path.join(OUT_DIR, "model_comparison.pdf")
        try:
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib import colors
            from reportlab.lib.styles import ParagraphStyle
            from reportlab.lib.units import cm
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.enums import TA_CENTER

            doc = SimpleDocTemplate(path, pagesize=landscape(A4), rightMargin=1*cm, leftMargin=1*cm, topMargin=1.2*cm, bottomMargin=1.2*cm)
            story = [
                Paragraph("SAPFS — Verified Model Comparison (Leakage-Free Held-Out Test)", ParagraphStyle("T", fontSize=14, fontName="Helvetica-Bold", alignment=TA_CENTER)),
                Spacer(1, 0.4*cm),
            ]
            tdata = [METRICS_HEADERS] + self._rows()
            tbl = Table(tdata)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
            ]))
            story.append(tbl)
            doc.build(story)
        except ImportError:
            logger.warning("[Research] ReportLab not installed")
        return path

    def export_all(self) -> Dict[str, str]:
        return {
            "csv": self.export_csv(),
            "excel": self.export_excel(),
            "pdf": self.export_pdf(),
        }

    def get_latex_table(self) -> str:
        rows = self._rows()
        lines = [
            r"\begin{table}[htbp]",
            r"\centering",
            r"\caption{Comparison of Baseline, Single ML, Sequence DL, and Stacking Models on Held-Out Student-Level Test Set}",
            r"\label{tab:model_comparison}",
            r"\resizebox{\textwidth}{!}{%",
            r"\begin{tabular}{lccccccccccc}",
            r"\hline",
            r"\textbf{Model} & \textbf{MAE} & \textbf{RMSE} & \textbf{R$^2$} & \textbf{TolAcc($\pm 0.5$)} & \textbf{ClsAcc} & \textbf{Prec} & \textbf{Rec} & \textbf{Spec} & \textbf{F1} & \textbf{AUC} & \textbf{MCC} \\",
            r"\hline",
        ]
        for r in rows:
            model = r[0]
            vals = [v.replace("%", r"\%") for v in r[2:]]
            line = f"{model} & " + " & ".join(vals) + r" \\"
            lines.append(line)
        lines += [r"\hline", r"\end{tabular}}", r"\end{table}"]
        return "\n".join(lines)
