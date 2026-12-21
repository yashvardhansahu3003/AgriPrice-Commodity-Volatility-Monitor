from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT_DIR / "config" / "taxonomy_and_units.json"
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SQL_DIR = ROOT_DIR / "sql"
EXPORTS_DIR = ROOT_DIR / "exports"
TABLEAU_DIR = EXPORTS_DIR / "tableau"
REPORTS_DIR = ROOT_DIR / "reports"
CHARTS_DIR = REPORTS_DIR / "charts"
DOCS_DIR = ROOT_DIR / "docs"

RAW_CSV_PATH = RAW_DIR / "agmarknet_mandi_raw.csv"
DB_PATH = DATA_DIR / "agriprice.db"


@dataclass(frozen=True)
class TaxonomyConfig:
    commodity_aliases: Dict[str, Dict[str, str]]
    unit_multipliers: Dict[str, float]
    state_aliases: Dict[str, str]


def load_taxonomy_config(path: Path = CONFIG_PATH) -> TaxonomyConfig:
    with path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return TaxonomyConfig(
        commodity_aliases=raw["commodity_aliases"],
        unit_multipliers=raw["unit_multipliers_to_quintal"],
        state_aliases=raw["state_aliases"],
    )


def ensure_directories() -> None:
    for directory in (RAW_DIR, PROCESSED_DIR, EXPORTS_DIR, TABLEAU_DIR, REPORTS_DIR, CHARTS_DIR, DOCS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
