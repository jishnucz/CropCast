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
FORECAST_START = "2024-03-01"  # first day the previous-runs archive has all three models (ECMWF IFS 0.25 starts Feb/Mar 2024)

# Target for the DEPLOYED rain model: IMD 0.25 deg gauge-gridded rain, not ERA5. Against the Palakkad gauge, ERA5 daily
# rain correlates r=0.38 (IMD gridded: 0.79), and IMD-trained QRNN/LightGBM beat ERA5-trained ones (research.rain_truth,
# DM p=0.03 / 0.005). IMD publishes a year late, so the rain model trains on data up to last December. None = ERA5.
RAIN_TARGET = "imd_precip"
# Gauges, IMD gridded rain and IMD's district forecasts all report 24 h to 08:30 IST. With "0830" the deployed rain
# model uses NWP rain summed over that same window (fetch.fetch_rain0830) instead of the 00-24 IST calendar day.
RAIN_WINDOW = "0830"

# Real surface observations: IMD synoptic stations (FM-12 SYNOP) archived by NOAA ISD, keyed by the study location they
# verify. Only stations within ~5 km of a location are used; NOAA's India feed currently ends 2025-08-24.
STATIONS = {"Palakkad": "43335099999",    # WMO 43335 Palakkad, 1.4 km from the Palakkad location
            "Thrissur": "43357099999",    # WMO 43357 Thrissur (the location is placed at the station)
            "Coimbatore": "43321099999"}  # WMO 43321 Coimbatore/Peelamedu, east of the Palakkad Gap

# Verification locations outside Palakkad district, each at an IMD synoptic station: they add independent station
# truth in three climates (Kerala midland, the Palakkad Gap, the Tamil Nadu rain shadow) and more training data.
EXTRA_LOCATIONS = [
    {"location": "Thrissur", "latitude": 10.517, "longitude": 76.217, "agro_zone": "Thrissur (verification station)"},
    {"location": "Coimbatore", "latitude": 11.031, "longitude": 77.044, "agro_zone": "Coimbatore (verification station)"},
]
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
    df = df.rename(columns={"taluk_name": "location"})[["location", "latitude", "longitude", "agro_zone"]]
    return pd.concat([df, pd.DataFrame(EXTRA_LOCATIONS)], ignore_index=True)
