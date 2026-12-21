from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from .config import RAW_CSV_PATH, ensure_directories


@dataclass(frozen=True)
class CommoditySpec:
    canonical: str
    aliases: List[str]
    varieties: List[str]
    base_price_qtl: float
    volatility_sigma: float
    peak_month: int
    seasonal_amp: float
    avg_arrivals_tonnes: float


COMMODITY_SPECS: List[CommoditySpec] = [
    CommoditySpec(
        canonical="Onion",
        aliases=["Onion", "Pyaz", "Onion Red", "Onion (Nasik)", "Onion Big"],
        varieties=["Nasik Red", "Pune", "Bellary Red", "Local"],
        base_price_qtl=2350.0,
        volatility_sigma=0.075,
        peak_month=10,
        seasonal_amp=0.34,
        avg_arrivals_tonnes=240.0,
    ),
    CommoditySpec(
        canonical="Potato",
        aliases=["Potato", "Potato (Local)", "Aloo", "Potato Jyoti"],
        varieties=["Jyoti", "Kufri Bahar", "Chandramukhi", "Local"],
        base_price_qtl=1750.0,
        volatility_sigma=0.055,
        peak_month=9,
        seasonal_amp=0.22,
        avg_arrivals_tonnes=310.0,
    ),
    CommoditySpec(
        canonical="Tomato",
        aliases=["Tomato", "Tamatar", "Tomato (Hybrid)", "Tomato Local"],
        varieties=["Hybrid", "Desi", "Local"],
        base_price_qtl=2600.0,
        volatility_sigma=0.115,
        peak_month=7,
        seasonal_amp=0.42,
        avg_arrivals_tonnes=165.0,
    ),
    CommoditySpec(
        canonical="Green Chilli",
        aliases=["Green Chilli", "Chilli Green", "Hari Mirch"],
        varieties=["Guntur", "Teja", "Local"],
        base_price_qtl=4400.0,
        volatility_sigma=0.085,
        peak_month=8,
        seasonal_amp=0.25,
        avg_arrivals_tonnes=55.0,
    ),
    CommoditySpec(
        canonical="Garlic",
        aliases=["Garlic", "Lahsun", "Garlic (Dry)"],
        varieties=["Desi", "G282", "Average"],
        base_price_qtl=9800.0,
        volatility_sigma=0.068,
        peak_month=12,
        seasonal_amp=0.26,
        avg_arrivals_tonnes=75.0,
    ),
    CommoditySpec(
        canonical="Wheat",
        aliases=["Wheat", "Gehu", "Wheat (Sharbati)", "Wheat Dara"],
        varieties=["Sharbati", "Lokwan", "Dara", "147 Average"],
        base_price_qtl=2480.0,
        volatility_sigma=0.024,
        peak_month=2,
        seasonal_amp=0.09,
        avg_arrivals_tonnes=480.0,
    ),
    CommoditySpec(
        canonical="Paddy (Common)",
        aliases=["Paddy", "Paddy(Dhan)(Common)", "Paddy (Dhan)", "Dhan", "Rice Paddy"],
        varieties=["Common", "Sona Masoori", "1121", "Swarna"],
        base_price_qtl=2290.0,
        volatility_sigma=0.026,
        peak_month=8,
        seasonal_amp=0.08,
        avg_arrivals_tonnes=520.0,
    ),
    CommoditySpec(
        canonical="Bengal Gram (Chana)",
        aliases=["Bengal Gram", "Bengal Gram(Gram)(Whole)", "Chana", "Gram Whole"],
        varieties=["Desi", "Kabuli", "Average"],
        base_price_qtl=5850.0,
        volatility_sigma=0.036,
        peak_month=1,
        seasonal_amp=0.11,
        avg_arrivals_tonnes=140.0,
    ),
    CommoditySpec(
        canonical="Arhar (Tur/Red Gram)",
        aliases=["Arhar (Tur)", "Arhar (Tur/Red Gram)(Whole)", "Tur Dal", "Toor"],
        varieties=["Red", "White", "Average"],
        base_price_qtl=9450.0,
        volatility_sigma=0.045,
        peak_month=10,
        seasonal_amp=0.14,
        avg_arrivals_tonnes=95.0,
    ),
    CommoditySpec(
        canonical="Mustard Seed",
        aliases=["Mustard", "Mustard Seed", "Sarson", "Rapeseed & Mustard"],
        varieties=["Black", "Yellow", "Average"],
        base_price_qtl=5450.0,
        volatility_sigma=0.033,
        peak_month=12,
        seasonal_amp=0.10,
        avg_arrivals_tonnes=190.0,
    ),
    CommoditySpec(
        canonical="Soybean",
        aliases=["Soyabean", "Soybean", "Soyabean (Yellow)"],
        varieties=["Yellow", "Black", "Average"],
        base_price_qtl=4550.0,
        volatility_sigma=0.035,
        peak_month=7,
        seasonal_amp=0.11,
        avg_arrivals_tonnes=260.0,
    ),
    CommoditySpec(
        canonical="Turmeric (Finger)",
        aliases=["Turmeric", "Turmeric (Finger)", "Haldi"],
        varieties=["Finger", "Nizamabad", "Salem"],
        base_price_qtl=13800.0,
        volatility_sigma=0.048,
        peak_month=11,
        seasonal_amp=0.15,
        avg_arrivals_tonnes=65.0,
    ),
]

