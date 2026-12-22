#!/usr/bin/env python3
"""Generate the self-contained Google Colab GPU notebook:
d:\\BTL\\Bigdata\\experiments\\GAViST5G_8Class_SOTA_Colab.ipynb
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

OUT_IPYNB = Path(__file__).resolve().parent / "GAViST5G_8Class_SOTA_Colab.ipynb"


def md_cell(text: str) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": [line + "\n" for line in text.rstrip("\n").splitlines()],
    }


def code_cell(code: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": [line + "\n" for line in code.rstrip("\n").splitlines()],
    }


CELL_1_MD = """# GAViST5G · Phân loại 8 lớp (7 ứng dụng + Unknown) & So sánh SOTA (2022–2026)

Notebook chạy trọn gói **trên Google Colab (FREE GPU T4, ~5–8 phút)** để cập nhật báo cáo nâng cao:
- **Dữ liệu:** Full **100% GAViST5G Local+Global** (`913.987` sự kiện · `122` phiên · `7` ứng dụng: `YouTube`, `Netflix`, `PrimeVideo`, `Crave`, `LOL`, `TFT`, `VAL`).
- **Bài toán 8 lớp:** Phân loại tinh **7 ứng dụng** + **lớp thứ 8 `Unknown`** (phát hiện dịch vụ lạ / bất thường qua HDBSCAN `-1` + độ tin cậy bộ phân loại), đồng thời báo cáo **3 nhóm QoS** (*eSports_Gaming*, *LowRTT_OTT*, *HighRTT_Streaming*).
- **19 đặc trưng hành vi mạng** (chống rò rỉ IP/Org/Geo): Băng thông (`mean/std/max/min/p50/p95/burst/cv`), hướng (`dl_bytes_ratio`, `ul_mbps_mean`), kích thước gói (`pkt_len_mean/std/max`), độ trễ (`artt_mean/std/p95/jitter`), giao thức (`udp_ratio`), mật độ (`events_per_sec`).
- **Khảo sát cửa sổ thời gian:** `5s`, `10s`, `15s`, `30s`, `60s` (**1 phút**) để kiểm chứng tốc độ phản hồi sớm cho Game.
- **So sánh SOTA (2022–2026):** `Hybrid HDBSCAN+RF`, `Hybrid HDBSCAN+LightGBM`, `Random Forest`, `XGBoost`, `LightGBM`, `CatBoost`, **`1D-CNN`**, **`BiLSTM`**, **`Temporal Transformer`** + đối chiếu **Open-Set Unknown** (`RF + Softmax Threshold`, `Isolation Forest + RF`).

> **Cách chạy:** Menu **Runtime → Change runtime type → T4 GPU → Save**, sau đó bấm **Runtime → Run all** và tải file `gavist5g_per_second_914k.csv.gz` (~7,9 MB) lên ở Cell 2."""

CELL_2_CODE = """%pip install -q hdbscan xgboost lightgbm catboost

import io
import json
import math
import os
from pathlib import Path
import pickle
import random
from time import perf_counter
import warnings
import zipfile

import hdbscan
import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score
from sklearn.preprocessing import LabelEncoder, StandardScaler
import xgboost as xgb
import lightgbm as lgb
from catboost import CatBoostClassifier

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

warnings.filterwarnings("ignore")

SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
OUT_DIR = Path("/content/gavist5g_results") if Path("/content").exists() else Path("./gavist5g_results")
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.dpi": 130,
    "savefig.dpi": 300,
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.grid": True,
    "grid.alpha": 0.25,
})

print(f"Device: {DEVICE} | Output dir: {OUT_DIR}")"""

CELL_3_CODE = """# Tải lên file gavist5g_per_second_914k.csv.gz (~7.93 MB)
DATA_FILE = "gavist5g_per_second_914k.csv.gz"
candidates = [Path(DATA_FILE), Path("/content") / DATA_FILE, Path("/content/drive/MyDrive") / DATA_FILE]
data_path = next((p for p in candidates if p.exists()), None)

if data_path is None:
    try:
        from google.colab import files
        print("Vui lòng chọn file gavist5g_per_second_914k.csv.gz để tải lên...")
        uploaded = files.upload()
        fname = next(iter(uploaded.keys()))
        data_path = Path(fname)
    except ImportError:
        raise FileNotFoundError(f"Không tìm thấy {DATA_FILE}. Hãy đặt file cùng thư mục notebook.")

per_sec = pd.read_csv(data_path)
print(f"Loaded: {data_path} | per-second rows: {len(per_sec):,} | events: {int(per_sec['event_count'].sum()):,} | sessions: {per_sec['session_id'].nunique()}")

summary = per_sec.groupby(["qos_profile", "application"]).agg(
    sessions=("session_id", "nunique"),
    seconds=("second_ts", "count"),
    events=("event_count", "sum"),
    total_gb=("total_bytes", lambda s: round(s.sum() / 1e9, 2)),
    dl_pct=("downlink_bytes", lambda s: round(100.0 * s.sum() / per_sec.loc[s.index, "total_bytes"].sum(), 2)),
    udp_pct=("udp_events", lambda s: round(100.0 * s.sum() / per_sec.loc[s.index, "event_count"].sum(), 2)),
    artt_mean=("artt_sum", lambda s: round(s.sum() / max(1, per_sec.loc[s.index, "artt_count"].sum()), 2)),
)
display(summary)"""

CELL_4_CODE = """# Feature Engineering: 19 đặc trưng hành vi + chuỗi (N, T, 7) cho Deep Learning
WINDOWS = [5, 10, 15, 30, 60]  # bao gồm cửa sổ 60s = 1 phút
MIN_OBS_MAP = {5: 3, 10: 4, 15: 5, 30: 10, 60: 20}

FEATURE_COLS = [
    "mean_mbps", "std_mbps", "max_mbps", "min_mbps", "p50_mbps", "p95_mbps", "burst_ratio", "cv_mbps",
    "dl_bytes_ratio", "ul_mbps_mean",
    "pkt_len_mean", "pkt_len_std", "pkt_len_max",
    "artt_mean", "artt_std", "artt_p95", "artt_jitter",
    "udp_ratio", "events_per_sec",
]

SEQ_COLS = ["sec_total_mbps", "sec_dl_mbps", "sec_ul_mbps", "sec_pkt_mean", "sec_artt_mean", "sec_udp_ratio", "sec_events"]


