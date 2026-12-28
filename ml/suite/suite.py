import pandas as pd
import numpy as np
from tensorflow import keras # type: ignore
from pathlib import Path
from sklearn.base import clone
from joblib import dump
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.multioutput import MultiOutputRegressor
from sklearn.metrics import mean_absolute_error
import json

BASE_DIR = Path(__file__).resolve().parent
out_dir = BASE_DIR / "outputs"
out_dir.mkdir(parents=True, exist_ok=True)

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
    "nbs_temp_f": "temp_f", "nbs_dewpoint_f": "dewpoint_f", "nbs_wind_speed_ms": "wind_speed_ms",
    "nbs_u": "u", "nbs_v": "v",
    "gfs_temp_f": "temp_f", "gfs_dewpoint_f": "dewpoint_f", "gfs_wind_speed_ms": "wind_speed_ms",
    "gfs_u": "u", "gfs_v": "v",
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
for j, obs_col in enumerate(nws_map.values()):
    last_obs = X[:, -1, feature_columns.index(obs_col)]
    N[:, j] = np.where(np.isnan(N[:, j]), last_obs, N[:, j])
N[:, len(nws_map):] = np.nan_to_num(N[:, len(nws_map):])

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
nws_mean = N[is_train].mean(axis=0)
nws_std = N[is_train].std(axis=0) + 1e-6

X_scaled = ((X - input_mean) / input_std).astype(np.float32)
Y_scaled = ((Y - target_mean) / target_std).astype(np.float32)
X_flat = X_scaled.reshape(len(X_scaled), -1)
N_scaled = ((N - nws_mean) / nws_std).astype(np.float32)

dump({"input_mean": input_mean, "input_std": input_std, "target_mean": target_mean, "target_std": target_std,
      "feature_columns": feature_columns, "target_columns": target_columns, "nws_mean": nws_mean, "nws_std": nws_std, "nws_cols": nws_cols},
      out_dir / "scaler.joblib")

test_observed = Y[is_test]
predictions = {}
val_predictions = {}

# Naive persistance
X_test_raw = X[is_test]
yday_idx = window - 24 + forecast_hs - 1
predictions["naive_last_hour"] = X_test_raw[:, -1, target_features_idx]
predictions["naive_same_hour_yesturday"] = X_test_raw[:, yday_idx, target_features_idx]
predictions["naive_24_mean"] = X_test_raw[:, :, target_features_idx].mean(axis=1)

# scikit
sk_models = {
    "linear_regression": LinearRegression(),
    "ridge": Ridge(alpha=10.0),
    "random_forest": RandomForestRegressor(n_estimators=100, min_samples_leaf=5, max_features=0.3, n_jobs=-1, random_state=42),
    "hist_gradient_boosting": MultiOutputRegressor(HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=42)),
}
# lstm, gru. lwk can add any models i want
rnn_layers = {"lstm": keras.layers.LSTM, "gru": keras.layers.GRU}

# Train and test all sci models
for use_nws in (True, False):
    tag = "_nws" if use_nws else ""
    X_in = np.hstack([X_flat, N_scaled]) if use_nws else X_flat

    # sk models
    for name, base_model in sk_models.items():
        model = clone(base_model)
        model.fit(X_in[is_train], Y_scaled[is_train])
        predictions[name + tag] = model.predict(X_in[is_test])* target_std + target_mean
        # Validation pred
        val_predictions[name + tag] = model.predict(X_in[is_validation]) * target_std + target_mean
        dump(model, out_dir / f"{name}{tag}.joblib")
        print(f"Trained: {name + tag}")

    for name, layer in rnn_layers.items():
        seq_in = keras.Input(shape=(window, len(feature_columns))) 
        x = layer(64, return_sequences=True, dropout=0.2)(seq_in)
        x = layer(64, dropout=0.2)(x)
        model_inputs = [seq_in]
        data_in = [X_scaled]
        if use_nws:
            nws_in = keras.Input(shape=(N_scaled.shape[1],))
            x = keras.layers.Concatenate()([x, nws_in])
            x = keras.layers.Dense(32, activation="relu")(x)
            model_inputs.append(nws_in)
            data_in.append(N_scaled)
        outputs = keras.layers.Dense(len(target_columns))(x)

        # actual running of model
        model = keras.Model(model_inputs, outputs)
        model.compile(optimizer=keras.optimizers.Adam(1e-3), loss="mae")
        model.fit([i[is_train] for i in data_in], Y_scaled[is_train],
                  validation_data=([i[is_validation] for i in data_in], Y_scaled[is_validation]), 
                  epochs=60, batch_size=256, callbacks=[keras.callbacks.EarlyStopping(monitor="val_loss", patience=6, restore_best_weights=True)] )

        model.save(out_dir / f"{name}{tag}.keras")
        predictions[name + tag] = model.predict([i[is_test] for i in data_in], batch_size=1024) * target_std + target_mean
        # Validiation Predicitions
        val_predictions[name +tag] = model.predict([i[is_validation] for i in data_in], batch_size=1024) * target_std + target_mean
        print(f"Trained: {name + tag}")