STATE_MARKETS: Dict[str, Tuple[str, List[Tuple[str, str]], float]] = {
    "Maharashtra": (
        "MH",
        [("Nashik", "Lasalgaon"), ("Nashik", "Pimpalgaon"), ("Pune", "Pune APMC"), ("Solapur", "Solapur")],
        0.94,
    ),
    "Madhya Pradesh": (
        "MP",
        [("Indore", "Indore"), ("Neemuch", "Neemuch"), ("Sehore", "Sehore"), ("Ujjain", "Ujjain")],
        0.91,
    ),
    "Uttar Pradesh": (
        "UP",
        [("Agra", "Agra"), ("Lucknow", "Lucknow"), ("Kanpur", "Kanpur"), ("Varanasi", "Varanasi")],
        0.95,
    ),
    "Karnataka": (
        "KA",
        [("Bengaluru", "Binny Mill (F&V)"), ("Dharwad", "Hubli (Amargol)"), ("Davanagere", "Davanagere")],
        1.03,
    ),
    "Gujarat": (
        "GJ",
        [("Rajkot", "Gondal"), ("Mehsana", "Unjha"), ("Bhavnagar", "Mahuva")],
        0.96,
    ),
    "Rajasthan": (
        "RJ",
        [("Kota", "Kota"), ("Alwar", "Alwar"), ("Jaipur", "Jaipur (F&V)")],
        0.93,
    ),
    "Punjab": (
        "PB",
        [("Ludhiana", "Khanna"), ("Ludhiana", "Ludhiana"), ("Amritsar", "Amritsar")],
        0.97,
    ),
    "Andhra Pradesh": (
        "AP",
        [("Guntur", "Guntur"), ("Kurnool", "Kurnool")],
        1.02,
    ),
    "West Bengal": (
        "WB",
        [("Hooghly", "Sheoraphuli"), ("Darjeeling", "Siliguri"), ("Kolkata", "Posta Bazar")],
        1.09,
    ),
    "Tamil Nadu": (
        "TN",
        [("Erode", "Erode"), ("Dindigul", "Oddanchatram"), ("Coimbatore", "Coimbatore")],
        1.11,
    ),
    "Bihar": (
        "BR",
        [("Patna", "Patna"), ("Muzaffarpur", "Muzaffarpur")],
        1.04,
    ),
    "Telangana": (
        "TS",
        [("Warangal", "Warangal"), ("Nizamabad", "Nizamabad")],
        1.01,
    ),
}

STATE_COMMODITIES: Dict[str, List[str]] = {
    "Maharashtra": ["Onion", "Tomato", "Potato", "Soybean", "Arhar (Tur/Red Gram)", "Bengal Gram (Chana)", "Turmeric (Finger)", "Green Chilli"],
    "Madhya Pradesh": ["Onion", "Potato", "Garlic", "Wheat", "Soybean", "Bengal Gram (Chana)", "Mustard Seed", "Tomato"],
    "Uttar Pradesh": ["Potato", "Wheat", "Paddy (Common)", "Onion", "Tomato", "Mustard Seed", "Garlic", "Green Chilli"],
    "Karnataka": ["Onion", "Tomato", "Arhar (Tur/Red Gram)", "Green Chilli", "Potato", "Paddy (Common)", "Turmeric (Finger)"],
    "Gujarat": ["Onion", "Potato", "Garlic", "Mustard Seed", "Wheat", "Bengal Gram (Chana)", "Green Chilli"],
    "Rajasthan": ["Mustard Seed", "Wheat", "Garlic", "Onion", "Bengal Gram (Chana)", "Potato", "Soybean"],
    "Punjab": ["Wheat", "Paddy (Common)", "Potato", "Onion", "Tomato", "Mustard Seed"],
    "Andhra Pradesh": ["Tomato", "Green Chilli", "Paddy (Common)", "Onion", "Turmeric (Finger)", "Arhar (Tur/Red Gram)"],
    "West Bengal": ["Potato", "Paddy (Common)", "Onion", "Tomato", "Mustard Seed", "Green Chilli", "Garlic"],
    "Tamil Nadu": ["Tomato", "Onion", "Turmeric (Finger)", "Paddy (Common)", "Green Chilli", "Potato"],
    "Bihar": ["Potato", "Wheat", "Paddy (Common)", "Onion", "Tomato", "Mustard Seed"],
    "Telangana": ["Turmeric (Finger)", "Paddy (Common)", "Tomato", "Green Chilli", "Arhar (Tur/Red Gram)", "Soybean", "Onion"],
}