def build_window_dataset(per_sec_df: pd.DataFrame, window_sec: int, include_seq: bool = False):
    df = per_sec_df.copy()
    df["window_id"] = (df["second_ts"] // window_sec).astype("int64")
    df["mbps"] = df["total_bytes"] * 8.0 / 1e6
    df["dl_mbps"] = df["downlink_bytes"] * 8.0 / 1e6
    df["ul_mbps"] = df["uplink_bytes"] * 8.0 / 1e6
    df["sec_artt_mean"] = np.where(df["artt_count"] > 0, df["artt_sum"] / np.maximum(df["artt_count"], 1), np.nan)

    group_cols = ["session_id", "scope", "category", "application", "qos_profile", "window_id"]
    min_obs = MIN_OBS_MAP.get(window_sec, max(3, math.ceil(window_sec / 3)))

    counts = df.groupby(group_cols, sort=False)["second_ts"].transform("count")
    df = df[counts >= min_obs].sort_values(["session_id", "window_id", "second_ts"]).reset_index(drop=True)
    df["artt_abs_diff"] = df.groupby(group_cols, sort=False)["sec_artt_mean"].diff().abs()

    grp = df.groupby(group_cols, sort=False)
    agg = grp.agg(
        observed_seconds=("second_ts", "count"),
        window_start_ts=("second_ts", "min"),
        total_bytes=("total_bytes", "sum"),
        downlink_bytes=("downlink_bytes", "sum"),
        uplink_bytes=("uplink_bytes", "sum"),
        event_count=("event_count", "sum"),
        udp_events=("udp_events", "sum"),
        pkt_len_sq_sum=("pkt_len_sq_sum", "sum"),
        pkt_len_max=("pkt_len_max", "max"),
        artt_sum=("artt_sum", "sum"),
        artt_sq_sum=("artt_sq_sum", "sum"),
        artt_count=("artt_count", "sum"),
        mean_mbps=("mbps", "mean"),
        std_mbps=("mbps", "std"),
        max_mbps=("mbps", "max"),
        min_mbps=("mbps", "min"),
        ul_mbps_mean=("ul_mbps", "mean"),
        artt_jitter=("artt_abs_diff", "mean"),
    )
    agg["p50_mbps"] = grp["mbps"].quantile(0.50)
    agg["p95_mbps"] = grp["mbps"].quantile(0.95)
    agg["artt_p95"] = grp["sec_artt_mean"].quantile(0.95)
    w = agg.reset_index()

    w["std_mbps"] = w["std_mbps"].fillna(0.0)
    w["artt_jitter"] = w["artt_jitter"].fillna(0.0)
    w["burst_ratio"] = np.where(w["mean_mbps"] > 0, w["max_mbps"] / w["mean_mbps"], 0.0)
    w["cv_mbps"] = np.where(w["mean_mbps"] > 0, w["std_mbps"] / w["mean_mbps"], 0.0)
    w["dl_bytes_ratio"] = np.where(w["total_bytes"] > 0, w["downlink_bytes"] / w["total_bytes"], 0.0)

    ev = np.maximum(w["event_count"].to_numpy(dtype=float), 1.0)
    pkt_mean = w["total_bytes"].to_numpy(dtype=float) / ev
    pkt_var = np.maximum(0.0, w["pkt_len_sq_sum"].to_numpy(dtype=float) / ev - pkt_mean * pkt_mean)
    w["pkt_len_mean"] = pkt_mean
    w["pkt_len_std"] = np.sqrt(pkt_var)

    artt_cnt = w["artt_count"].to_numpy(dtype=float)
    artt_mean = np.where(artt_cnt > 0, w["artt_sum"].to_numpy(dtype=float) / np.maximum(artt_cnt, 1.0), np.nan)
    artt_var = np.where(
        artt_cnt > 0,
        np.maximum(0.0, w["artt_sq_sum"].to_numpy(dtype=float) / np.maximum(artt_cnt, 1.0) - artt_mean * artt_mean),
        np.nan,
    )
    w["artt_mean"] = artt_mean
    w["artt_std"] = np.sqrt(artt_var)
    w["udp_ratio"] = w["udp_events"].to_numpy(dtype=float) / ev
    w["events_per_sec"] = ev / w["observed_seconds"].to_numpy(dtype=float)

    if not include_seq:
        return w

    # Vectorized (N, T, 7) sequence tensor aligned with rows of `w`
    win_codes = grp.ngroup().to_numpy(dtype=np.int64)
    pos = (df["second_ts"].to_numpy(dtype=np.int64) - df["window_id"].to_numpy(dtype=np.int64) * window_sec)
    pos = np.clip(pos, 0, window_sec - 1)
    ev_s = np.maximum(df["event_count"].to_numpy(dtype=np.float32), 1.0)
    artt_s = np.nan_to_num(df["sec_artt_mean"].to_numpy(dtype=np.float32), nan=0.0)
    feats_s = np.column_stack([
        np.log1p(np.maximum(df["mbps"].to_numpy(dtype=np.float32), 0.0)),
        np.log1p(np.maximum(df["dl_mbps"].to_numpy(dtype=np.float32), 0.0)),
        np.log1p(np.maximum(df["ul_mbps"].to_numpy(dtype=np.float32), 0.0)),
        np.log1p(np.maximum(df["total_bytes"].to_numpy(dtype=np.float32) / ev_s, 0.0)),
        artt_s,
        df["udp_events"].to_numpy(dtype=np.float32) / ev_s,
        np.log1p(ev_s),
    ]).astype(np.float32)
    x_seq = np.zeros((len(w), window_sec, 7), dtype=np.float32)
    x_seq[win_codes, pos, :] = feats_s
    return w, x_seq


def stratified_session_split(df: pd.DataFrame, label_col: str = "application", test_frac: float = 0.20, seed: int = SEED):
    rng = random.Random(seed)
    test_sessions = set()
    for lbl in sorted(df[label_col].unique()):
        sessions = sorted(df.loc[df[label_col] == lbl, "session_id"].unique())
        rng.shuffle(sessions)
        n_test = max(2, min(len(sessions) - 2, round(len(sessions) * test_frac))) if len(sessions) >= 4 else max(1, len(sessions) // 4)
        test_sessions.update(sessions[:n_test])
    is_test = df["session_id"].isin(test_sessions).to_numpy()
    return np.flatnonzero(~is_test), np.flatnonzero(is_test)


def model_size_mb(obj) -> float:
    buf = io.BytesIO()
    pickle.dump(obj, buf)
    return buf.tell() / (1024 * 1024)"""

CELL_5_CODE = """# Mô hình lõi nâng cấp 8 lớp: Hybrid HDBSCAN + Bộ phân loại cơ sở (RF hoặc LightGBM)
class HybridHDBSCANClassifier:
    def __init__(
        self,
        base_clf_factory,
        min_cluster_size: int = 80,
        min_samples: int = 15,
        min_membership: float = 0.70,
        min_train_purity: float = 0.95,
        min_val_acc: float = 0.95,
        min_val_windows: int = 20,
        min_val_groups: int = 2,
        conf_threshold: float = 0.85,
        max_cluster_fit: int = 12000,
        seed: int = SEED,
    ):
        self.base_clf_factory = base_clf_factory
        self.min_cluster_size = min_cluster_size
        self.min_samples = min_samples
        self.min_membership = min_membership
        self.min_train_purity = min_train_purity
        self.min_val_acc = min_val_acc
        self.min_val_windows = min_val_windows
        self.min_val_groups = min_val_groups
        self.conf_threshold = conf_threshold
        self.max_cluster_fit = max_cluster_fit
        self.seed = seed

    def _impute(self, x: np.ndarray, fit: bool = False) -> np.ndarray:
        if fit:
            self.medians_ = np.nanmedian(x, axis=0)
            self.medians_ = np.where(np.isfinite(self.medians_), self.medians_, 0.0)
        return np.where(np.isfinite(x), x, self.medians_)

    def fit(self, x: np.ndarray, y: np.ndarray, sessions: np.ndarray):
        x_imp = self._impute(x, fit=True)
        y = np.asarray(y, dtype=object)
        sessions = np.asarray(sessions)

        # LabelEncoder để hỗ trợ cả RandomForest, XGBoost, LightGBM
        self.le_ = LabelEncoder().fit(y)
        y_enc = self.le_.transform(y)
        self.classes_ = np.asarray(self.le_.classes_, dtype=object)

        self.base_clf_ = self.base_clf_factory()
        self.base_clf_.fit(x_imp, y_enc)

        # Subsample phân tầng chỉ cho cây mật độ HDBSCAN nếu tập train > 12,000 cửa sổ
        if len(x_imp) > self.max_cluster_fit:
            np_rng = np.random.default_rng(self.seed)
            keep_idx = []
            for lbl in sorted(set(y)):
                lbl_idx = np.flatnonzero(y == lbl)
                take = min(len(lbl_idx), max(1, int(round(self.max_cluster_fit * len(lbl_idx) / len(x_imp)))))
                keep_idx.append(np_rng.choice(lbl_idx, size=take, replace=False))
            fit_idx = np.sort(np.concatenate(keep_idx))
        else:
            fit_idx = np.arange(len(x_imp))

        x_c, y_c, s_c = x_imp[fit_idx], y[fit_idx], sessions[fit_idx]
        self.scaler_ = StandardScaler().fit(x_c)
        eff_mcs = max(25, min(self.min_cluster_size, len(x_c) // 25))
        self.clusterer_ = hdbscan.HDBSCAN(
            min_cluster_size=eff_mcs,
            min_samples=min(self.min_samples, eff_mcs),
            prediction_data=True,
            core_dist_n_jobs=-1,
        ).fit(self.scaler_.transform(x_c))
        tr_clusters = self.clusterer_.labels_
        tr_strengths = self.clusterer_.probabilities_
        self.cluster_ids_ = sorted(set(tr_clusters) - {-1})

        # Kiểm chứng nội bộ theo session_id để duyệt luật thoát sớm (chống rò rỉ)
        rng = random.Random(self.seed + 1)
        val_mask = np.zeros(len(y_c), dtype=bool)
        for lbl in sorted(set(y_c)):
            lbl_sess = sorted(set(s_c[y_c == lbl]))
            if len(lbl_sess) >= 2:
                rng.shuffle(lbl_sess)
                val_mask |= np.isin(s_c, lbl_sess[: max(1, len(lbl_sess) // 4)])

        self.approved_rules_ = {}
        for cid in self.cluster_ids_:
            in_tr = (~val_mask) & (tr_clusters == cid) & (tr_strengths >= self.min_membership)
            in_va = val_mask & (tr_clusters == cid) & (tr_strengths >= self.min_membership)
            if int(in_tr.sum()) < 15:
                continue
            counts = pd.Series(y_c[in_tr]).value_counts()
            purity = float(counts.iloc[0]) / float(counts.sum())
            if purity < self.min_train_purity or int(in_va.sum()) < self.min_val_windows:
                continue
            if len(set(s_c[in_va])) < self.min_val_groups:
                continue
            if float(np.mean(y_c[in_va] == counts.index[0])) >= self.min_val_acc:
                self.approved_rules_[cid] = str(counts.index[0])
        return self

    def predict_detailed(self, x: np.ndarray, allow_unknown: bool = True):
        x_imp = self._impute(x, fit=False)
        if not self.cluster_ids_:
            clusters = np.full(len(x_imp), -1, dtype=int)
            strengths = np.zeros(len(x_imp), dtype=float)
        else:
            clusters, strengths = hdbscan.approximate_predict(self.clusterer_, self.scaler_.transform(x_imp))

        preds = np.empty(len(x_imp), dtype=object)
        routes = np.full(len(x_imp), "base_clf", dtype="<U20")
        early_mask = np.zeros(len(x_imp), dtype=bool)
        for cid, label in self.approved_rules_.items():
            elig = (clusters == cid) & (strengths >= self.min_membership)
            preds[elig] = label
            routes[elig] = "early_exit"
            early_mask |= elig

        comb_score = np.zeros(len(x_imp), dtype=float)
        dens_score = 1.0 - strengths

        need_clf = ~early_mask
        if np.any(need_clf):
            probas = self.base_clf_.predict_proba(x_imp[need_clf])
            max_p = probas.max(axis=1)
            guess = self.classes_[probas.argmax(axis=1)]
            need_idx = np.flatnonzero(need_clf)
            is_out_sub = clusters[need_clf] == -1

            comb_score[need_idx] = np.where(is_out_sub, 1.0 - max_p + 0.5 * (1.0 - strengths[need_clf]), 0.35 * (1.0 - max_p))
            if allow_unknown:
                flag_unk = is_out_sub & (max_p < self.conf_threshold)
                preds[need_idx] = np.where(flag_unk, "Unknown", guess)
                routes[need_idx] = np.where(flag_unk, "unknown_outlier", np.where(is_out_sub, "clf_from_outlier", "base_clf"))
            else:
                preds[need_idx] = guess
                routes[need_idx] = np.where(is_out_sub, "clf_from_outlier", "base_clf")

        return preds, routes, clusters, strengths, comb_score, dens_score


def make_rf():
    return RandomForestClassifier(n_estimators=100, max_depth=12, class_weight="balanced", random_state=SEED, n_jobs=-1)


def make_lgb():
    return lgb.LGBMClassifier(n_estimators=250, learning_rate=0.06, num_leaves=31, class_weight="balanced", random_state=SEED, n_jobs=-1, verbose=-1)


def make_xgb():
    return xgb.XGBClassifier(n_estimators=250, learning_rate=0.06, max_depth=6, tree_method="hist", random_state=SEED, n_jobs=-1, eval_metric="mlogloss")


def make_cat():
    return CatBoostClassifier(iterations=300, learning_rate=0.08, depth=6, auto_class_weights="Balanced", random_seed=SEED, verbose=0)"""

CELL_6_CODE = """# === THÍ NGHIỆM 1: KHẢO SÁT CỬA SỔ THỜI GIAN (5s, 10s, 15s, 30s, 60s = 1 phút) ===
exp1_rows = []
for wsec in WINDOWS:
    wdf = build_window_dataset(per_sec, wsec, include_seq=False)
    tr_idx, te_idx = stratified_session_split(wdf, "application", test_frac=0.20, seed=SEED)
    tr_df, te_df = wdf.iloc[tr_idx], wdf.iloc[te_idx]
    x_tr = tr_df[FEATURE_COLS].to_numpy(dtype=float)
    x_te = te_df[FEATURE_COLS].to_numpy(dtype=float)
    med = np.where(np.isfinite(np.nanmedian(x_tr, axis=0)), np.nanmedian(x_tr, axis=0), 0.0)
    x_tr_i = np.where(np.isfinite(x_tr), x_tr, med)
    x_te_i = np.where(np.isfinite(x_te), x_te, med)

    for task, col in [("7-App", "application"), ("3-QoS", "qos_profile")]:
        y_tr, y_te = tr_df[col].to_numpy(), te_df[col].to_numpy()
        le = LabelEncoder().fit(y_tr)
        y_tr_e = le.transform(y_tr)

        for name, factory in [("Hybrid_HDBSCAN_RF", make_rf), ("Hybrid_HDBSCAN_LGBM", make_lgb)]:
            t0 = perf_counter()
            m = HybridHDBSCANClassifier(factory, conf_threshold=0.85).fit(x_tr, y_tr, tr_df["session_id"].to_numpy())
            fit_s = perf_counter() - t0
            t1 = perf_counter()
            p_c, r_c, _, _, _, _ = m.predict_detailed(x_te, allow_unknown=False)
            inf_ms = (perf_counter() - t1) * 1000.0 / max(1, len(x_te))
            p_o, _, _, _, _, _ = m.predict_detailed(x_te, allow_unknown=True)
            exp1_rows.append({
                "window_sec": wsec, "task": task, "model": name,
                "n_windows": len(wdf),
                "accuracy": accuracy_score(y_te, p_c),
                "macro_f1": f1_score(y_te, p_c, average="macro"),
                "early_exit_pct": 100.0 * float(np.mean(r_c == "early_exit")),
                "unknown_flagged_pct": 100.0 * float(np.mean(p_o == "Unknown")),
                "fit_sec": fit_s, "inf_ms_per_win": inf_ms,
            })

        for name, factory in [("RandomForest", make_rf), ("LightGBM", make_lgb)]:
            t0 = perf_counter()
            clf = factory().fit(x_tr_i, y_tr_e)
            fit_s = perf_counter() - t0
            t1 = perf_counter()
            pred = le.inverse_transform(clf.predict(x_te_i))
            inf_ms = (perf_counter() - t1) * 1000.0 / max(1, len(x_te_i))
            exp1_rows.append({
                "window_sec": wsec, "task": task, "model": name,
                "n_windows": len(wdf),
                "accuracy": accuracy_score(y_te, pred),
                "macro_f1": f1_score(y_te, pred, average="macro"),
                "early_exit_pct": 0.0, "unknown_flagged_pct": 0.0,
                "fit_sec": fit_s, "inf_ms_per_win": inf_ms,
            })

exp1_df = pd.DataFrame(exp1_rows)
exp1_df.to_csv(OUT_DIR / "exp1_window_ablation.csv", index=False)
display(exp1_df[exp1_df["task"] == "7-App"].round(4))

# Biểu đồ 1: Window Ablation 5s -> 60s (1 phút)
fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.6))
colors = {"Hybrid_HDBSCAN_RF": "#1E4E8C", "Hybrid_HDBSCAN_LGBM": "#2A9D8F", "RandomForest": "#64748B", "LightGBM": "#D97706"}
for ax, task in zip(axes, ["7-App", "3-QoS"]):
    sub = exp1_df[exp1_df["task"] == task]
    for mname, col_hex in colors.items():
        s = sub[sub["model"] == mname].sort_values("window_sec")
        ax.plot(s["window_sec"], s["macro_f1"] * 100, marker="o", linewidth=2.2, label=mname.replace("_", " "), color=col_hex)
    ax.set_xticks(WINDOWS)
    ax.set_xticklabels(["5s", "10s", "15s", "30s", "60s\\n(1 phút)"])
    ax.set_ylim(90, 100.5)
    ax.set_title(f"Macro-F1 theo kích thước cửa sổ — {task}")
    ax.set_xlabel("Kích thước cửa sổ thời gian")
    ax.set_ylabel("Macro-F1 (%)")
    ax.legend(fontsize=8.5, loc="lower right")
fig.suptitle("Khảo sát cửa sổ thời gian (5s → 60s) trên 913.987 sự kiện GAViST5G", fontweight="bold", y=1.02)
plt.tight_layout()
fig.savefig(OUT_DIR / "fig1_window_ablation_5s_to_60s.png", bbox_inches="tight")
plt.show()"""

CELL_7_CODE = """# === THÍ NGHIỆM 2A: SO SÁNH TABULAR SOTA TRÊN CỬA SỔ 10s & 30s (7-APP) ===
exp2_rows = []
saved_models = {}
rf_imp_10s = None

for wsec in [10, 30]:
    wdf, x_seq = build_window_dataset(per_sec, wsec, include_seq=True)
    tr_idx, te_idx = stratified_session_split(wdf, "application", test_frac=0.20, seed=SEED)
    tr_df, te_df = wdf.iloc[tr_idx], wdf.iloc[te_idx]
    x_tr = tr_df[FEATURE_COLS].to_numpy(dtype=float)
    x_te = te_df[FEATURE_COLS].to_numpy(dtype=float)
    y_tr = tr_df["application"].to_numpy()
    y_te = te_df["application"].to_numpy()

    le = LabelEncoder().fit(y_tr)
    y_tr_e, y_te_e = le.transform(y_tr), le.transform(y_te)
    med = np.where(np.isfinite(np.nanmedian(x_tr, axis=0)), np.nanmedian(x_tr, axis=0), 0.0)
    x_tr_i = np.where(np.isfinite(x_tr), x_tr, med)
    x_te_i = np.where(np.isfinite(x_te), x_te, med)

    for mname, factory in [("Hybrid HDBSCAN + RF", make_rf), ("Hybrid HDBSCAN + LightGBM", make_lgb)]:
        t0 = perf_counter()
        m = HybridHDBSCANClassifier(factory, conf_threshold=0.85).fit(x_tr, y_tr, tr_df["session_id"].to_numpy())
        fit_s = perf_counter() - t0
        t1 = perf_counter()
        pred, routes, _, _, _, _ = m.predict_detailed(x_te, allow_unknown=False)
        inf_s = perf_counter() - t1
        exp2_rows.append({
            "window_sec": wsec, "family": "Hybrid (Ours)", "model": mname,
            "accuracy": accuracy_score(y_te, pred),
            "macro_f1": f1_score(y_te, pred, average="macro"),
            "weighted_f1": f1_score(y_te, pred, average="weighted"),
            "train_sec": fit_s,
            "inf_ms_per_win": 1000.0 * inf_s / len(x_te),
            "throughput_win_s": len(x_te) / max(inf_s, 1e-6),
            "model_size_mb": model_size_mb(m),
            "early_exit_pct": 100.0 * float(np.mean(routes == "early_exit")),
        })
        if wsec == 10:
            saved_models[mname] = m

    for mname, factory in [("Random Forest", make_rf), ("XGBoost", make_xgb), ("LightGBM", make_lgb), ("CatBoost", make_cat)]:
        t0 = perf_counter()
        clf = factory().fit(x_tr_i, y_tr_e)
        fit_s = perf_counter() - t0
        t1 = perf_counter()
        pred = le.inverse_transform(clf.predict(x_te_i).ravel().astype(int))
        inf_s = perf_counter() - t1
        exp2_rows.append({
            "window_sec": wsec, "family": "Tabular SOTA", "model": mname,
            "accuracy": accuracy_score(y_te, pred),
            "macro_f1": f1_score(y_te, pred, average="macro"),
            "weighted_f1": f1_score(y_te, pred, average="weighted"),
            "train_sec": fit_s,
            "inf_ms_per_win": 1000.0 * inf_s / len(x_te_i),
            "throughput_win_s": len(x_te_i) / max(inf_s, 1e-6),
            "model_size_mb": model_size_mb(clf),
            "early_exit_pct": 0.0,
        })
        if wsec == 10 and mname == "Random Forest":
            rf_imp_10s = pd.Series(clf.feature_importances_, index=FEATURE_COLS).sort_values()

# Feature importance chart (10s window)
fig, ax = plt.subplots(figsize=(8.2, 5.4))
rf_imp_10s.plot(kind="barh", ax=ax, color="#2D6BB8")
ax.set_title("Độ quan trọng 19 đặc trưng hành vi (Random Forest · 10s · 7 ứng dụng)")
ax.set_xlabel("Gini Importance")
plt.tight_layout()
fig.savefig(OUT_DIR / "fig5_feature_importance.png", bbox_inches="tight")
plt.show()
print(f"Finished Tabular SOTA on 10s and 30s ({len(exp2_rows)} rows).")"""

CELL_8_CODE = """# === THÍ NGHIỆM 2B: DEEP LEARNING SOTA TRÊN GPU T4 (1D-CNN, BiLSTM, Temporal Transformer) ===
class CNN1DNet(nn.Module):
    def __init__(self, in_ch: int, n_cls: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(in_ch, 64, kernel_size=3, padding=1), nn.BatchNorm1d(64), nn.GELU(),
            nn.Conv1d(64, 128, kernel_size=3, padding=1), nn.BatchNorm1d(128), nn.GELU(),
            nn.Dropout(0.2),
            nn.Conv1d(128, 128, kernel_size=3, padding=1), nn.BatchNorm1d(128), nn.GELU(),
            nn.AdaptiveAvgPool1d(1),
        )
        self.head = nn.Linear(128, n_cls)

    def forward(self, x):
        return self.head(self.net(x.transpose(1, 2)).squeeze(-1))


class BiLSTMNet(nn.Module):
    def __init__(self, in_ch: int, n_cls: int):
        super().__init__()
        self.lstm = nn.LSTM(in_ch, 64, num_layers=2, batch_first=True, bidirectional=True, dropout=0.2)
        self.attn = nn.Linear(128, 1)
        self.head = nn.Linear(128, n_cls)

    def forward(self, x):
        h, _ = self.lstm(x)
        w = torch.softmax(self.attn(h), dim=1)
        return self.head((h * w).sum(dim=1))


class TemporalTransformerNet(nn.Module):
    def __init__(self, in_ch: int, seq_len: int, n_cls: int):
        super().__init__()
        self.proj = nn.Linear(in_ch, 64)
        self.pos = nn.Parameter(torch.randn(1, seq_len, 64) * 0.02)
        enc = nn.TransformerEncoderLayer(d_model=64, nhead=4, dim_feedforward=128, dropout=0.15, batch_first=True, activation="gelu")
        self.encoder = nn.TransformerEncoder(enc, num_layers=2)
        self.head = nn.Linear(64, n_cls)

    def forward(self, x):
        h = self.encoder(self.proj(x) + self.pos)
        return self.head(h.mean(dim=1))


def train_eval_dl(model_name, model, x_tr_s, y_tr_e, x_te_s, y_te_e, n_cls, epochs=18, batch_size=256):
    model = model.to(DEVICE)
    counts = np.bincount(y_tr_e, minlength=n_cls).astype(np.float32)
    weights = counts.sum() / np.maximum(counts * n_cls, 1.0)
    crit = nn.CrossEntropyLoss(weight=torch.tensor(weights, device=DEVICE))
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)

    tr_loader = DataLoader(TensorDataset(torch.tensor(x_tr_s), torch.tensor(y_tr_e, dtype=torch.long)), batch_size=batch_size, shuffle=True)
    te_tensor = torch.tensor(x_te_s)

    t0 = perf_counter()
    model.train()
    for ep in range(epochs):
        for xb, yb in tr_loader:
            xb, yb = xb.to(DEVICE), yb.to(DEVICE)
            opt.zero_grad()
            loss = crit(model(xb), yb)
            loss.backward()
            opt.step()
        sched.step()
    if DEVICE.type == "cuda":
        torch.cuda.synchronize()
    train_sec = perf_counter() - t0

    model.eval()
    preds = []
    t1 = perf_counter()
    with torch.no_grad():
        for i in range(0, len(te_tensor), 512):
            xb = te_tensor[i : i + 512].to(DEVICE)
            preds.append(model(xb).argmax(dim=1).cpu().numpy())
    if DEVICE.type == "cuda":
        torch.cuda.synchronize()
    inf_sec = perf_counter() - t1
    y_pred = np.concatenate(preds)

    param_mb = sum(p.numel() * p.element_size() for p in model.parameters()) / (1024 * 1024)
    return {
        "accuracy": accuracy_score(y_te_e, y_pred),
        "macro_f1": f1_score(y_te_e, y_pred, average="macro"),
        "weighted_f1": f1_score(y_te_e, y_pred, average="weighted"),
        "train_sec": train_sec,
        "inf_ms_per_win": 1000.0 * inf_sec / len(y_te_e),
        "throughput_win_s": len(y_te_e) / max(inf_sec, 1e-6),
        "model_size_mb": param_mb,
        "early_exit_pct": 0.0,
    }


epochs = 18 if DEVICE.type == "cuda" else 8
for wsec in [10, 30]:
    wdf, x_seq = build_window_dataset(per_sec, wsec, include_seq=True)
    tr_idx, te_idx = stratified_session_split(wdf, "application", test_frac=0.20, seed=SEED)
    le = LabelEncoder().fit(wdf.iloc[tr_idx]["application"].to_numpy())
    y_tr_e = le.transform(wdf.iloc[tr_idx]["application"].to_numpy())
    y_te_e = le.transform(wdf.iloc[te_idx]["application"].to_numpy())
    n_cls = len(le.classes_)

    # Chuẩn hóa chuỗi chỉ trên tập Train (chống rò rỉ)
    mu = x_seq[tr_idx].mean(axis=(0, 1), keepdims=True)
    sd = np.maximum(x_seq[tr_idx].std(axis=(0, 1), keepdims=True), 1e-5)
    x_tr_s = ((x_seq[tr_idx] - mu) / sd).astype(np.float32)
    x_te_s = ((x_seq[te_idx] - mu) / sd).astype(np.float32)

    dl_specs = [
        ("1D-CNN (PyTorch)", CNN1DNet(7, n_cls)),
        ("BiLSTM-Attn (PyTorch)", BiLSTMNet(7, n_cls)),
        ("Temporal Transformer", TemporalTransformerNet(7, wsec, n_cls)),
    ]
    for mname, net in dl_specs:
        res = train_eval_dl(mname, net, x_tr_s, y_tr_e, x_te_s, y_te_e, n_cls, epochs=epochs)
        exp2_rows.append({"window_sec": wsec, "family": "Deep Learning SOTA", "model": mname, **res})
        print(f"[DL {wsec:2d}s] {mname:24s} acc={res['accuracy']:.4f} f1={res['macro_f1']:.4f} train={res['train_sec']:.2f}s inf={res['inf_ms_per_win']:.4f}ms/win")

exp2_df = pd.DataFrame(exp2_rows).sort_values(["window_sec", "macro_f1"], ascending=[True, False])
exp2_df.to_csv(OUT_DIR / "exp2_sota_benchmark.csv", index=False)
display(exp2_df.round(4))

# Bảng tham khảo tài liệu SOTA 2022–2026 (lưu kèm CSV)
lit_df = pd.DataFrame([
    {"Paper / System": "ET-BERT (WWW 2022)", "Backbone": "BERT Pre-trained (Encrypted Bytes)", "Task": "Encrypted App Traffic", "Hardware": "GPU Server", "Open-Set Unknown": "No"},
    {"Paper / System": "YaTC (AAAI 2023)", "Backbone": "Masked Autoencoder + ViT", "Task": "Multi-dataset Traffic", "Hardware": "GPU Server", "Open-Set Unknown": "No"},
    {"Paper / System": "NetMamba (2024)", "Backbone": "Pre-trained Mamba State-Space", "Task": "Encrypted Network Traffic", "Hardware": "GPU Server", "Open-Set Unknown": "No"},
    {"Paper / System": "GAViST5G (IEEE Data Desc. 2025)", "Backbone": "Benchmark Dataset (11 Ops, 9 Countries)", "Task": "5G Gaming & Streaming QoS", "Hardware": "N/A", "Open-Set Unknown": "N/A"},
    {"Paper / System": "Ours: Hybrid HDBSCAN + RF/LGBM", "Backbone": "Density Early-Exit + Tree Ensemble", "Task": "7-App + Unknown (8-Class) + 3-QoS", "Hardware": "CPU / Docker Edge", "Open-Set Unknown": "Yes (HDBSCAN -1 + Conf Gate)"},
])
lit_df.to_csv(OUT_DIR / "sota_literature_2022_2026.csv", index=False)
display(lit_df)

# Biểu đồ 2: Macro-F1 vs Inference Latency (10s window)
fig, ax = plt.subplots(figsize=(9.5, 5.2))
sub10 = exp2_df[exp2_df["window_sec"] == 10]
fam_color = {"Hybrid (Ours)": "#1F7A6F", "Tabular SOTA": "#2D6BB8", "Deep Learning SOTA": "#D97706"}
for _, row in sub10.iterrows():
    ax.scatter(max(row["inf_ms_per_win"], 1e-4), row["macro_f1"] * 100, s=110 + 18 * row["model_size_mb"], color=fam_color[row["family"]], alpha=0.88, edgecolors="white", linewidth=1.2)
    ax.annotate(row["model"], (max(row["inf_ms_per_win"], 1e-4), row["macro_f1"] * 100), textcoords="offset points", xytext=(6, 4), fontsize=8.3)
ax.set_xscale("log")
ax.set_xlabel("Độ trễ suy luận trung bình mỗi cửa sổ 10s (ms/window, thang log — càng trái càng nhanh)")
ax.set_ylabel("Macro-F1 7 ứng dụng (%) — càng cao càng tốt")
ax.set_title("Đánh đổi Độ chính xác vs Tốc độ suy luận (Cửa sổ 10s · Full 913.987 sự kiện)")
handles = [plt.Line2D([0], [0], marker="o", color="w", markerfacecolor=c, markersize=9, label=f) for f, c in fam_color.items()]
ax.legend(handles=handles, loc="lower left")
plt.tight_layout()
fig.savefig(OUT_DIR / "fig2_sota_accuracy_vs_latency.png", bbox_inches="tight")
plt.show()"""

CELL_9_CODE = """# === THÍ NGHIỆM 3: LỚP THỨ 8 (UNKNOWN) OPEN-SET LEAVE-ONE-APP-OUT (CỬA SỔ 10s) ===
wdf10 = build_window_dataset(per_sec, 10, include_seq=False)
exp3_rows = []
cm_8_best = None
cm_8_labels = None

for unseen_app in ["VAL", "YouTube", "Crave"]:
    known_df = wdf10[wdf10["application"] != unseen_app].reset_index(drop=True)
    unseen_df = wdf10[wdf10["application"] == unseen_app].reset_index(drop=True)
    tr_k_idx, te_k_idx = stratified_session_split(known_df, "application", test_frac=0.20, seed=SEED)
    tr_df = known_df.iloc[tr_k_idx].reset_index(drop=True)
    te_df = pd.concat([known_df.iloc[te_k_idx], unseen_df], ignore_index=True)

    x_tr = tr_df[FEATURE_COLS].to_numpy(dtype=float)
    y_tr = tr_df["application"].to_numpy()
    x_te = te_df[FEATURE_COLS].to_numpy(dtype=float)
    y_te_true = np.where(te_df["application"].to_numpy() == unseen_app, "Unknown", te_df["application"].to_numpy())
    is_unk_true = (y_te_true == "Unknown").astype(int)
    known_mask = ~is_unk_true.astype(bool)

    med = np.where(np.isfinite(np.nanmedian(x_tr, axis=0)), np.nanmedian(x_tr, axis=0), 0.0)
    x_tr_i = np.where(np.isfinite(x_tr), x_tr, med)
    x_te_i = np.where(np.isfinite(x_te), x_te, med)

    for base_name, factory in [("Hybrid_HDBSCAN_RF", make_rf), ("Hybrid_HDBSCAN_LGBM", make_lgb)]:
        hyb = HybridHDBSCANClassifier(factory, conf_threshold=0.85).fit(x_tr, y_tr, tr_df["session_id"].to_numpy())
        for thr in [0.75, 0.85, 0.90]:
            hyb.conf_threshold = thr
            pred, _, _, _, comb_s, dens_s = hyb.predict_detailed(x_te, allow_unknown=True)
            is_unk_p = (pred == "Unknown").astype(int)
            exp3_rows.append({
                "unseen_app": unseen_app, "method": f"{base_name}_t{int(thr*100)}",
                "known_acc": accuracy_score(y_te_true[known_mask], pred[known_mask]),
                "unknown_recall": float(is_unk_p[is_unk_true == 1].mean()),
                "unknown_f1": f1_score(is_unk_true, is_unk_p, zero_division=0),
                "overall_macro_f1": f1_score(y_te_true, pred, average="macro", zero_division=0),
                "unknown_auroc": roc_auc_score(is_unk_true, comb_s),
                "density_auroc": roc_auc_score(is_unk_true, dens_s),
            })
            if unseen_app == "VAL" and base_name == "Hybrid_HDBSCAN_RF" and thr == 0.85:
                cm_8_labels = sorted(set(y_tr)) + ["Unknown"]
                cm_8_best = confusion_matrix(y_te_true, pred, labels=cm_8_labels)

    # Đối chứng RF + Softmax Threshold
    le = LabelEncoder().fit(y_tr)
    rf = make_rf().fit(x_tr_i, le.transform(y_tr))
    rf_p = rf.predict_proba(x_te_i)
    rf_maxp = rf_p.max(axis=1)
    rf_guess = le.inverse_transform(rf_p.argmax(axis=1))
    for thr in [0.75, 0.85]:
        pred = np.where(rf_maxp < thr, "Unknown", rf_guess)
        is_unk_p = (pred == "Unknown").astype(int)
        exp3_rows.append({
            "unseen_app": unseen_app, "method": f"RF_Softmax_t{int(thr*100)}",
            "known_acc": accuracy_score(y_te_true[known_mask], pred[known_mask]),
            "unknown_recall": float(is_unk_p[is_unk_true == 1].mean()),
            "unknown_f1": f1_score(is_unk_true, is_unk_p, zero_division=0),
            "overall_macro_f1": f1_score(y_te_true, pred, average="macro", zero_division=0),
            "unknown_auroc": roc_auc_score(is_unk_true, 1.0 - rf_maxp),
            "density_auroc": np.nan,
        })

    # Đối chứng Isolation Forest + RF
    sc = StandardScaler().fit(x_tr_i)
    iso = IsolationForest(n_estimators=200, contamination=0.05, random_state=SEED).fit(sc.transform(x_tr_i))
    iso_score = -iso.score_samples(sc.transform(x_te_i))
    iso_pred = np.where(iso.predict(sc.transform(x_te_i)) == -1, "Unknown", rf_guess)
    is_unk_p = (iso_pred == "Unknown").astype(int)
    exp3_rows.append({
        "unseen_app": unseen_app, "method": "IsolationForest_RF",
        "known_acc": accuracy_score(y_te_true[known_mask], iso_pred[known_mask]),
        "unknown_recall": float(is_unk_p[is_unk_true == 1].mean()),
        "unknown_f1": f1_score(is_unk_true, is_unk_p, zero_division=0),
        "overall_macro_f1": f1_score(y_te_true, iso_pred, average="macro", zero_division=0),
        "unknown_auroc": roc_auc_score(is_unk_true, iso_score),
        "density_auroc": np.nan,
    })

exp3_df = pd.DataFrame(exp3_rows)
exp3_df.to_csv(OUT_DIR / "exp3_openset_loao.csv", index=False)
display(exp3_df.round(4))

# Biểu đồ 3: Ma trận nhầm lẫn 8×8 (Full 7 app + Unknown audit trên VAL unseen)
fig, ax = plt.subplots(figsize=(8.6, 7.0))
im = ax.imshow(cm_8_best, cmap="Blues")
ax.set_xticks(range(len(cm_8_labels)))
ax.set_yticks(range(len(cm_8_labels)))
ax.set_xticklabels(cm_8_labels, rotation=30, ha="right")
ax.set_yticklabels(cm_8_labels)
ax.set_xlabel("Nhãn dự đoán (8 lớp)")
ax.set_ylabel("Nhãn thực tế (VAL bị giấu làm Unknown)")
ax.set_title("Ma trận nhầm lẫn 8 lớp — Hybrid HDBSCAN + RF (t=0.85, 10s)")
vmax = cm_8_best.max()
for i in range(cm_8_best.shape[0]):
    for j in range(cm_8_best.shape[1]):
        val = cm_8_best[i, j]
        ax.text(j, i, f"{val}", ha="center", va="center", color="white" if val > vmax * 0.5 else "#1E293B", fontsize=9)
fig.colorbar(im, ax=ax, shrink=0.82)
plt.tight_layout()
fig.savefig(OUT_DIR / "fig3_confusion_matrix_8class.png", bbox_inches="tight")
plt.show()

# Biểu đồ 4: So sánh Unknown AUROC Across Unseen Apps
fig, ax = plt.subplots(figsize=(9.5, 4.8))
pick = ["Hybrid_HDBSCAN_RF_t85", "Hybrid_HDBSCAN_LGBM_t85", "RF_Softmax_t85", "IsolationForest_RF"]
sub_p = exp3_df[exp3_df["method"].isin(pick)]
apps = ["VAL", "YouTube", "Crave"]
x_pos = np.arange(len(apps))
width = 0.2
p_colors = ["#1E4E8C", "#2A9D8F", "#64748B", "#D97706"]
for k, (mname, c) in enumerate(zip(pick, p_colors)):
    vals = [float(sub_p[(sub_p["unseen_app"] == a) & (sub_p["method"] == mname)]["unknown_auroc"].iloc[0]) for a in apps]
    ax.bar(x_pos + (k - 1.5) * width, vals, width=width, label=mname.replace("_", " "), color=c)
ax.set_xticks(x_pos)
ax.set_xticklabels(["Unseen: VAL\\n(FPS UDP)", "Unseen: YouTube\\n(QUIC+TCP)", "Unseen: Crave\\n(TCP OTT gần Netflix)"])
ax.set_ylim(0, 1.05)
ax.set_ylabel("Unknown Detection AUROC")
ax.set_title("Khả năng phát hiện lớp thứ 8 (Unknown) theo từng loại ứng dụng chưa từng thấy")
ax.legend(fontsize=8.5)
plt.tight_layout()
fig.savefig(OUT_DIR / "fig4_openset_unknown_comparison.png", bbox_inches="tight")
plt.show()"""

CELL_10_CODE = """# === XUẤT & TẢI TRỌN BỘ KẾT QUẢ (CSV + JSON + MODEL + BIỂU ĐỒ 300 DPI) ===
if "Hybrid HDBSCAN + RF" in saved_models:
    joblib.dump(saved_models["Hybrid HDBSCAN + RF"], OUT_DIR / "hybrid_hdbscan_rf_8class_10s.joblib")
if "Hybrid HDBSCAN + LightGBM" in saved_models:
    joblib.dump(saved_models["Hybrid HDBSCAN + LightGBM"], OUT_DIR / "hybrid_hdbscan_lgbm_8class_10s.joblib")

summary_payload = {
    "dataset_events": int(per_sec["event_count"].sum()),
    "dataset_sessions": int(per_sec["session_id"].nunique()),
    "applications": sorted(per_sec["application"].unique().tolist()),
    "n_features": len(FEATURE_COLS),
    "features": FEATURE_COLS,
    "windows_tested": WINDOWS,
    "device": str(DEVICE),
    "best_10s_sota": exp2_df[exp2_df["window_sec"] == 10].iloc[0].to_dict(),
    "best_30s_sota": exp2_df[exp2_df["window_sec"] == 30].iloc[0].to_dict(),
}
(OUT_DIR / "summary.json").write_text(json.dumps(summary_payload, indent=2, default=str, ensure_ascii=False), encoding="utf-8")

zip_path = OUT_DIR.parent / "gavist5g_8class_sota_results.zip"
with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(OUT_DIR.iterdir()):
        zf.write(p, arcname=p.name)
print(f"Created bundle: {zip_path} ({zip_path.stat().st_size / (1024*1024):.2f} MB)")

try:
    from google.colab import files
    files.download(str(zip_path))
except ImportError:
    print("Đang chạy ngoài Colab — file kết quả đã lưu sẵn tại:", zip_path)"""


def main() -> None:
    cells = [
        md_cell(CELL_1_MD),
        code_cell(CELL_2_CODE),
        code_cell(CELL_3_CODE),
        code_cell(CELL_4_CODE),
        code_cell(CELL_5_CODE),
        code_cell(CELL_6_CODE),
        code_cell(CELL_7_CODE),
        code_cell(CELL_8_CODE),
        code_cell(CELL_9_CODE),
        code_cell(CELL_10_CODE),
    ]
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.10.0"},
            "accelerator": "GPU",
        },
        "cells": cells,
    }
    OUT_IPYNB.write_text(json.dumps(notebook, indent=2, ensure_ascii=False), encoding="utf-8")

    # Validate JSON & AST syntax of every Python code cell
    parsed = json.loads(OUT_IPYNB.read_text(encoding="utf-8"))
    code_count = 0
    for idx, cell in enumerate(parsed["cells"]):
        if cell["cell_type"] != "code":
            continue
        code_count += 1
        src = "".join(
            line for line in cell["source"]
            if not line.lstrip().startswith(("%", "!"))
        )
        ast.parse(src, filename=f"cell_{idx}")
    print(f"GENERATED & VALIDATED: {OUT_IPYNB} ({OUT_IPYNB.stat().st_size / 1024:.1f} KB, {len(cells)} cells, {code_count} code cells parsed cleanly).")


if __name__ == "__main__":
    main()
