#!/usr/bin/env python3
"""Package all 122 GAViST5G CSV files (913,987 rows) into one compact per-second gzip CSV.

Preserves exact additive per-second statistics so Google Colab can reconstruct:
- Multi-scale tumbling windows (5s, 10s, 15s, 30s, 60s) with 19 behavioral features
- Raw per-second multivariate sequences (N, T, 7) for 1D-CNN / BiLSTM / Transformer SOTA
Zero IP / Org / Geo identifiers are kept as features (only session_id/app/qos metadata).
"""

from __future__ import annotations

import glob
import os
from pathlib import Path
import re
import time

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
OUT_PATH = Path(__file__).resolve().parent / "gavist5g_per_second_914k.csv.gz"

PRIVATE_IPV4_RE = re.compile(r"^(?:10\.|192\.168\.|172\.(?:1[6-9]|2[0-9]|3[0-1])\.)")

QOS_MAP = {
    "LOL": "eSports_Gaming",
    "TFT": "eSports_Gaming",
    "VAL": "eSports_Gaming",
    "Crave": "LowRTT_OTT",
    "Netflix": "LowRTT_OTT",
    "YouTube": "HighRTT_Streaming",
    "PrimeVideo": "HighRTT_Streaming",
}


def extract_metadata(csv_path: Path) -> tuple[str, str, str, str, str]:
    rel = csv_path.relative_to(DATA_DIR)
    parts = rel.parts
    scope = parts[0]
    category = parts[1]
    if len(parts) == 4:
        application = parts[2]
    elif len(parts) == 3 and "youtube" in parts[2].lower():
        application = "YouTube"
    else:
        raise ValueError(f"Unexpected CSV path structure: {rel}")

    if application not in QOS_MAP:
        raise ValueError(f"Unknown application '{application}' in {rel}")
    session_id = rel.with_suffix("").as_posix()
    qos_profile = QOS_MAP[application]
    return session_id, scope, category, application, qos_profile