# Known regional shock windows for spike testing
SUPPLY_SHOCKS: List[Tuple[str, str, str, str, float]] = [
    ("Maharashtra", "Onion", "2024-09-12", "2024-10-08", 1.58),
    ("Karnataka", "Onion", "2024-09-18", "2024-10-10", 1.52),
    ("Uttar Pradesh", "Tomato", "2024-07-08", "2024-07-29", 1.82),
    ("Maharashtra", "Tomato", "2024-07-10", "2024-08-02", 1.75),
    ("Tamil Nadu", "Tomato", "2024-11-14", "2024-12-03", 1.66),
    ("Madhya Pradesh", "Garlic", "2024-12-04", "2024-12-26", 1.48),
    ("Rajasthan", "Garlic", "2025-01-05", "2025-01-24", 1.44),
    ("West Bengal", "Potato", "2024-11-20", "2024-12-14", 1.46),
    ("Andhra Pradesh", "Green Chilli", "2025-03-10", "2025-03-28", 1.52),
    ("Karnataka", "Arhar (Tur/Red Gram)", "2025-05-15", "2025-06-05", 1.38),
    ("Maharashtra", "Onion", "2025-08-22", "2025-09-15", 1.54),
    ("Gujarat", "Onion", "2025-09-02", "2025-09-24", 1.49),
    ("Karnataka", "Tomato", "2025-07-14", "2025-08-05", 1.78),
    ("Bihar", "Potato", "2025-12-02", "2025-12-22", 1.45),
    ("Telangana", "Turmeric (Finger)", "2026-02-10", "2026-03-01", 1.41),
    ("Tamil Nadu", "Turmeric (Finger)", "2026-02-14", "2026-03-04", 1.39),
    ("Uttar Pradesh", "Onion", "2026-07-18", "2026-08-08", 1.51),
    ("Punjab", "Tomato", "2026-07-22", "2026-08-10", 1.71),
    ("Madhya Pradesh", "Soybean", "2026-04-12", "2026-04-28", 1.33),
    ("Rajasthan", "Mustard Seed", "2026-01-14", "2026-02-02", 1.31),
]


def _build_shock_lookup(dates: pd.DatetimeIndex) -> Dict[Tuple[str, str], np.ndarray]:
    lookup: Dict[Tuple[str, str], np.ndarray] = {}
    for state, commodity, start_str, end_str, peak_mult in SUPPLY_SHOCKS:
        start_dt = pd.Timestamp(start_str)
        end_dt = pd.Timestamp(end_str)
        mask = (dates >= start_dt) & (dates <= end_dt)
        if not mask.any():
            continue
        arr = lookup.setdefault((state, commodity), np.ones(len(dates), dtype=float))
        idx = np.where(mask)[0]
        # smooth ramp up/down across shock window
        bell = np.sin(np.linspace(0.15 * math.pi, 0.85 * math.pi, len(idx)))
        arr[idx] *= 1.0 + (peak_mult - 1.0) * bell
    return lookup


