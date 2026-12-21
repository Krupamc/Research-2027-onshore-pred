# Clean data then predict
import pandas as pd
from datetime import datetime 
import numpy as np


compass = {d: i * 22.5 for i , d in enumerate(["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"])}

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
        "humidity_pct": df["humidity_pct"].resample("1h").mean()
        "pressure_hpa": df["pressure_hpa"].resample("1h").mean()
        "wind_speed_ms": df["wind_speed_ms"]
    })
