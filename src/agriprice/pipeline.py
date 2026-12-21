from __future__ import annotations

import argparse
import json
import shutil
from typing import Dict

from .analytics import run_analytics
from .config import DOCS_DIR, RAW_CSV_PATH, REPORTS_DIR, ROOT_DIR, ensure_directories
from .dashboard import generate_plotly_dashboard
from .etl import run_etl
from .export_charts import generate_static_charts
from .export_excel import export_excel_workbook
from .export_tableau import export_tableau_pack
from .generate_dataset import generate_raw_agmarknet_dataset


def run_full_pipeline(regenerate_raw: bool = False) -> Dict[str, object]:
    ensure_directories()
    if regenerate_raw or not RAW_CSV_PATH.exists():
        generate_raw_agmarknet_dataset(output_path=RAW_CSV_PATH)

    etl_stats = run_etl(raw_csv_path=RAW_CSV_PATH)
    analytics_stats = run_analytics()
    tableau_counts = export_tableau_pack()
    excel_path = export_excel_workbook(etl_stats=etl_stats, analytics_stats=analytics_stats)
    dashboard_path = generate_plotly_dashboard(
        etl_stats=etl_stats, analytics_stats=analytics_stats
    )
    pages_path = DOCS_DIR / "index.html"
    shutil.copy2(dashboard_path, pages_path)
    chart_paths = generate_static_charts()

    summary: Dict[str, object] = {
        "etl": etl_stats,
        "analytics": analytics_stats,
        "exports": {
            "tableau_csv_rows": tableau_counts,
            "excel_workbook": str(excel_path.relative_to(ROOT_DIR)),
            "plotly_dashboard": str(dashboard_path.relative_to(ROOT_DIR)),
            "github_pages_dashboard": str(pages_path.relative_to(ROOT_DIR)),
            "static_charts": [str(p.relative_to(ROOT_DIR)) for p in chart_paths.values()],
        },
    }
    summary_path = REPORTS_DIR / "pipeline_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AgriPrice Regional Commodity Volatility & Anomaly Monitor Pipeline"
    )
    parser.add_argument(
        "--regenerate-raw",
        action="store_true",
        help="Regenerate the raw Agmarknet CSV dataset before running ETL.",
    )
    args = parser.parse_args()
    summary = run_full_pipeline(regenerate_raw=args.regenerate_raw)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
