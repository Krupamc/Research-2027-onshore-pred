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
from pathlib import Path
import sys

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent 
    DATA_DIR = Path(sys._MEIPASS)                   
else:
    BASE_DIR = Path(__file__).resolve().parent
    DATA_DIR = BASE_DIR


keras.utils.set_random_seed(42)

# dtatatat
merged_hourly_df = pd.read_parquet(BASE_DIR / "merged-hour.parquet")

WINDOW = 60
forecast_hs = 1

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
    if total_hours < WINDOW + forecast_hs:
        continue

    n_windows = total_hours - WINDOW - forecast_hs + 1
    input_windows = sliding_window_view(feature_values, WINDOW, axis=0).transpose(0, 2, 1)[:n_windows]
    first_target = WINDOW + forecast_hs - 1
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
train_end, valid_end = pd.Series(Y_times).quantile([0.70, 0.85])
is_train = Y_times < train_end
is_validation = (Y_times >= train_end) & (Y_times < valid_end)
is_test = Y_times >= valid_end

# Scale the training data cuz i said so
input_mean = X[is_train].mean(axis=(0, 1))
input_std = X[is_train].std(axis=(0, 1)) + 1e-6

target_mean = Y[is_train].mean(axis=0)
target_std = Y[is_train].std(axis=0) + 1e-6

X_scaled = ((X - input_mean) / input_std).astype(np.float32)
Y_scaled = ((Y - target_mean) / target_std).astype(np.float32)

#yay anothe rfile or smth
dump(
    {
        "input_mean": input_mean, "input_std": input_std, "target_mean": target_mean, "target_std": target_std,
        "feature_columns": feature_columns, "target_columns": target_columns, "quantile_levels": quantile_levels
    }, BASE_DIR / "scalers.joblib")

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

# Saces and stops when it is the best
history = model.fit(
    X_scaled[is_train], Y_scaled[is_train],
    validation_data=(X_scaled[is_validation], Y_scaled[is_validation]),
    epochs=60, batch_size=256,
    callbacks=[
        keras.callbacks.EarlyStopping(monitor="val_loss", patience=6, restore_best_weights=True),
        keras.callbacks.ModelCheckpoint(str(BASE_DIR / "quantile_lstm.keras"), save_best_only=True),
    ],
)

# predict!!!!!!
test_predicted_quantiles = model.predict(X_scaled[is_test], batch_size=1024)
test_predicted_quantiles = test_predicted_quantiles * target_std[None, :, None] + target_mean[None, :, None]
test_predicted_quantiles = np.sort(test_predicted_quantiles, axis=-1) 
test_observed = Y[is_test]


test_results_df = pd.DataFrame({"station_id": all_station_ids[is_test], "target_time": Y_times[is_test]})

# Predict each variable
for target_idx, target_name in enumerate(target_columns):
    test_results_df[f"{target_name}_observed"] = test_observed[:, target_idx]
    test_results_df[f"{target_name}_pred_median"] = test_predicted_quantiles[:, target_idx, idx_median]
    test_results_df[f"{target_name}_pred_q05"] = test_predicted_quantiles[:, target_idx, idx_q05]
    test_results_df[f"{target_name}_pred_q25"] = test_predicted_quantiles[:, target_idx, idx_q25]
    test_results_df[f"{target_name}_pred_q75"] = test_predicted_quantiles[:, target_idx, idx_q75]
    test_results_df[f"{target_name}_pred_q95"] = test_predicted_quantiles[:, target_idx, idx_q95]

nws_columns = merged_hourly_df[["station_id", "target_time", "nbs_temp_f", "gfs_temp_f", "nbs_wind_speed_ms", "gfs_wind_speed_ms"]]
test_results_df = test_results_df.merge(nws_columns, on=["station_id", "target_time"], how="left")

# Evaluteate and resaults 
for target, name in enumerate(target_columns):
    observed = test_observed[:, target]
    predicted = test_predicted_quantiles[:, target]
    median_mae= mean_absolute_error(observed, predicted[:, idx_median]) #i luv mae

    # crps is used to see how well a probailistc forecasts maches a single observed value
    crps_approx = 2 * np.maximum(quantile_levels * (observed[:, None] - predicted), (quantile_levels - 1) * (observed[:, None] - predicted)).mean()
    coverage_90 = ((observed >= predicted[:, idx_q05]) & (observed <= predicted[:, idx_q95])).mean()
    coverage_50 = ((observed >= predicted[:, idx_q25]) & (observed <= predicted[:, idx_q75])).mean()
    print(f"{target}: median MAE: {median_mae:.3f}  CRPS: ~{crps_approx:.3f}")
    print(f"90% coverage={coverage_90:.2f}  50% coverage={coverage_50:.2f}")

same_rows = test_results_df.dropna(subset=["nbs_temp_f", "gfs_temp_f"])
print("rows compared:", len(same_rows))
print("LSTM median MAE (F):", mean_absolute_error(same_rows["temp_f_observed"], same_rows["temp_f_pred_median"]))
print("NBS MAE (F):", mean_absolute_error(same_rows["temp_f_observed"], same_rows["nbs_temp_f"]))
print("GFS MAE (F):", mean_absolute_error(same_rows["temp_f_observed"], same_rows["gfs_temp_f"]))

test_results_df.to_parquet(BASE_DIR / "test_predictions.parquet", index=False)