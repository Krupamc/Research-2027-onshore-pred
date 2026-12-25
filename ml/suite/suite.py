import pandas as pd
import numpy as np
from tensorflow import keras 
# type: ignore
import tensorflow
from joblib import dump
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.linear_model import LinearRegression

window = 24
forecast_hs = 1

keras.utils.set_random_seed(42)
data = pd.read_parquet("ml/suite/merged-hour.parquet")

# predictw
target_columns = [
    "temp_f", "wind_speed_ms", "pressure_hpa"
]
# variables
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
    windows.append((input_window[no_nan], window_target[no_nan], window_target_times[no_nan], np.full(no_nan.sum(), station_id)))

X = np.concatenate([w[0] for w in windows])
Y = np.concatenate([w[1] for w in windows])
Y_times = pd.DatetimeIndex(np.concatenate([w[2] for w in windows]))
station_ids = np.concatenate([w[3] for w in windows])
print("Windows per Stations:", pd.Series(station_ids).value_counts().to_dict())


# Split for training testing and validation.
train_end, valid_end = pd.Series(Y_times).quantile([0.70, 0.85])
is_train = Y_times < train_end
is_validation = (Y_times >= train_end) & (Y_times < valid_end)
is_test = Y_times >= valid_end

# scale training data
input_mean = X[is_train].mean(axis=(0, 1))
input_std = X[is_train].std(axis=(0, 1)) + 1e-6

target_mean = Y[is_train].mean(axis=0)
target_std = Y[is_train].std(axis=(0, 1))
X_scaled = ((X - input_mean) / input_std).astype(np.float32)
Y_scaled = ((Y - target_mean / target_std)).astype(np.float32)

dump(
    {"input_mean": input_mean, "input_std": input_std, "target_mean": target_mean, "feature_columns": feature_columns, "target_columns": target_columns},
    "ml/suite/scaler.joblib"
)

# linear regression
lr = LinearRegression()
lr.fit(X, Y)
lr_pred = lr.predict(X)


inputs = keras.Input(shape=(window, len(feature_columns)))
x = keras.layers.LSTM(64, return_sequences=True, dropout=0.2)
x = keras.layers.LSTM()