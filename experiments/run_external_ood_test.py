#!/usr/bin/env python3
"""Honest Cross-Dataset Out-of-Distribution (Unknown) test for Hybrid HDBSCAN + RF.

Tests a model trained ONLY on GAViST5G (7 apps, 80% session split) against two real
external public 5G datasets without using ARTT/carrier-RTT shortcuts:
- Eval A (10 shared bandwidth/direction features): uccmisl/5Gdataset
  - Download (unseen service: 5G File Download, 21 files)
  - Netflix & Amazon_Prime (same-app cross-carrier domain shift check)
- Eval B (15 shared packet/bandwidth/protocol features): Western-OC2-Lab 5G Core Dataset2.csv
  - 5G Core signaling/HTTP2/TCP traffic (unseen service)
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, roc_auc_score

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_local_8class_check import (
    HybridHDBSCANClassifier,
    SEED,
    build_window_features,
    make_rf,
    stratified_session_split,
)

EXPERIMENTS_DIR = Path(__file__).resolve().parent
GAVIST_PATH = EXPERIMENTS_DIR / "gavist5g_per_second_914k.csv.gz"
UCC_DIR = EXPERIMENTS_DIR / "external_ood" / "ucc_5g" / "5G-production-dataset"
WESTERN_CSV = EXPERIMENTS_DIR / "external_ood" / "western_Dataset2.csv"
OUT_JSON = EXPERIMENTS_DIR / "results" / "external_ood_results.json"

BW_DIR_COLS_10 = [
    "mean_mbps",
    "std_mbps",
    "max_mbps",
    "min_mbps",
    "p50_mbps",
    "p95_mbps",
    "burst_ratio",
    "cv_mbps",
    "dl_bytes_ratio",
    "ul_mbps_mean",
]

NO_ARTT_COLS_15 = BW_DIR_COLS_10 + [
    "pkt_len_mean",
    "pkt_len_std",
    "pkt_len_max",
    "udp_ratio",
    "events_per_sec",
]


def load_ucc_windows(category: str, window_sec: int = 10, min_obs: int = 4) -> tuple[pd.DataFrame, dict]:
    files = sorted(p for p in (UCC_DIR / category).rglob("*.csv") if "__MACOSX" not in p.as_posix())
    rows = []
    raw_dl_kbps = []
    for p in files:
        df = pd.read_csv(p, usecols=["Timestamp", "DL_bitrate", "UL_bitrate", "NetworkMode"], low_memory=False)
        df = df[df["NetworkMode"].astype(str).str.upper().str.contains("5G", na=False)].copy()
        if df.empty:
            continue
        ts = pd.to_datetime(df["Timestamp"], format="%Y.%m.%d_%H.%M.%S", errors="coerce")
        dl = pd.to_numeric(df["DL_bitrate"], errors="coerce").fillna(0.0).clip(lower=0.0)
        ul = pd.to_numeric(df["UL_bitrate"], errors="coerce").fillna(0.0).clip(lower=0.0)
        raw_dl_kbps.extend(dl.tolist())

        # G-NetTrack Pro reports DL_bitrate / UL_bitrate in kbps -> convert to Mbps (/ 1000.0)
        sec_df = pd.DataFrame(
            {
                "second_ts": ((ts - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")).astype("int64"),
                "dl_mbps": dl / 1000.0,
                "ul_mbps": ul / 1000.0,
            }
        ).dropna()
        # Multiple samples in the same second -> average bitrate for that second
        sec_df = sec_df.groupby("second_ts", as_index=False).mean()
        sec_df["mbps"] = sec_df["dl_mbps"] + sec_df["ul_mbps"]
        sec_df["window_id"] = sec_df["second_ts"] // window_sec
        sec_df["session_id"] = p.relative_to(UCC_DIR).as_posix()
        rows.append(sec_df)

    if not rows:
        return pd.DataFrame(), {"files": len(files), "windows": 0}

    full = pd.concat(rows, ignore_index=True)
    # Only keep seconds with active traffic (>0) or keep all? Keep active >=0 so idle pauses match GAViST5G
    grp_cols = ["session_id", "window_id"]
    counts = full.groupby(grp_cols, sort=False)["second_ts"].transform("count")
    full = full[counts >= min_obs].copy()
    grp = full.groupby(grp_cols, sort=False)
    w = grp.agg(
        observed_seconds=("second_ts", "count"),
        mean_mbps=("mbps", "mean"),
        std_mbps=("mbps", "std"),
        max_mbps=("mbps", "max"),
        min_mbps=("mbps", "min"),
        dl_mbps_sum=("dl_mbps", "sum"),
        total_mbps_sum=("mbps", "sum"),
        ul_mbps_mean=("ul_mbps", "mean"),
    )
    w["p50_mbps"] = grp["mbps"].quantile(0.50)
    w["p95_mbps"] = grp["mbps"].quantile(0.95)
    w = w.reset_index()
    w = w[w["total_mbps_sum"] > 0].copy()
    w["std_mbps"] = w["std_mbps"].fillna(0.0)
    w["burst_ratio"] = np.where(w["mean_mbps"] > 0, w["max_mbps"] / w["mean_mbps"], 0.0)
    w["cv_mbps"] = np.where(w["mean_mbps"] > 0, w["std_mbps"] / w["mean_mbps"], 0.0)
    w["dl_bytes_ratio"] = np.where(w["total_mbps_sum"] > 0, w["dl_mbps_sum"] / w["total_mbps_sum"], 0.0)

    arr_kbps = np.asarray(raw_dl_kbps, dtype=float)
    meta = {
        "files": len(files),
        "windows": int(len(w)),
        "raw_dl_kbps_p50": round(float(np.median(arr_kbps)), 1),
        "raw_dl_kbps_p95": round(float(np.percentile(arr_kbps, 95)), 1),
        "raw_dl_kbps_max": round(float(np.max(arr_kbps)), 1),
        "win_mean_mbps_p50": round(float(w["mean_mbps"].median()), 3),
        "win_mean_mbps_p95": round(float(w["mean_mbps"].quantile(0.95)), 3),
        "win_ul_mbps_p50": round(float(w["ul_mbps_mean"].median()), 3),
    }
    return w.reset_index(drop=True), meta


def load_western_5g_core_windows(window_sec: int = 10, min_obs: int = 4) -> tuple[pd.DataFrame, dict]:
    df = pd.read_csv(WESTERN_CSV, low_memory=False)
    # Time column is relative/clock HH:MM:SS.nnnnnnnnn
    td = pd.to_timedelta(df["Time"].astype(str), errors="coerce")
    valid_mask = td.notna()
    df = df[valid_mask].copy()
    second_ts = (td[valid_mask].dt.total_seconds()).astype("int64")
    length = pd.to_numeric(df["Length"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    proto = df["Protocol"].fillna("").astype(str).str.upper()
    is_udp = (proto == "UDP").to_numpy(dtype=np.int64)
    # All 5G Core hosts are 192.168.0.x internal; treat .12 as server->client ref (arbitrary consistent direction)
    dst = df["Destination"].fillna("").astype(str)
    src = df["Source"].fillna("").astype(str)
    is_dl = (dst == "192.168.0.19").to_numpy(dtype=float)
    is_ul = (src == "192.168.0.19").to_numpy(dtype=float)

    sec = pd.DataFrame(
        {
            "second_ts": second_ts.to_numpy(dtype=np.int64),
            "total_bytes": length,
            "downlink_bytes": length * is_dl,
            "uplink_bytes": length * is_ul,
            "event_count": np.ones(len(df), dtype=np.int64),
            "udp_events": is_udp,
            "pkt_len_sq_sum": length * length,
            "pkt_len_max": length,
        }
    ).groupby("second_ts", as_index=False).agg(
        total_bytes=("total_bytes", "sum"),
        downlink_bytes=("downlink_bytes", "sum"),
        uplink_bytes=("uplink_bytes", "sum"),
        event_count=("event_count", "sum"),
        udp_events=("udp_events", "sum"),
        pkt_len_sq_sum=("pkt_len_sq_sum", "sum"),
        pkt_len_max=("pkt_len_max", "max"),
    )
    sec["mbps"] = sec["total_bytes"] * 8.0 / 1e6
    sec["ul_mbps"] = sec["uplink_bytes"] * 8.0 / 1e6
    sec["window_id"] = sec["second_ts"] // window_sec

    counts = sec.groupby("window_id", sort=False)["second_ts"].transform("count")
    sec = sec[counts >= min_obs].copy()
    grp = sec.groupby("window_id", sort=False)
    w = grp.agg(
        observed_seconds=("second_ts", "count"),
        total_bytes=("total_bytes", "sum"),
        downlink_bytes=("downlink_bytes", "sum"),
        uplink_bytes=("uplink_bytes", "sum"),
        event_count=("event_count", "sum"),
        udp_events=("udp_events", "sum"),
        pkt_len_sq_sum=("pkt_len_sq_sum", "sum"),
        pkt_len_max=("pkt_len_max", "max"),
        mean_mbps=("mbps", "mean"),
        std_mbps=("mbps", "std"),
        max_mbps=("mbps", "max"),
        min_mbps=("mbps", "min"),
        ul_mbps_mean=("ul_mbps", "mean"),
    )
    w["p50_mbps"] = grp["mbps"].quantile(0.50)
    w["p95_mbps"] = grp["mbps"].quantile(0.95)
    w = w.reset_index()
    w["std_mbps"] = w["std_mbps"].fillna(0.0)
    w["burst_ratio"] = np.where(w["mean_mbps"] > 0, w["max_mbps"] / w["mean_mbps"], 0.0)
    w["cv_mbps"] = np.where(w["mean_mbps"] > 0, w["std_mbps"] / w["mean_mbps"], 0.0)
    w["dl_bytes_ratio"] = np.where(w["total_bytes"] > 0, w["downlink_bytes"] / w["total_bytes"], 0.0)
    ev = np.maximum(w["event_count"].to_numpy(dtype=float), 1.0)
    pkt_mean = w["total_bytes"].to_numpy(dtype=float) / ev
    w["pkt_len_mean"] = pkt_mean
    w["pkt_len_std"] = np.sqrt(np.maximum(0.0, w["pkt_len_sq_sum"].to_numpy(dtype=float) / ev - pkt_mean * pkt_mean))
    w["udp_ratio"] = w["udp_events"].to_numpy(dtype=float) / ev
    w["events_per_sec"] = ev / w["observed_seconds"].to_numpy(dtype=float)

    top_protos = proto.value_counts().head(6).to_dict()
    meta = {
        "raw_packets": int(len(df)),
        "per_second_rows": int(len(sec)),
        "windows": int(len(w)),
        "top_protocols": {str(k): int(v) for k, v in top_protos.items()},
        "win_mean_mbps_p50": round(float(w["mean_mbps"].median()), 4) if len(w) else 0.0,
        "win_pkt_len_mean_p50": round(float(w["pkt_len_mean"].median()), 1) if len(w) else 0.0,
        "win_events_per_sec_p50": round(float(w["events_per_sec"].median()), 1) if len(w) else 0.0,
    }
    return w.reset_index(drop=True), meta


def evaluate_set(hyb: HybridHDBSCANClassifier, x_known_te, y_known_te, x_ext, thresholds=(0.75, 0.85, 0.90)) -> dict:
    _, _, k_cl, _, k_sc = hyb.predict_detailed(x_known_te, allow_unknown=False)
    _, _, e_cl, _, e_sc = hyb.predict_detailed(x_ext, allow_unknown=False)

    y_bin = np.concatenate([np.zeros(len(x_known_te), dtype=int), np.ones(len(x_ext), dtype=int)])
    scores = np.concatenate([k_sc, e_sc])
    auroc = float(roc_auc_score(y_bin, scores))

    out = {
        "known_n": int(len(x_known_te)),
        "ext_n": int(len(x_ext)),
        "known_hdbscan_outlier_pct": round(100.0 * float(np.mean(k_cl == -1)), 2),
        "ext_hdbscan_outlier_pct": round(100.0 * float(np.mean(e_cl == -1)), 2),
        "auroc_vs_known_test": round(auroc, 4),
        "thresholds": {},
    }
    for thr in thresholds:
        hyb.rf_conf_threshold = thr
        k_pred, _, _, _, _ = hyb.predict_detailed(x_known_te, allow_unknown=True)
        e_pred, _, _, _, _ = hyb.predict_detailed(x_ext, allow_unknown=True)
        vc = pd.Series(e_pred).value_counts().head(8).to_dict()
        out["thresholds"][f"t{int(thr*100)}"] = {
            "known_acc_with_reject": round(float(accuracy_score(y_known_te, k_pred)), 4),
            "known_false_unknown_pct": round(100.0 * float(np.mean(k_pred == "Unknown")), 2),
            "ext_unknown_pct": round(100.0 * float(np.mean(e_pred == "Unknown")), 2),
            "ext_pred_breakdown": {str(k): int(v) for k, v in vc.items()},
        }
    return out


def main() -> None:
    print("Loading GAViST5G 10s windows...")
    per_sec = pd.read_csv(GAVIST_PATH)
    gav = build_window_features(per_sec, 10)
    tr_df, te_df = stratified_session_split(gav, "application", test_frac=0.20, seed=SEED)
    y_tr = tr_df["application"].to_numpy()
    y_te = te_df["application"].to_numpy()
    s_tr = tr_df["session_id"].to_numpy()

    results = {"window_sec": 10, "gavist5g_train_windows": int(len(tr_df)), "gavist5g_test_windows": int(len(te_df))}

    # === EVAL A: UCC 5G (10 shared bandwidth/direction features, NO ARTT) ===
    print("\n=== EVAL A: uccmisl/5Gdataset (10 shared BW/dir features, NO ARTT) ===")
    hyb_a = HybridHDBSCANClassifier(make_rf, min_cluster_size=80, rf_conf_threshold=0.85)
    hyb_a.fit(tr_df[BW_DIR_COLS_10].to_numpy(dtype=float), y_tr, s_tr)
    k_pred_closed_a, _, _, _, _ = hyb_a.predict_detailed(te_df[BW_DIR_COLS_10].to_numpy(dtype=float), allow_unknown=False)
    eval_a = {
        "features": BW_DIR_COLS_10,
        "gavist5g_known_acc_closed": round(float(accuracy_score(y_te, k_pred_closed_a)), 4),
        "datasets": {},
    }
    print(f"  GAViST5G held-out known closed-set Acc (10 feat): {eval_a['gavist5g_known_acc_closed']:.4f}")
    for cat in ["Download", "Netflix", "Amazon_Prime"]:
        w_ext, meta = load_ucc_windows(cat, window_sec=10, min_obs=4)
        if w_ext.empty:
            print(f"  {cat}: no 5G windows")
            continue
        res = evaluate_set(hyb_a, te_df[BW_DIR_COLS_10].to_numpy(dtype=float), y_te, w_ext[BW_DIR_COLS_10].to_numpy(dtype=float))
        res["meta"] = meta
        eval_a["datasets"][cat] = res
        print(f"  UCC {cat:12s} | n={res['ext_n']:4d} | p50_mbps={meta['win_mean_mbps_p50']:6.2f} | HDBSCAN(-1)={res['ext_hdbscan_outlier_pct']:5.1f}% vs known={res['known_hdbscan_outlier_pct']:5.1f}% | AUROC={res['auroc_vs_known_test']:.4f}")
        for tk, tv in res["thresholds"].items():
            print(f"     {tk}: ext_Unknown={tv['ext_unknown_pct']:5.1f}% | known_false_Unk={tv['known_false_unknown_pct']:4.1f}% | top_preds={tv['ext_pred_breakdown']}")
    results["eval_a_ucc_5g"] = eval_a

    # === EVAL B: Western-OC2-Lab 5G Core (15 shared packet/BW/proto features, NO ARTT) ===
    print("\n=== EVAL B: Western-OC2-Lab 5G Core Dataset2.csv (15 shared features, NO ARTT) ===")
    w_core, core_meta = load_western_5g_core_windows(window_sec=10, min_obs=4)
    hyb_b = HybridHDBSCANClassifier(make_rf, min_cluster_size=80, rf_conf_threshold=0.85)
    hyb_b.fit(tr_df[NO_ARTT_COLS_15].to_numpy(dtype=float), y_tr, s_tr)
    k_pred_closed_b, _, _, _, _ = hyb_b.predict_detailed(te_df[NO_ARTT_COLS_15].to_numpy(dtype=float), allow_unknown=False)
    eval_b = {
        "features": NO_ARTT_COLS_15,
        "gavist5g_known_acc_closed": round(float(accuracy_score(y_te, k_pred_closed_b)), 4),
        "meta": core_meta,
    }
    if not w_core.empty:
        res_b = evaluate_set(hyb_b, te_df[NO_ARTT_COLS_15].to_numpy(dtype=float), y_te, w_core[NO_ARTT_COLS_15].to_numpy(dtype=float))
        eval_b["result"] = res_b
        print(f"  GAViST5G held-out known closed-set Acc (15 feat): {eval_b['gavist5g_known_acc_closed']:.4f}")
        print(f"  5G Core Dataset2 | n={res_b['ext_n']:4d} | protos={core_meta['top_protocols']} | p50_mbps={core_meta['win_mean_mbps_p50']} | HDBSCAN(-1)={res_b['ext_hdbscan_outlier_pct']:5.1f}% vs known={res_b['known_hdbscan_outlier_pct']:5.1f}% | AUROC={res_b['auroc_vs_known_test']:.4f}")
        for tk, tv in res_b["thresholds"].items():
            print(f"     {tk}: ext_Unknown={tv['ext_unknown_pct']:5.1f}% | known_false_Unk={tv['known_false_unknown_pct']:4.1f}% | top_preds={tv['ext_pred_breakdown']}")
    else:
        print("  5G Core Dataset2 produced 0 windows >= 4s!")
    results["eval_b_western_5g_core"] = eval_b

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {OUT_JSON}")


if __name__ == "__main__":
    main()