def generate_raw_agmarknet_dataset(
    output_path: Path = RAW_CSV_PATH,
    start_date: str = "2024-01-01",
    end_date: str = "2026-09-30",
    seed: int = 202610,
) -> pd.DataFrame:
    ensure_directories()
    rng = np.random.default_rng(seed)

    # mandis generally close on Sundays
    all_days = pd.date_range(start=start_date, end=end_date, freq="D")
    trading_days = all_days[all_days.dayofweek != 6]
    spec_by_name = {s.canonical: s for s in COMMODITY_SPECS}
    shock_lookup = _build_shock_lookup(trading_days)

    day_of_year = trading_days.dayofyear.to_numpy()
    year_trend = 1.0 + 0.032 * ((trading_days.year.to_numpy() - 2024) + day_of_year / 365.0)

    rows: List[dict] = []

    for state, (state_abbr, markets, state_mult) in STATE_MARKETS.items():
        commodities = STATE_COMMODITIES[state]
        for comm_name in commodities:
            spec = spec_by_name[comm_name]
            phase_shift = (spec.peak_month - 1) * 30.4
            seasonal = 1.0 + spec.seasonal_amp * np.cos(2.0 * math.pi * (day_of_year - phase_shift) / 365.25)

            n_days = len(trading_days)
            ar = np.zeros(n_days, dtype=float)
            eps = rng.normal(0.0, spec.volatility_sigma * 0.45, size=n_days)
            for i in range(1, n_days):
                ar[i] = 0.84 * ar[i - 1] + eps[i]

            shock_curve = shock_lookup.get((state, comm_name), np.ones(n_days, dtype=float))
            state_series = spec.base_price_qtl * state_mult * year_trend * seasonal * np.exp(ar) * shock_curve

            for d_idx, dt in enumerate(trading_days):
                if rng.random() > 0.68:
                    continue
                n_mandis = 2 if (len(markets) >= 2 and rng.random() < 0.32) else 1
                chosen_indices = rng.choice(len(markets), size=n_mandis, replace=False)

                base_modal = state_series[d_idx]
                for m_idx in chosen_indices:
                    district, market = markets[int(m_idx)]
                    mandi_jitter = rng.normal(1.0, 0.025)
                    modal_qtl = max(250.0, round(base_modal * mandi_jitter, 2))
                    spread = rng.uniform(0.06, 0.14)
                    min_qtl = round(modal_qtl * (1.0 - spread * rng.uniform(0.7, 1.15)), 2)
                    max_qtl = round(modal_qtl * (1.0 + spread * rng.uniform(0.7, 1.15)), 2)
                    arrivals = round(
                        max(1.5, spec.avg_arrivals_tonnes * rng.lognormal(mean=0.0, sigma=0.45)),
                        2,
                    )

                    # inject realistic reporting noise (aliases, unit variants, missing/inverted prices, dupes)
                    state_val = state_abbr if rng.random() < 0.09 else state
                    comm_val = (
                        str(rng.choice(spec.aliases)) if rng.random() < 0.24 else spec.canonical
                    )
                    variety_val = str(rng.choice(spec.varieties))
                    grade_val = "FAQ" if rng.random() < 0.86 else "Medium"

                    u_roll = rng.random()
                    if u_roll < 0.055:
                        unit_val = "Rs/Kg"
                        scale = 0.01
                    elif u_roll < 0.085:
                        unit_val = "Rs/20Kg"
                        scale = 0.2
                    elif u_roll < 0.115:
                        unit_val = "Rs/Ton"
                        scale = 10.0
                    elif u_roll < 0.20:
                        unit_val = "INR/Qtl"
                        scale = 1.0
                    else:
                        unit_val = "Rs./Quintal"
                        scale = 1.0

                    min_raw = round(min_qtl * scale, 2)
                    max_raw = round(max_qtl * scale, 2)
                    modal_raw = round(modal_qtl * scale, 2)

                    if rng.random() < 0.022:
                        min_raw, max_raw = max_raw, min_raw

                    miss_roll = rng.random()
                    if miss_roll < 0.052:
                        modal_raw = np.nan
                    elif miss_roll < 0.066:
                        modal_raw = np.nan
                        min_raw = np.nan
                        max_raw = np.nan

                    if rng.random() < 0.006:
                        modal_raw = 0.0

                    row = {
                        "state_raw": state_val,
                        "district_raw": district,
                        "market_raw": market,
                        "commodity_raw": comm_val,
                        "variety_raw": variety_val,
                        "grade_raw": grade_val,
                        "arrival_date_raw": dt.strftime("%Y-%m-%d"),
                        "min_price_raw": min_raw,
                        "max_price_raw": max_raw,
                        "modal_price_raw": modal_raw,
                        "unit_raw": unit_val,
                        "arrivals_tonnes": arrivals,
                        "source_batch": f"agmarknet_{dt.strftime('%Y_%m')}",
                    }
                    rows.append(row)

                    if rng.random() < 0.015:
                        rows.append(dict(row))

    df = pd.DataFrame(rows)
    df.to_csv(output_path, index=False)
    return df