def process_file(csv_path: Path) -> pd.DataFrame:
    session_id, scope, category, application, qos_profile = extract_metadata(csv_path)
    df = pd.read_csv(
        csv_path,
        usecols=["Time", "Source", "Destination", "Protocol", "Length", "ARTT"],
        dtype={
            "Time": "string",
            "Source": "string",
            "Destination": "string",
            "Protocol": "string",
        },
    )
    raw_len = len(df)
    if raw_len == 0:
        raise ValueError(f"Empty CSV: {csv_path}")

    ts = pd.to_datetime(df["Time"], errors="coerce")
    if ts.isna().any():
        bad = int(ts.isna().sum())
        raise ValueError(f"{bad} unparseable timestamps in {csv_path}")
    second_ts = ((ts - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")).astype("int64")

    length = pd.to_numeric(df["Length"], errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
    artt = pd.to_numeric(df["ARTT"], errors="coerce").to_numpy(dtype=np.float64)
    artt_valid = np.isfinite(artt)
    artt_zeroed = np.where(artt_valid, artt, 0.0)

    src = df["Source"].fillna("").astype(str).str.strip()
    dst = df["Destination"].fillna("").astype(str).str.strip()
    is_uplink = src.str.match(PRIVATE_IPV4_RE).to_numpy(dtype=np.float64)
    is_downlink = dst.str.match(PRIVATE_IPV4_RE).to_numpy(dtype=np.float64)

    proto = df["Protocol"].fillna("").astype(str).str.strip().str.upper()
    is_udp = (proto == "UDP").to_numpy(dtype=np.int64)
    is_tcp = (proto == "TCP").to_numpy(dtype=np.int64)

    tmp = pd.DataFrame(
        {
            "second_ts": second_ts.to_numpy(dtype=np.int64),
            "total_bytes": length,
            "downlink_bytes": length * is_downlink,
            "uplink_bytes": length * is_uplink,
            "event_count": np.ones(raw_len, dtype=np.int64),
            "udp_events": is_udp,
            "tcp_events": is_tcp,
            "pkt_len_sq_sum": length * length,
            "pkt_len_max": length,
            "artt_sum": artt_zeroed,
            "artt_sq_sum": artt_zeroed * artt_zeroed,
            "artt_for_minmax": np.where(artt_valid, artt, np.nan),
            "artt_count": artt_valid.astype(np.int64),
        }
    )

    agg = tmp.groupby("second_ts", as_index=False, sort=True).agg(
        total_bytes=("total_bytes", "sum"),
        downlink_bytes=("downlink_bytes", "sum"),
        uplink_bytes=("uplink_bytes", "sum"),
        event_count=("event_count", "sum"),
        udp_events=("udp_events", "sum"),
        tcp_events=("tcp_events", "sum"),
        pkt_len_sq_sum=("pkt_len_sq_sum", "sum"),
        pkt_len_max=("pkt_len_max", "max"),
        artt_sum=("artt_sum", "sum"),
        artt_sq_sum=("artt_sq_sum", "sum"),
        artt_min=("artt_for_minmax", "min"),
        artt_max=("artt_for_minmax", "max"),
        artt_count=("artt_count", "sum"),
    )

    assert int(agg["event_count"].sum()) == raw_len, f"Row mismatch in {csv_path}"
    agg.insert(0, "session_id", session_id)
    agg.insert(1, "scope", scope)
    agg.insert(2, "category", category)
    agg.insert(3, "application", application)
    agg.insert(4, "qos_profile", qos_profile)
    agg.insert(6, "second_offset", (agg["second_ts"] - agg["second_ts"].min()).astype("int64"))
    return agg


def main() -> None:
    t0 = time.perf_counter()
    csv_files = sorted(Path(p) for p in glob.glob(str(DATA_DIR / "**" / "*.csv"), recursive=True))
    print(f"Found {len(csv_files)} CSV files under {DATA_DIR}")

    frames = []
    for idx, csv_path in enumerate(csv_files, start=1):
        frames.append(process_file(csv_path))
        if idx % 25 == 0 or idx == len(csv_files):
            print(f"  Processed {idx}/{len(csv_files)} files...")

    full = pd.concat(frames, ignore_index=True)
    full = full.sort_values(["session_id", "second_ts"]).reset_index(drop=True)

    total_events = int(full["event_count"].sum())
    unique_sessions = int(full["session_id"].nunique())
    unique_apps = sorted(full["application"].unique().tolist())

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    full.to_csv(OUT_PATH, index=False, compression="gzip")
    size_mb = OUT_PATH.stat().st_size / (1024 * 1024)
    elapsed = time.perf_counter() - t0

    print("\n=== SUMMARY ===")
    print(f"Output file:      {OUT_PATH}")
    print(f"File size:        {size_mb:.2f} MB")
    print(f"Per-second rows:  {len(full):,}")
    print(f"Total events:     {total_events:,}")
    print(f"Unique sessions:  {unique_sessions}")
    print(f"Applications (7): {unique_apps}")
    print(f"Elapsed:          {elapsed:.2f}s\n")

    summary = full.groupby(["qos_profile", "application"]).agg(
        sessions=("session_id", "nunique"),
        seconds=("second_ts", "count"),
        events=("event_count", "sum"),
        total_gb=("total_bytes", lambda s: s.sum() / 1e9),
        dl_pct=("downlink_bytes", lambda s: 100.0 * s.sum() / full.loc[s.index, "total_bytes"].sum()),
        udp_pct=("udp_events", lambda s: 100.0 * s.sum() / full.loc[s.index, "event_count"].sum()),
        artt_mean=("artt_sum", lambda s: s.sum() / max(1, full.loc[s.index, "artt_count"].sum())),
    )
    print(summary.to_string())

    assert total_events == 913987, f"Expected 913987 events, got {total_events}"
    assert unique_sessions == 122, f"Expected 122 sessions, got {unique_sessions}"
    assert len(unique_apps) == 7, f"Expected 7 apps, got {unique_apps}"
    print("\nALL ASSERTIONS PASSED.")


if __name__ == "__main__":
    main()
