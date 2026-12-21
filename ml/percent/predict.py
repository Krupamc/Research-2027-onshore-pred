from tensorflow import keras # type: ignore
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error
from datetime import datetime
from joblib import dump
import os
import pandas as pd
import numpy as np

# dtatatat
merged_hourly_df = pd.read_parquet("ml/percent/merged-hour.parquet")

WINDOW = 24
forecast_horizon_hours = 1

target_columns = [
    "temp_f", "wind_speed_ms", "pressure_hpa"]
feature_columns = [
    "temp_f", "dewpoint_f", "humidity_pct", "pressure_hpa", "wind_speed_ms", "u", "v", "hour_sin", "hour_cos", "doy_sin", "doy_cos"
]

quantile_levels = np.array([0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95], dtype=np.float32)
idx_q05, idx_q25, idx_median, idx_q75, idx_q95 = 0, 2, 3, 4, 6
