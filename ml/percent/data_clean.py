# Clean data then predict
import pandas as pd
from datetime import datetime 
import numpy as np
from pathlib import Path

# indexs to labels and degres
compass = {d: i * 22.5 for i , d in enumerate(["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"])}

# forecast lead windows hrs
lead_min = 2
lead_max = 9
avail_delay_h = 1# runs cannot be used until a hr after runtime
min_obs_per_hour = 2

wu_num = ["temp_c", "dewpoint_c", "humidity_pct", "wind_from_deg", "wind_speed_ms",
          "wind_gust_ms", "pressure_hpa", "precip_rate_mm_h", "precip_accum_mm",
          "uv_index", "solar_w_m2"]

def clean_wu(path, sid):
    df = pd.read_csv(path)
    df["station_id"] = df["station_id"].fillna(sid)

    df[wu_num] = df[wu_num].apply(pd.to_numeric, errors="coerce")

    # c to f
    df["temp_f"] = df["temp_c"] * 9/5 + 32
    df["dewpoint_f"] = df["dewpoint_c"] * 9/5 + 32
    
    # fill missing degrees from compass text
    raw = df["wind_direction_raw"].astype(str).str.strip().str.upper().map(compass)
    df["wind_from_deg"] = df["wind_from_deg"].fillna(raw)

    # Convert to utc
    parts = []
    for tz, g in df.groupby("station_timezone"):
        time = pd.to_datetime(g["observed_at_local"], errors="coerce")
        time = time.dt.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward")
        parts.append(g.assign(ts=time.dt.tz_convert("UTC")))
    df = (pd.concat(parts).dropna(subset=["ts"]).sort_values("ts").drop_duplicates("ts").set_index("ts"))

    df["wind_speed_ms"] = df["wind_speed_ms"] * 0.44704
    df["wind_gust_ms"] = df["wind_gust_ms"] * 0.44704

    # Make wind into vectors (sine, cos, etc)
    rad = np.deg2rad(df["wind_from_deg"])
    df["u"] = -df["wind_speed_ms"] * np.sin(rad)
    df["v"] = -df["wind_speed_ms"] * np.cos(rad)

    # acc per interval
    acc = df["precip_accum_mm"]
    d = acc.diff()
    d = d.where(d >= 0, acc)    
    df["precip_mm"] = d

    r = df.resample("1h")
    h = pd.DataFrame({
        "temp_f": r["temp_f"].mean(),
        "dewpoint_f": r["dewpoint_f"].mean(),
        "humidity_pct": r["humidity_pct"].mean(),
        "pressure_hpa": r["pressure_hpa"].mean(),
        "wind_speed_ms": r["wind_speed_ms"].mean(),
        "wind_gust_ms": r["wind_gust_ms"].max(),
        "u": r["u"].mean(),
        "v": r["v"].mean(),
        "precip_mm": r["precip_mm"].sum(min_count=1),
        "solar_w_m2": r["solar_w_m2"].mean(),
        "n_obs": r["temp_f"].count(),
    })
    
    h["wind_dir_deg"] = np.rad2deg(np.arctan2(-h["u"], -h["v"])) % 360
    thin = h["n_obs"] < min_obs_per_hour
    h.loc[thin, h.columns.difference(["n_obs"])] = np.nan
    h["station_id"] = sid
    h.index.name = "target_time"
    return h.reset_index()


wu_files = {
    "KNJOCEAN178": "ml/percent/wu_data/KNJOCEAN178_scraped_data.csv", 
    "KNJSEASI44": "ml/percent/wu_data/KNJSEASI44_scraped_data.csv", 
    "KNJTOMSR270": "ml/percent/wu_data/KNJTOMSR270_scraped_data.csv"
}

wu = pd.concat([clean_wu(p, s) for s, p in wu_files.items()], ignore_index=True)

