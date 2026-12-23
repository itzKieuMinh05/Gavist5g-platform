#!/usr/bin/env python3
"""Local verification of the upgraded 8-class (7 apps + Unknown) Hybrid HDBSCAN + RF pipeline.

Runs:
1. Window ablation across [5, 10, 15, 30, 60] seconds (both 7-class App & 3-class QoS)
   comparing Hybrid HDBSCAN+RF, RandomForest, and HistGradientBoosting.
2. Open-Set Leave-One-App-Out tests (hold out Crave as Unknown, then VAL as Unknown)
   comparing Hybrid HDBSCAN+RF vs RF+Threshold vs IsolationForest+RF.
Writes structured JSON to d:\BTL\Bigdata\experiments\local_baseline_results.json.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import random
from time import perf_counter
import warnings

import hdbscan
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

EXPERIMENTS_DIR = Path(__file__).resolve().parent
DATA_PATH = EXPERIMENTS_DIR / "gavist5g_per_second_914k.csv.gz"
OUT_JSON = EXPERIMENTS_DIR / "local_baseline_results.json"

SEED = 42
WINDOWS = [5, 10, 15, 30, 60]
MIN_OBS_MAP = {5: 3, 10: 4, 15: 5, 30: 10, 60: 20}

FEATURE_COLS = [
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
    "pkt_len_mean",
    "pkt_len_std",
    "pkt_len_max",
    "artt_mean",
    "artt_std",
    "artt_p95",
    "artt_jitter",
    "udp_ratio",
    "events_per_sec",
]


def build_window_features(per_sec: pd.DataFrame, window_sec: int) -> pd.DataFrame:
    df = per_sec.copy()
    df["window_id"] = (df["second_ts"] // window_sec).astype("int64")
    df["mbps"] = df["total_bytes"] * 8.0 / 1e6
    df["ul_mbps"] = df["uplink_bytes"] * 8.0 / 1e6
    df["sec_artt_mean"] = np.where(df["artt_count"] > 0, df["artt_sum"] / np.maximum(df["artt_count"], 1), np.nan)

    group_cols = ["session_id", "scope", "category", "application", "qos_profile", "window_id"]
    min_obs = MIN_OBS_MAP.get(window_sec, max(3, math.ceil(window_sec / 3)))

    # Filter to valid windows BEFORE quantile/jitter aggregations for ~10x speedup
    counts = df.groupby(group_cols, sort=False)["second_ts"].transform("count")
    df = df[counts >= min_obs].sort_values(["session_id", "window_id", "second_ts"])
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

    return w.reset_index(drop=True)


def stratified_session_split(df: pd.DataFrame, label_col: str, test_frac: float = 0.20, seed: int = SEED):
    rng = random.Random(seed)
    test_sessions = set()
    for lbl in sorted(df[label_col].unique()):
        sessions = sorted(df.loc[df[label_col] == lbl, "session_id"].unique())
        rng.shuffle(sessions)
        n_test = max(2, min(len(sessions) - 2, round(len(sessions) * test_frac))) if len(sessions) >= 4 else max(1, len(sessions) // 4)
        test_sessions.update(sessions[:n_test])
    is_test = df["session_id"].isin(test_sessions)
    return df[~is_test].reset_index(drop=True), df[is_test].reset_index(drop=True)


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
        rf_conf_threshold: float = 0.75,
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
        self.rf_conf_threshold = rf_conf_threshold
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

        self.base_clf_ = self.base_clf_factory()
        self.base_clf_.fit(x_imp, y)
        self.classes_ = np.asarray(self.base_clf_.classes_, dtype=object)

        # Stratified subsample strictly for HDBSCAN density tree if train set > max_cluster_fit
        if len(x_imp) > self.max_cluster_fit:
            np_rng = np.random.default_rng(self.seed)
            keep_idx = []
            for lbl in sorted(set(y)):
                lbl_idx = np.flatnonzero(y == lbl)
                take = max(1, int(round(self.max_cluster_fit * len(lbl_idx) / len(x_imp))))
                take = min(take, len(lbl_idx))
                keep_idx.append(np_rng.choice(lbl_idx, size=take, replace=False))
            fit_idx = np.sort(np.concatenate(keep_idx))
        else:
            fit_idx = np.arange(len(x_imp))

        x_c = x_imp[fit_idx]
        y_c = y[fit_idx]
        s_c = sessions[fit_idx]

        self.scaler_ = StandardScaler().fit(x_c)
        x_scaled = self.scaler_.transform(x_c)
        eff_mcs = max(25, min(self.min_cluster_size, len(x_c) // 25))
        self.clusterer_ = hdbscan.HDBSCAN(
            min_cluster_size=eff_mcs,
            min_samples=min(self.min_samples, eff_mcs),
            prediction_data=True,
            core_dist_n_jobs=-1,
        ).fit(x_scaled)
        tr_clusters = self.clusterer_.labels_
        tr_strengths = self.clusterer_.probabilities_
        self.cluster_ids_ = sorted(set(tr_clusters) - {-1})

        # Internal validation split by session_id for early-exit rule approval
        rng = random.Random(self.seed + 1)
        val_mask = np.zeros(len(y_c), dtype=bool)
        for lbl in sorted(set(y_c)):
            lbl_sess = sorted(set(s_c[y_c == lbl]))
            if len(lbl_sess) >= 2:
                rng.shuffle(lbl_sess)
                n_val = max(1, len(lbl_sess) // 4)
                val_mask |= np.isin(s_c, lbl_sess[:n_val])

        self.approved_rules_ = {}
        for cid in self.cluster_ids_:
            in_tr = (~val_mask) & (tr_clusters == cid) & (tr_strengths >= self.min_membership)
            in_va = val_mask & (tr_clusters == cid) & (tr_strengths >= self.min_membership)
            if int(in_tr.sum()) < 15:
                continue
            counts = pd.Series(y_c[in_tr]).value_counts()
            purity = float(counts.iloc[0]) / float(counts.sum())
            if purity < self.min_train_purity:
                continue
            if int(in_va.sum()) < self.min_val_windows:
                continue
            if len(set(s_c[in_va])) < self.min_val_groups:
                continue
            val_acc = float(np.mean(y_c[in_va] == counts.index[0]))
            if val_acc >= self.min_val_acc:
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

        # Continuous anomaly score: higher = more likely Unknown
        unknown_score = np.zeros(len(x_imp), dtype=float)

        need_clf = ~early_mask
        if np.any(need_clf):
            probas = self.base_clf_.predict_proba(x_imp[need_clf])
            max_p = probas.max(axis=1)
            guess = self.classes_[probas.argmax(axis=1)]
            need_idx = np.flatnonzero(need_clf)
            is_out_sub = clusters[need_clf] == -1

            # Score boosts uncertainty for HDBSCAN -1 outliers
            sub_score = np.where(is_out_sub, 1.0 - max_p + 0.5 * (1.0 - strengths[need_clf]), 0.35 * (1.0 - max_p))
            unknown_score[need_idx] = np.clip(sub_score, 0.0, 1.5)

            if allow_unknown:
                flag_unk = is_out_sub & (max_p < self.rf_conf_threshold)
                preds[need_idx] = np.where(flag_unk, "Unknown", guess)
                routes[need_idx] = np.where(
                    flag_unk,
                    "unknown_outlier",
                    np.where(is_out_sub, "clf_from_outlier", "base_clf"),
                )
            else:
                preds[need_idx] = guess
                routes[need_idx] = np.where(is_out_sub, "clf_from_outlier", "base_clf")

        return preds, routes, clusters, strengths, unknown_score


def make_rf():
    return RandomForestClassifier(n_estimators=100, max_depth=12, class_weight="balanced", random_state=SEED, n_jobs=-1)


def make_hgb():
    return HistGradientBoostingClassifier(max_iter=150, max_depth=8, learning_rate=0.08, random_state=SEED)


def eval_window_ablation(per_sec: pd.DataFrame) -> dict:
    results = {}
    for wsec in WINDOWS:
        wdf = build_window_features(per_sec, wsec)
        train_df, test_df = stratified_session_split(wdf, "application", test_frac=0.20, seed=SEED)
        x_tr = train_df[FEATURE_COLS].to_numpy(dtype=float)
        x_te = test_df[FEATURE_COLS].to_numpy(dtype=float)

        med = np.nanmedian(x_tr, axis=0)
        med = np.where(np.isfinite(med), med, 0.0)
        x_tr_imp = np.where(np.isfinite(x_tr), x_tr, med)
        x_te_imp = np.where(np.isfinite(x_te), x_te, med)

        entry = {
            "total_windows": int(len(wdf)),
            "train_windows": int(len(train_df)),
            "test_windows": int(len(test_df)),
            "tasks": {},
        }
        for task_name, col in [("app_7class", "application"), ("qos_3class", "qos_profile")]:
            y_tr = train_df[col].to_numpy()
            y_te = test_df[col].to_numpy()
            task_res = {}

            # 1. Hybrid HDBSCAN + RF (7+1 / 3+1 closed-set + unknown audit)
            t0 = perf_counter()
            hyb = HybridHDBSCANClassifier(make_rf, min_cluster_size=80, rf_conf_threshold=0.75)
            hyb.fit(x_tr, y_tr, train_df["session_id"].to_numpy())
            hyb_fit = perf_counter() - t0

            t1 = perf_counter()
            hyb_pred_closed, routes_c, _, _, _ = hyb.predict_detailed(x_te, allow_unknown=False)
            hyb_inf = (perf_counter() - t1) * 1000.0 / max(1, len(x_te))
            hyb_pred_open, routes_o, _, _, _ = hyb.predict_detailed(x_te, allow_unknown=True)
            unk_count = int(np.sum(hyb_pred_open == "Unknown"))
            early_pct = float(100.0 * np.mean(routes_o == "early_exit"))
            task_res["hybrid_hdbscan_rf"] = {
                "acc_closed": round(float(accuracy_score(y_te, hyb_pred_closed)), 4),
                "f1_closed": round(float(f1_score(y_te, hyb_pred_closed, average="macro")), 4),
                "acc_with_unknown_reject": round(float(accuracy_score(y_te, hyb_pred_open)), 4),
                "unknown_flagged_test": unk_count,
                "unknown_flagged_pct": round(100.0 * unk_count / len(x_te), 2),
                "early_exit_pct": round(early_pct, 2),
                "approved_clusters": {str(k): v for k, v in hyb.approved_rules_.items()},
                "n_clusters": len(hyb.cluster_ids_),
                "fit_sec": round(hyb_fit, 3),
                "inf_ms_per_win": round(hyb_inf, 4),
            }

            # 2. Random Forest baseline
            t0 = perf_counter()
            rf = make_rf().fit(x_tr_imp, y_tr)
            rf_fit = perf_counter() - t0
            t1 = perf_counter()
            rf_pred = rf.predict(x_te_imp)
            rf_inf = (perf_counter() - t1) * 1000.0 / max(1, len(x_te))
            task_res["random_forest"] = {
                "acc": round(float(accuracy_score(y_te, rf_pred)), 4),
                "f1": round(float(f1_score(y_te, rf_pred, average="macro")), 4),
                "fit_sec": round(rf_fit, 3),
                "inf_ms_per_win": round(rf_inf, 4),
            }

            # 3. HistGradientBoosting baseline
            t0 = perf_counter()
            hgb = make_hgb().fit(x_tr_imp, y_tr)
            hgb_fit = perf_counter() - t0
            t1 = perf_counter()
            hgb_pred = hgb.predict(x_te_imp)
            hgb_inf = (perf_counter() - t1) * 1000.0 / max(1, len(x_te))
            task_res["hist_gbdt"] = {
                "acc": round(float(accuracy_score(y_te, hgb_pred)), 4),
                "f1": round(float(f1_score(y_te, hgb_pred, average="macro")), 4),
                "fit_sec": round(hgb_fit, 3),
                "inf_ms_per_win": round(hgb_inf, 4),
            }

            entry["tasks"][task_name] = task_res

        results[f"{wsec}s"] = entry
        app_t = entry["tasks"]["app_7class"]
        qos_t = entry["tasks"]["qos_3class"]
        print(
            f"[Window {wsec:2d}s | n={len(wdf):5d}] "
            f"7-App: Hyb={app_t['hybrid_hdbscan_rf']['acc_closed']:.4f} (early={app_t['hybrid_hdbscan_rf']['early_exit_pct']:5.1f}%, unk={app_t['hybrid_hdbscan_rf']['unknown_flagged_pct']:4.1f}%) "
            f"RF={app_t['random_forest']['acc']:.4f} HGB={app_t['hist_gbdt']['acc']:.4f} | "
            f"3-QoS: Hyb={qos_t['hybrid_hdbscan_rf']['acc_closed']:.4f} HGB={qos_t['hist_gbdt']['acc']:.4f}"
        )
    return results


def eval_openset_loao(per_sec: pd.DataFrame, window_sec: int = 10) -> dict:
    wdf = build_window_features(per_sec, window_sec)
    out = {}
    for unseen_app in ["Crave", "VAL"]:
        known_df = wdf[wdf["application"] != unseen_app].reset_index(drop=True)
        unseen_df = wdf[wdf["application"] == unseen_app].reset_index(drop=True)
        tr_known, te_known = stratified_session_split(known_df, "application", test_frac=0.20, seed=SEED)
        te_all = pd.concat([te_known, unseen_df], ignore_index=True)

        x_tr = tr_known[FEATURE_COLS].to_numpy(dtype=float)
        y_tr = tr_known["application"].to_numpy()
        x_te = te_all[FEATURE_COLS].to_numpy(dtype=float)
        y_te_true = np.where(te_all["application"].to_numpy() == unseen_app, "Unknown", te_all["application"].to_numpy())
        is_unk_true = (y_te_true == "Unknown").astype(int)
        known_mask = ~is_unk_true.astype(bool)

        med = np.nanmedian(x_tr, axis=0)
        med = np.where(np.isfinite(med), med, 0.0)
        x_tr_imp = np.where(np.isfinite(x_tr), x_tr, med)
        x_te_imp = np.where(np.isfinite(x_te), x_te, med)

        app_res = {"window_sec": window_sec, "known_test": int(known_mask.sum()), "unseen_test": int(is_unk_true.sum()), "methods": {}}

        # Hybrid HDBSCAN + RF with threshold sweep
        hyb = HybridHDBSCANClassifier(make_rf, min_cluster_size=80, rf_conf_threshold=0.75)
        hyb.fit(x_tr, y_tr, tr_known["session_id"].to_numpy())
        for thr in [0.65, 0.75, 0.85, 0.90]:
            hyb.rf_conf_threshold = thr
            pred, routes, clusters, _, unk_score = hyb.predict_detailed(x_te, allow_unknown=True)
            is_unk_pred = (pred == "Unknown").astype(int)
            app_res["methods"][f"hybrid_hdbscan_rf_t{int(thr*100)}"] = {
                "known_acc": round(float(accuracy_score(y_te_true[known_mask], pred[known_mask])), 4),
                "unknown_recall": round(float(is_unk_pred[is_unk_true == 1].mean()), 4),
                "unknown_precision": round(float(is_unk_true[is_unk_pred == 1].mean()) if is_unk_pred.sum() else 0.0, 4),
                "unknown_f1": round(float(f1_score(is_unk_true, is_unk_pred, zero_division=0)), 4),
                "overall_macro_f1": round(float(f1_score(y_te_true, pred, average="macro", zero_division=0)), 4),
                "unknown_auroc": round(float(roc_auc_score(is_unk_true, unk_score)), 4),
            }

        # RF + Softmax Threshold
        rf = make_rf().fit(x_tr_imp, y_tr)
        rf_p = rf.predict_proba(x_te_imp)
        rf_maxp = rf_p.max(axis=1)
        rf_guess = rf.classes_[rf_p.argmax(axis=1)]
        for thr in [0.75, 0.85]:
            pred = np.where(rf_maxp < thr, "Unknown", rf_guess)
            is_unk_pred = (pred == "Unknown").astype(int)
            app_res["methods"][f"rf_softmax_t{int(thr*100)}"] = {
                "known_acc": round(float(accuracy_score(y_te_true[known_mask], pred[known_mask])), 4),
                "unknown_recall": round(float(is_unk_pred[is_unk_true == 1].mean()), 4),
                "unknown_f1": round(float(f1_score(is_unk_true, is_unk_pred, zero_division=0)), 4),
                "overall_macro_f1": round(float(f1_score(y_te_true, pred, average="macro", zero_division=0)), 4),
                "unknown_auroc": round(float(roc_auc_score(is_unk_true, 1.0 - rf_maxp)), 4),
            }

        # Isolation Forest + RF
        scaler = StandardScaler().fit(x_tr_imp)
        iso = IsolationForest(n_estimators=200, contamination=0.05, random_state=SEED).fit(scaler.transform(x_tr_imp))
        iso_raw = -iso.score_samples(scaler.transform(x_te_imp))
        iso_pred = np.where(iso.predict(scaler.transform(x_te_imp)) == -1, "Unknown", rf_guess)
        is_unk_pred = (iso_pred == "Unknown").astype(int)
        app_res["methods"]["isolation_forest_rf"] = {
            "known_acc": round(float(accuracy_score(y_te_true[known_mask], iso_pred[known_mask])), 4),
            "unknown_recall": round(float(is_unk_pred[is_unk_true == 1].mean()), 4),
            "unknown_f1": round(float(f1_score(is_unk_true, is_unk_pred, zero_division=0)), 4),
            "overall_macro_f1": round(float(f1_score(y_te_true, iso_pred, average="macro", zero_division=0)), 4),
            "unknown_auroc": round(float(roc_auc_score(is_unk_true, iso_raw)), 4),
        }

        out[unseen_app] = app_res
        print(f"\n[Open-Set LOAO Unseen={unseen_app} | window={window_sec}s | known={known_mask.sum()}, unseen={is_unk_true.sum()}]")
        for mname, mvals in app_res["methods"].items():
            print(
                f"  {mname:24s} known_acc={mvals['known_acc']:.4f} "
                f"unk_rec={mvals['unknown_recall']:.4f} unk_f1={mvals['unknown_f1']:.4f} "
                f"macro_f1={mvals['overall_macro_f1']:.4f} auroc={mvals['unknown_auroc']:.4f}"
            )
    return out


def main() -> None:
    print(f"Loading {DATA_PATH} ...")
    per_sec = pd.read_csv(DATA_PATH)
    print(f"Loaded {len(per_sec):,} per-second rows, {per_sec['session_id'].nunique()} sessions, {int(per_sec['event_count'].sum()):,} total events.\n")

    print("=== 1. WINDOW ABLATION (5s, 10s, 15s, 30s, 60s) ===")
    ablation = eval_window_ablation(per_sec)

    print("\n=== 2. OPEN-SET 8TH-CLASS (UNKNOWN) LEAVE-ONE-APP-OUT ===")
    openset = eval_openset_loao(per_sec, window_sec=10)

    payload = {
        "dataset": {
            "per_second_rows": int(len(per_sec)),
            "total_events": int(per_sec["event_count"].sum()),
            "sessions": int(per_sec["session_id"].nunique()),
            "applications": sorted(per_sec["application"].unique().tolist()),
            "n_features": len(FEATURE_COLS),
            "features": FEATURE_COLS,
        },
        "window_ablation": ablation,
        "openset_loao_10s": openset,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved local baseline summary to {OUT_JSON}")


if __name__ == "__main__":
    main()
