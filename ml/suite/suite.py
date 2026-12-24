import pandas as pd
import numpy as np
from tensorflow import keras 
# type: ignore
import tensorflow
from joblib import dump
from numpy.lib.stride_tricks import sliding_window_view

window = 24
forecast_hs = 1

keras.utils.set_random_seed(42)
data = pd.read_parquet("ml/suite/merged-hour.parquet")


target_columns = [
    "temp_f", "wind_speed_ms", "pressure_hpa"
]
feature_columns = [
    "temp_f", "dewpoint_f", "humidity_pct", "pressure_hpa", "wind_speed_ms", "u", "v", "hour_sin", "hour_cos", "doy_sin", "doy_cos"
]

# windows
windows = []
for station_id, df in data.groupby("station_id"):
    df = df.set_index("target_time").sort_index()
    df = df[~df.index.duplicated()].asfreq("1h")

    feature_val = df[feature_columns].to_numpy(np.float32)
    target_val = df[target_columns].to_numpy(np.float32)
    total_hours = len(df)
    if total_hours < window + forecast_hs:
        continue

    n_windows = total_hours - window - forecast_hs + 1
    input_window = sliding_window_view(feature_val, window, axis=0).transpose(0, 2, 1)[:n_windows]
    first_target = window + forecast_hs - 1
    window_target = target_val[first_target:]
    window_target_times = df.index[first_target:]

    no_nan = (~np.isnan(input_window).any(axis=(1, 2))) & (~np.isnan(window_target).any(axis=1))
    windows.append((input_window[no_nan], window_target[no_nan], np.full(no_nan.sum(), station_id)))

X = np.concatenate