# Test MAE
mae_table = pd.DataFrame(
    {name: [mean_absolute_error(test_observed[:, i], pred[:, i]) for i in range(len(target_columns))]for name, pred in predictions.items()},
    index=target_columns).T
learn_table = 1 - mae_table / mae_table.loc["naive_last_hour"]

print("\nMAE on test set")
print(mae_table.round(3).sort_values("temp_f"))

print("\nLearned vs naive (last hour)")
print(learn_table.round(3).sort_values("temp_f", ascending=False))

nws_effect = pd.DataFrame({b: mae_table.loc[b + "_nws"] - mae_table.loc[b] for b in list(sk_models) + list(rnn_layers)}).T
print("MAE change from NWS inputs")
print(nws_effect.round(3))

# choose best model from validation, report test
observed_val = Y[is_validation]
val_mae = pd.DataFrame(
    {name: [mean_absolute_error(observed_val[:, i], pred[:, i]) for i in range(len(target_columns))] for name, pred in val_predictions.items()},
    index=target_columns).T

naive_val = X[is_validation][:, -1, target_features_idx]
naive_val_mae = pd.Series([mean_absolute_error(observed_val[:, i], naive_val[:, i]) for i in range(len(target_columns))], index=target_columns)

best_rows = []
for t in target_columns:
    best = val_mae[t].idxmin()
    ext = ".keras" if best.replace("_nws", "") in rnn_layers else ".joblib"
    best_rows.append({
        "target": t, "best_model": best, "model_file": f"outputs/{best}{ext}",
        "val_mae": float(val_mae.loc[best, t]), "test_mae": float(mae_table.loc[best, t]),
        "naive_test_mae": float(mae_table.loc["naive_last_hour", t]),
        "skill_vs_naive": float(learn_table.loc[best, t])
    })
best_table = pd.DataFrame(best_rows)

# One best model all targets
overall_best = (val_mae / naive_val_mae).mean(axis=1).idxmin()
print("\nBest model per target (validation)")
print(best_table.round(3).to_string(index=False))
print("Best single model for all targets: ", overall_best)

# compare to nws
nws_test = nws_raw[is_test]
has_nws = (nws_test[:, nws_idx["nbs_has"]] == 1) & (nws_test[:, nws_idx["gfs_has"]] == 1)
print("\nTest hours w/ NBS/GFS", int(has_nws.sum()))

nws_tables = {}
if has_nws.sum() > 0:
    nws_pairs = {"temp_f": ("nbs_temp_f", "gfs_temp_f"), "wind_speed_ms": ("nbs_wind_speed_ms", "gfs_wind_speed_ms")}

    for target, (nbs_col, gfs_col) in nws_pairs.items():
        ti = target_columns.index(target)
        obs = test_observed[has_nws, ti]
        result = {name: mean_absolute_error(obs, pred[has_nws, ti]) for name, pred in predictions.items()}
        result["NBS"] = mean_absolute_error(obs, nws_test[has_nws, nws_idx[nbs_col]])
        result["GFS"] = mean_absolute_error(obs, nws_test[has_nws, nws_idx[gfs_col]])
        nws_tables[target] = pd.Series(result, name="mae").sort_values()
        print(f"\n{target} MAE on NWS hours:")
        print(pd.Series(result).sort_values().round(3))

mae_table.round(4).to_csv(out_dir / "mae_test.csv")
learn_table.round(4).to_csv(out_dir / "skill_vs_naive_test.csv")
val_mae.round(4).to_csv(out_dir / "mae_validation.csv")
nws_effect.round(4).to_csv(out_dir / "nws_input_effect.csv")
best_table.round(4).to_csv(out_dir / "best_models.csv", index=False)

# each nws model
for target, series in nws_tables.items():
    series.round(4).to_csv(out_dir / f"mae_on_nws_hours_{target}.csv", header=True)

with open(out_dir / "best_models.json", "w") as f:
    json.dump({"per_target": best_rows, "overall_best": overall_best,
               "window": window, "forecast_hs": forecast_hs,
               "split": {"train_end": str(train_end), "valid_end": str(valid_end)}}, f, indent=2)

# every test prediction
pred_frame = pd.DataFrame({"station_id": station_ids[is_test], "target_time": Y_times[is_test], 
                           "nbs_temp_f": nws_test[:, nws_idx["nbs_temp_f"]], "gfs_temp_f": nws_test[:, nws_idx["gfs_temp_f"]]})
cols = {}
for i, t in enumerate(target_columns):
    cols[f"observed__{t}"] = test_observed[:, i]
    for name, pred in predictions.items():
        cols[f"{name}__{t}"] = pred[:, i]
pred_frame = pd.concat([pred_frame, pd.DataFrame(cols)], axis=1)
pred_frame.to_parquet(out_dir / "test_predictions.parquet", index=False)
print("\nSaved tables and predictions to", out_dir)