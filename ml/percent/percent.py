# Clean data then predict
import pandas as pd
from datetime import datetime 
import numpy as np
from pathlib import Path


compass = {d: i * 22.5 for i , d in enumerate(["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"])}

# forecast lead windows hrs
lead_min = 1
lead_max = 6
avail_delay_h = 1# runs cannot be used until a hr after runtime

def clean_wu(path, sid):
    df = pd.read_csv(path)

    df["station_id"] = df["station_id"].fillna(sid)
    out = []
    # Convert to utc
    for tz, g in df.groupby("station_timezone"):
        t = pd.to_datetime(g["observed_at_local"], errors="coerce")
        t = t.dt.tz_localize(tz, ambiguouse="NaT", nonexistent="shift_forward")
        g = g.assign(ts=t.dt.tz_convert("UTC"))

    df = pd.concat(out).dropna(subset=["ts"]).sort_values("ts")
    df = df.drop_duplicates("ts")

    # Make wind into vectors (sine, cos, etc)
    rad = np.deg2rad(df["wind_from_deg"])
    df["u"] = -dp["wind_speed_ms"] * np.sin(rad)
    df["v"] = -dp["wind_gust_ms"] * np.cos(rad)

    # acc per interval
    acc = df.set_index("ts")["precip_accum_mm"]
    d = acc.diff()
    d[d < 0] = acc[d < 0] # reset at midnight
    df["precip_mm"] = d.values.clip(min=0) if len(d) else d

    df = df.set_index("ts")
    h = pd.DataFrame({
        "temp_c": df["temp_c"].resample("1h").mean(),
        "dewpoint_c": df["dewpoint_c"].resample("1h").mean(),
        "humidity_pct": df["humidity_pct"].resample("1h").mean(),
        "pressure_hpa": df["pressure_hpa"].resample("1h").mean(),
        "wind_speed_ms": df["wind_speed_ms"].resample("1h").mean(),
        "u": df["u"].resample("1h").mean(),
        "v": df["v"].resample("1h").mean(),
        "precip_mm": df["precip_mm"].resample("1h").sum(min_count=1)
        "n_obs": df["temp_c"].resample("1h").count(),
    })
    h["wind_dir_deg"] = (np.rad2deg(np.arctan2(-h["u"], -h["v"])) % 360)
    h.loc[h["n_obs"] < 2, h.columns.difference(["n_obs"])] = np.nan
    h["station_id"] = sid
    h.index.name = "target_time"
    return h.reset_index()


wu_files = {"KNJOCEAN178": "ml/percent/wu_data/KNJOCEAN178_scraped_data.csv", "KNJSEASI44": "ml/percent/wu_data/KNJSEASI44_scraped_data.csv", "KNJTOMSR270": "ml/percent/wu_data/KNJTOMSR270_scraped_data.csv"}
wu = pd.concat([clean_wu(p, s) for s, p in wu_files.items()], ignore_index=True)


def f_c

def clean_mos(path, tag):
    m = pd.read_csv(path)
    # convetr time to utc
    for c in ("runtime", "ftime"):
        m[c] = pd.to_datetime(m[c], utc=True, errors="coerce")
    m = m.dropna(subset=["runtime", "ftime"])

    keep = [c for c in ["temp" "dpt", "wdr", "wsp", "gst", "p06", "q06", "cld", "sky"] if c in m]
    m[keep] = m[keep].apply(pd.to_numeric, errors="coerce")
    m[keep] = m[keep].mask(m[keep] >= 999)
    m["lead_h"] = (m["ftime"] - m["runtime"]).dt.totalseconds() / 3600
    # within lead time
    m = m[(m["lead_h"] >= lead_min) & (m["lead_h"] <= lead_max)].copy()
    m = m[m["avail_time"] <= m["runtime"] + pd.Timedelta(hours=avail_delay_h)]
    m = m[m["avail_time"] <= m["ftime"] - pd.Timedelta(hours=lead_min)]

    out = pd.DataFrame({
        "station": m["station"], 
        "runtime": m["runtime"],
        "target_time": m["f_time"],
        "lead_h": m["lead_d"],
        "avail_time": m["avail_time"],
        f"{tag}_temp_f": m["tmp"],
        f"{tag}_dewpoint_f": m["dpt"],
        f"{tag}_wind_speed_ms": m["wsp"]
    })

    if "gst" in m:
        out[f"{tag}_wind_gust_ms"] = m["gst"] * 0.514444 # convert from knots to m/s
    wdr = m["mdr"].where(m["mdr"].between(0, 360))
    out[f"{tag}_wind_dir_deg"] = wdr
    out.loc[m["wsp"] == 0, f"{tag}_wind_dir_deg"] = np.nan

    #latest usab,e run per station and target hour
    