"""Shared settings for the NWP post-processing study."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
RAW = ROOT / "data" / "raw"          # gitignored downloads
PROCESSED = ROOT / "data"            # tracked compact datasets
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
MODELS_DIR = REPO / "backend" / "nwp_models"

TZ = "Asia/Kolkata"
NWP_MODELS = ["gfs_seamless", "ecmwf_ifs025", "icon_seamless"]
LEADS = range(1, 7)  # ICON's archive has no complete day-7 forecasts, so the 3-model study stops at day 6
FORECAST_START = "2025-01-01"
CLIM_YEARS = (1991, 2020)
VARS = ["tmax", "tmin", "precip"]
QUANTILES = [round(0.05 * i, 2) for i in range(1, 20)]  # 0.05 .. 0.95

# Event thresholds: IMD rainfall categories; heat thresholds from data/palakkad_crop_stress_thresholds.csv
EVENTS = {
    "heavy_rain_64": ("precip", ">=", 64.5),
    "rain_35": ("precip", ">=", 35.5),
    "heat_35": ("tmax", ">=", 35.0),
    "heat_36": ("tmax", ">=", 36.0),
    "dry_day": ("precip", "<", 1.0),
}


def locations() -> pd.DataFrame:
    df = pd.read_csv(REPO / "data" / "palakkad_taluk_crop_map.csv")
    return df.rename(columns={"taluk_name": "location"})[["location", "latitude", "longitude", "agro_zone"]]