def clean_mos(path, tag, lead_min=2, lead_max=9):
    m = pd.read_csv(path)
    # convetr time to utc
    for c in ("runtime", "ftime"):
        m[c] = pd.to_datetime(m[c], utc=True, errors="coerce")
    m = m.dropna(subset=["runtime", "ftime"])
    keep = [c for c in ["tmp","dpt","wdr","wsp","gst","cld","sky"] if c in m]
    m[keep] = m[keep].apply(pd.to_numeric, errors="coerce")
    m[keep] = m[keep].mask(m[keep] >= 999) # missing error code
    
    
    #lead time
    m["lead_h"] = (m["ftime"] - m["runtime"]).dt.total_seconds() / 3600
    m = m[(m["lead_h"] >= lead_min) & (m["lead_h"] <= lead_max)].copy()
    m["avail_time"] = m["runtime"] + pd.Timedelta(hours=avail_delay_h)
    m = m[m["avail_time"] <= m["ftime"] - pd.Timedelta(hours=lead_min)]

    out = pd.DataFrame({
        "station": m["station"],
        "runtime": m["runtime"],
        "target_time": m["ftime"],
        f"{tag}_lead_h": m["lead_h"],
        f"{tag}_temp_f": m["tmp"],
        f"{tag}_dewpoint_f": m["dpt"],
        f"{tag}_wind_speed_ms": m["wsp"] * 0.514444,
        f"{tag}_wind_dir_deg": m["wdr"].mask(m["wsp"] == 0),
    })
    if "gst" in m:
        out[f"{tag}_wind_gust_ms"] = m["gst"] * 0.514444 # convert to m/s
    if "cld" in m:
        out[f"{tag}_cld"] = m["cld"]
    if "sky" in m:
        out[f"{tag}_sky"] = m["sky"]

    #latest usab,e run per station and target hour
    out = out.sort_values("runtime").drop_duplicates(["station", "target_time"], keep="last")
    return out.drop(columns="runtime")

nbs = clean_mos("ml/percent/nws_data/NBS_scraped_data.csv", "nbs", 2, 9)
gfs = clean_mos("ml/percent/nws_data/GFS_scraped_data.csv", "gfs", 2, 9)

# Merge data
station_map = {"KNJOCEAN178": "KMJX", "KNJSEASI44": "KMJX", "KNJTOMSR270": "KMJX"} # All of the stations use the same nws anyway tho ;-;
wu["station"] = wu["station_id"].map(station_map)

df = (wu.merge(nbs, on=["station", "target_time"], how="left").merge(gfs, on=["station", "target_time"], how="left").sort_values(["station_id", "target_time"]))

# time varaibeles 
hr = df["target_time"].dt.hour
doy = df["target_time"].dt.dayofyear # funny name ;)
df["hour_sin"] = np.sin(2 * np.pi * hr / 24)
df["hour_cos"] = np.cos(2 * np.pi * hr / 24) # sin for dates
df["doy_sin"] = np.sin(2 * np.pi *  doy / 365.25)
df["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)

# add nws data as variables
for d in ["nbs", "gfs"]:
    rad = np.deg2rad(df[f"{d}_wind_dir_deg"])
    df[f"{d}_u"] = -df[f"{d}_wind_speed_ms"] * np.sin(rad)
    df[f"{d}_v"] = -df[f"{d}_wind_speed_ms"] * np.cos(rad)
    df[f"{d}_has"] = df[f"{d}_temp_f"].notna().astype(float)

df.to_parquet("ml/percent/merged-hour.parquet", index=False)

print("Nan per station")
print(df.groupby("station_id")[["temp_f","wind_speed_ms","pressure_hpa","nbs_temp_f"]].agg(lambda s: s.isna().mean()))

print(nbs["nbs_lead_h"].value_counts().sort_index())
print(gfs["gfs_lead_h"].value_counts().sort_index())
print(nbs["target_time"].dt.hour.value_counts().sort_index())
print(df[["nbs_temp_f", "gfs_temp_f"]].notna().mean())