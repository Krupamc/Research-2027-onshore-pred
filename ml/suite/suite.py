import pandas as pd
import numpy as np
from tensorflow import keras # type: ignore
from pathlib import Path
from joblib import dump
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.multioutput import MultiOutputRegressor
from sklearn.metrics import mean_absolute_error

BASE_DIR = Path(__file__).resolve().parent()
out_dir = BASE_DIR / "outputs"

window = 24
forecast_hs = 6  # hours ahead; must match lead_min in the cleaning script
keras.utils.set_random_seed(42)
data = pd.read_parquet(BASE_DIR / "merged-hour.parquet")

# predictw
target_columns = [
    "temp_f", "wind_speed_ms", "pressure_hpa"
]
# variables
feature_columns = [
    "temp_f", "dewpoint_f", "humidity_pct", "pressure_hpa", "wind_speed_ms", "u", "v", "hour_sin", "hour_cos", "doy_sin", "doy_cos"
]
target_features_idx = [feature_columns.index(c) for c in target_columns]

nws_map = {
    "nbs_temp_f": "temp_f", "nbs_dewpoint_f": "dewpoint_f", "nbs_wind_speed_ms": "wind_speed_ms", "nbs_u": "u", "nbs_v": "v",
}
nws_flags = ["nbs_has", "gfs_has"]
nws_cols = list(nws_map) + nws_flags
nws_idx = {c: i for i, c in enumerate(nws_cols)}

# windows
windows = []
for station_id, df in data.groupby("station_id"):
    df = df.set_index("target_time").sort_index()
    df = df[~df.index.duplicated()].asfreq("1h")

    n_windows = len(df) - window - forecast_hs + 1
    if n_windows <= 0:
        continue

    feature_val = df[feature_columns].to_numpy(np.float32)
    target_val = df[target_columns].to_numpy(np.float32)
    nws_val = df[nws_cols].to_numpy(np.float32)

    input_window = sliding_window_view(feature_val, window, axis=0).transpose(0, 2, 1)[:n_windows]
    first_target = window + forecast_hs - 1
    window_target = target_val[first_target:]
    window_nws = nws_val[first_target:]
    window_target_times = df.index[first_target:]

    no_nan = (~np.isnan(input_window).any(axis=(1, 2))) & (~np.isnan(window_target).any(axis=1))
    windows.append((input_window[no_nan], window_target[no_nan], window_target_times[no_nan], np.full(no_nan.sum(), station_id), window_nws[no_nan]))

X = np.concatenate([w[0] for w in windows])
Y = np.concatenate([w[1] for w in windows])
Y_times = pd.DatetimeIndex(np.concatenate([w[2] for w in windows]))
station_ids = np.concatenate([w[3] for w in windows])
nws_raw = np.concatenate([w[4] for w in windows])
print("Windows per Stations:", pd.Series(station_ids).value_counts().to_dict())

# attach nws variables
N = nws_raw.copy()
for j, obs_col in enumerate(nws_map.values())

# Split for training testing and validation.
train_end, valid_end = pd.Series(Y_times).quantile([0.70, 0.85])
is_train = Y_times < train_end
is_validation = (Y_times >= train_end) & (Y_times < valid_end)
is_test = Y_times >= valid_end

# scale training data
input_mean = X[is_train].mean(axis=(0, 1))
input_std = X[is_train].std(axis=(0, 1)) + 1e-6
target_mean = Y[is_train].mean(axis=0)
target_std = Y[is_train].std(axis=0) + 1e-6

X_scaled = ((X - input_mean) / input_std).astype(np.float32)
Y_scaled = ((Y - target_mean) / target_std).astype(np.float32)
X_flat = X_scaled.reshape(len(X_scaled), -1)

dump({"input_mean": input_mean, "input_std": input_std, "target_mean": target_mean, "target_std": target_std,
      "feature_columns": feature_columns, "target_columns": target_columns},
      "ml/suite/outputs/scaler.joblib")

test_observed = Y[is_test]
predictions = {}

# Naive persistance
X_test_raw = X[is_test]
predictions["naive_last_hour"] = X_test_raw[:, -1, target_features_idx]
predictions["naive_same_hour_yesturday"] = X_test_raw[:, 0, target_features_idx]
predictions["naive_24_mean"] = X_test_raw[:, :, target_features_idx].mean(axis=1)

# scikit
sk_models = {
    "linear_regression": LinearRegression(),
    "ridge": Ridge(alpha=10.0),
    "random_forest": RandomForestRegressor(n_estimators=100, min_samples_leaf=5, max_features=0.3, n_jobs=-1, random_state=42),
    "hist_gradient_boosting": MultiOutputRegressor(HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=42)),
}

# Train and test all sci models
for name, model in sk_models.items():
    model.fit(X_flat[is_train], Y_scaled[is_train])
    predictions[name] = model.predict(X_flat[is_test]) * target_std + target_mean
    dump(model, f"ml/suite/outputs/{name}.joblib")
    print("Trained:", name)

# lstm, gru. lwk can add any models i want
ml_models = {"lstm": keras.layers.LSTM, "gru": keras.layers.GRU}

for name, layer in ml_models.items():
    inputs = keras.Input(shape=(window, len(feature_columns)))
    x = layer(64, return_sequences=True, dropout=0.2)(inputs)
    x = layer(64, dropout=0.2)(x)
    outputs = keras.layers.Dense(len(target_columns))(x)

    #Train
    model = keras.Model(inputs, outputs)
    model.compile(optimizer=keras.optimizers.Adam(1e-3), loss="mae")

    model.fit(X_scaled[is_train], Y_scaled[is_train], validation_data=(X_scaled[is_validation], Y_scaled[is_validation]),
              epochs=60, batch_size=256, callbacks=[keras.callbacks.EarlyStopping(monitor="val_loss", patience=6, restore_best_weights=True)])

    model.save(f"ml/suite/outputs/{name}.keras")
    predictions[name] = model.predict(X_scaled[is_test], batch_size=1024) * target_std + target_mean

mae_table = pd.DataFrame(
    {name: [mean_absolute_error(test_observed[:, i], pred[:, i]) for i in range(len(target_columns))] for name, pred in predictions.items()},
    index=target_columns).T

learn_table = 1 - mae_table / mae_table.loc["naive_last_hour"]
print("\nMAE on test set")
print(mae_table.round(3).sort_values("temp_f"))
print("Learned vs naive (last hour)")
print(learn_table.round(3).sort_values("temp_f", ascending=False))

# nws stuffff
test_frame = pd.DataFrame({"station_id": station_ids[is_test], "target_time": Y_times[is_test]})
nws = data[["station_id", "target_time", "nbs_temp_f", "gfs_temp_f"]].drop_duplicates(["station_id", "target_time"])
test_frame = test_frame.merge(nws, on=["station_id", "target_time"], how="left")
has_nws = (test_frame["nbs_temp_f"].notna() & test_frame["gfs_temp_f"].notna()).to_numpy()
print("\nhours with NBS and GFS:", int(has_nws.sum()))

if has_nws.sum() > 0:
    temp_observed = test_observed[has_nws, 0]
    nws_mae = {name: mean_absolute_error(temp_observed, pred[has_nws, 0]) for name, pred in predictions.items()}
    nws_mae["NBS"] = mean_absolute_error(temp_observed, test_frame.loc[has_nws, "nbs_temp_f"])
    nws_mae["GFS"] = mean_absolute_error(temp_observed, test_frame.loc[has_nws, "gfs_temp_f"])
    print("temp_f MAE on NWS hours:")
    print(pd.Series(nws_mae).sort_values().round(3))
