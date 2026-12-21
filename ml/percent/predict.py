# I aploguise for some of these comments, they get goofy when i need sleep

import os
from datetime import datetime
import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow import keras  # type: ignore
from joblib import dump
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.metrics import mean_absolute_error


keras.utils.set_random_seed(42)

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

station_windows = [] # make 24 hrs windows or wtv i set it to for each station
for station_id, station_df in merged_hourly_df.groupby("station_id"):
    station_df = station_df.set_index("target_time").sort_index()
    station_df = station_df[~station_df.index.duplicated()].asfreq("1h")

    feature_values = station_df[feature_columns].to_numpy(np.float32)
    target_values = station_df[target_columns].to_numpy(np.float32)
    total_hours = len(station_df)
    if total_hours < WINDOW + forecast_horizon_hours:
        continue

    n_windows = total_hours - WINDOW - forecast_horizon_hours + 1
    input_windows = sliding_window_view(feature_values, WINDOW, axis=0).transpose(0, 2, 1)[:n_windows]
    first_target = WINDOW + forecast_horizon_hours - 1
    window_targets = target_values[first_target:]
    window_target_times = station_df.index[first_target:]

    no_nan = (~np.isnan(input_windows).any(axis=(1, 2))) & (~np.isnan(window_targets).any(axis=1))
    station_windows.append((input_windows[no_nan], window_targets[no_nan], window_target_times[no_nan], np.full(no_nan.sum(), station_id)))

X = np.concatenate([w[0] for w in station_windows]) 
Y = np.concatenate([w[1] for w in station_windows])
Y_times = pd.DatetimeIndex(np.concatenate([w[2] for w in station_windows]))
all_station_ids = np.concatenate([w[3] for w in station_windows])

print("windows per station:", pd.Series(all_station_ids).value_counts().to_dict())



# model shi-stuff

# split the data
# 70 15 15
train_end, valid_end = Y_times.quantile([0.70, 0.85])
is_train = Y_times < train_end
is_validation = (Y_times >= train_end) & (Y_times < valid_end)
is_test = Y_times >= valid_end

# Scale the training data cuz i said so
input_mean = X[is_train].mean(axis=(0, 1))
input_std = X[is_train].std(axis=(0, 1)) + 1e-6

target_mean = Y[is_train].mean(axis=0)
target_std = Y[is_train].std(axis=0) + 1e-6

X_scaled = ((X - input_mean) / input_std).astype(np.float32)
Y_scaled = ((Y - target_mean) / input_std).astype(np.float32)

#yay anothe rfile or smth
dump(
    {
        "input_mean": input_mean, "input_std": input_std, "target_mean": target_mean, "target_std": target_std,
        "feature_columns": feature_columns, "target_columns": target_columns, "quantile_levels": quantile_levels
    }, "ml/percent/scalers.joblib")

# pinall loss for quatiles lstm model :(
def pinball_loss(y_true, y_pred):
    error = keras.ops.expand_dims(y_true, -1) - y_pred
    return keras.ops.mean(keras.ops.maximum(quantile_levels * error, (quantile_levels - 1) * error))

### MODELLLK

n_targets, n_quantiles = len(target_columns), len(quantile_levels)

inputs = keras.Input(shape=(WINDOW, len(feature_columns)))
x = keras.layers.LSTM(64, return_sequences=True, dropout=0.2)(inputs)
x = keras.layers.LSTM(64, dropout=0.2)(x)
x = keras.layers.Dense(n_targets * n_quantiles)(x)
outputs = keras.layers.Reshape((n_targets, n_quantiles))(x)

model = keras.Model(inputs, outputs)
model.compile(optimizer=keras.optimizers.Adam(1e-3), loss=pinball_loss)
model.summary()