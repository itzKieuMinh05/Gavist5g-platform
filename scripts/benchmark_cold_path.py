#!/usr/bin/env python3
"""Repeatable benchmark for the GAVIST 5G COLD serving & AI path.

Measures (read-only against Doris and Superset):
1. Host/Docker resource snapshot & dataset profile
2. Reconciliation across Doris fact and aggregate tables
3. Apache Doris OLAP query latency (fact scan vs pre-aggregated tables)
4. Hybrid HDBSCAN + Random Forest speed, routing, and imbalance-aware metrics
5. Superset 9-chart dashboard API latency (uncached vs cached)

Writes structured JSON to benchmark/results/cold_path_<timestamp>.json
and a human-readable summary to benchmark/results/cold_path_latest_summary.md.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
from time import perf_counter
import urllib.request

import hdbscan
import numpy as np
import pandas as pd
import pymysql
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = PROJECT_ROOT / "benchmark" / "results"

# Import shared constants/helpers from run_cold_ml.py without modifying Doris
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
import run_cold_ml as cold_ml


def load_credentials() -> dict[str, str]:
    creds: dict[str, str] = {}
    env_path = PROJECT_ROOT / ".env.credentials"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                creds[k.strip()] = v.strip()
    return creds


def stats_summary(samples_ms: list[float]) -> dict[str, float]:
    arr = np.asarray(samples_ms, dtype=float)
    return {
        "runs": int(len(arr)),
        "mean_ms": round(float(np.mean(arr)), 2),
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "min_ms": round(float(np.min(arr)), 2),
        "max_ms": round(float(np.max(arr)), 2),
    }


def collect_environment() -> dict:
    env = {
        "os": platform.platform(),
        "python": platform.python_version(),
        "host_cpu_count": os.cpu_count(),
        "docker_cpus": None,
        "docker_mem_gib": None,
        "containers": [],
    }
    try:
        out = subprocess.check_output(
            ["docker", "info", "--format", "{{.NCPU}}|{{.MemTotal}}"],
            text=True,
            timeout=10,
        ).strip()
        cpus_s, mem_s = out.split("|", 1)
        env["docker_cpus"] = int(cpus_s)
        env["docker_mem_gib"] = round(int(mem_s) / (1024**3), 2)
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            [
                "docker",
                "compose",
                "stats",
                "--no-stream",
                "--format",
                "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}",
            ],
            cwd=str(PROJECT_ROOT),
            text=True,
            timeout=15,
        ).strip()
        for line in out.splitlines():
            parts = line.split("|")
            if len(parts) == 4:
                env["containers"].append(
                    {
                        "name": parts[0].strip(),
                        "cpu_perc": parts[1].strip(),
                        "mem_usage": parts[2].strip(),
                        "mem_perc": parts[3].strip(),
                    }
                )
    except Exception:
        pass

    return env


def collect_dataset_and_reconciliation(conn) -> tuple[dict, dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*), COALESCE(SUM(traffic_bytes), 0), MIN(event_time), MAX(event_time) "
            "FROM traffic_event_fact"
        )
        fact_rows, fact_bytes, min_ts, max_ts = cur.fetchone()

        cur.execute(
            "SELECT service_category, COUNT(*), SUM(traffic_bytes), AVG(latency_ms), MAX(latency_ms) "
            "FROM traffic_event_fact GROUP BY service_category ORDER BY SUM(traffic_bytes) DESC"
        )
        by_category = [
            {
                "service_category": r[0],
                "events": int(r[1]),
                "event_share_pct": round(100.0 * r[1] / fact_rows, 2) if fact_rows else 0.0,
                "traffic_gb": round(float(r[2]) / 1e9, 3),
                "bytes_share_pct": round(100.0 * float(r[2]) / float(fact_bytes), 2)
                if fact_bytes
                else 0.0,
                "avg_rtt_ms": round(float(r[3]), 2),
                "peak_rtt_ms": round(float(r[4]), 2),
            }
            for r in cur.fetchall()
        ]

        cur.execute(
            "SELECT service_type, service_category, SUM(event_count), SUM(traffic_bytes), "
            "SUM(avg_rtt_ms * event_count) / NULLIF(SUM(event_count), 0), MAX(peak_rtt_ms) "
            "FROM service_summary GROUP BY service_type, service_category ORDER BY SUM(traffic_bytes) DESC"
        )
        by_service = [
            {
                "service_type": r[0],
                "service_category": r[1],
                "events": int(r[2]),
                "traffic_mb": round(float(r[3]) / 1e6, 2),
                "weighted_avg_rtt_ms": round(float(r[4]), 2),
                "peak_rtt_ms": round(float(r[5]), 2),
            }
            for r in cur.fetchall()
        ]

        tables_check = {}
        all_reconciled = True
        for tbl in ("service_summary", "traffic_daily", "traffic_hourly"):
            cur.execute(f"SELECT COUNT(*), SUM(event_count), SUM(traffic_bytes) FROM {tbl}")
            row_cnt, sum_ev, sum_b = cur.fetchone()
            cur.execute(f"SELECT COUNT(*) FROM {tbl} WHERE service_type != TRIM(service_type)")
            padded = int(cur.fetchone()[0])
            ev_delta = int(sum_ev) - int(fact_rows)
            b_delta = round(float(sum_b) - float(fact_bytes), 2)
            ok = (ev_delta == 0) and (abs(b_delta) < 1.0) and (padded == 0)
            all_reconciled = all_reconciled and ok
            tables_check[tbl] = {
                "table_rows": int(row_cnt),
                "sum_event_count": int(sum_ev),
                "sum_traffic_bytes": float(sum_b),
                "event_count_delta": ev_delta,
                "traffic_bytes_delta": b_delta,
                "padded_rows": padded,
                "reconciled": ok,
            }

    dataset_profile = {
        "fact_events": int(fact_rows),
        "fact_traffic_bytes": float(fact_bytes),
        "fact_traffic_gb": round(float(fact_bytes) / 1e9, 3),
        "first_event_time": str(min_ts),
        "last_event_time": str(max_ts),
        "by_category": by_category,
        "by_service": by_service,
    }
    reconciliation = {
        "all_reconciled": all_reconciled,
        "fact_events": int(fact_rows),
        "fact_traffic_bytes": float(fact_bytes),
        "aggregate_tables": tables_check,
    }
    return dataset_profile, reconciliation


def benchmark_doris_olap(conn, runs: int) -> dict:
    workloads = [
        (
            "service_summary_from_fact",
            "fact_scan",
            "SELECT service_type, service_category, SUM(traffic_bytes), AVG(latency_ms), MAX(latency_ms), COUNT(*) "
            "FROM traffic_event_fact GROUP BY service_type, service_category",
        ),
        (
            "service_summary_from_agg",
            "pre_aggregated",
            "SELECT service_type, service_category, SUM(traffic_bytes), "
            "SUM(avg_rtt_ms * event_count) / NULLIF(SUM(event_count), 0), MAX(peak_rtt_ms), SUM(event_count) "
            "FROM service_summary GROUP BY service_type, service_category",
        ),
        (
            "daily_trend_from_fact",
            "fact_scan",
            "SELECT DATE_FORMAT(event_date, '%Y-%m-%d'), service_category, SUM(traffic_bytes), AVG(latency_ms), COUNT(*) "
            "FROM traffic_event_fact GROUP BY 1, 2 ORDER BY 1",
        ),
        (
            "daily_trend_from_agg",
            "pre_aggregated",
            "SELECT DATE_FORMAT(event_date, '%Y-%m-%d'), service_category, SUM(traffic_bytes), "
            "SUM(avg_rtt_ms * event_count) / NULLIF(SUM(event_count), 0), SUM(event_count) "
            "FROM traffic_daily GROUP BY 1, 2 ORDER BY 1",
        ),
        (
            "hourly_trend_from_fact",
            "fact_scan",
            "SELECT DATE_FORMAT(HOURS_ADD(CAST(event_date AS DATETIME), hour_bucket), '%Y-%m-%d %H:00'), "
            "service_category, SUM(traffic_bytes) FROM traffic_event_fact GROUP BY 1, 2 ORDER BY 1",
        ),
        (
            "hourly_trend_from_agg",
            "pre_aggregated",
            "SELECT DATE_FORMAT(HOURS_ADD(CAST(event_date AS DATETIME), hour_bucket), '%Y-%m-%d %H:00'), "
            "service_category, SUM(traffic_bytes) FROM traffic_hourly GROUP BY 1, 2 ORDER BY 1",
        ),
        (
            "ai_latest_metrics_read",
            "ai_serving",
            "SELECT model, accuracy, macro_f1, fit_seconds, train_windows, test_windows "
            "FROM ai_model_metrics WHERE run_id = 'latest'",
        ),
        (
            "ai_latest_cluster_summary_read",
            "ai_serving",
            "SELECT cluster, label_name, window_count, avg_window_mbps, avg_burst_ratio "
            "FROM ai_cluster_summary WHERE run_id = 'latest'",
        ),
        (
            "ai_latest_predictions_page_read",
            "ai_serving",
            "SELECT model, session_id, window_start, actual_label, predicted_label, mean_mbps, max_mbps, burst_ratio "
            "FROM ai_predictions WHERE run_id = 'latest' ORDER BY window_start DESC LIMIT 1000",
        ),
    ]

    results = {}
    with conn.cursor() as cur:
        for name, kind, sql in workloads:
            # 1 warm-up run
            cur.execute(sql)
            warm_rows = cur.fetchall()
            timings_ms = []
            for _ in range(runs):
                t0 = perf_counter()
                cur.execute(sql)
                rows = cur.fetchall()
                timings_ms.append((perf_counter() - t0) * 1000.0)
            results[name] = {
                "kind": kind,
                "result_rows": len(warm_rows),
                **stats_summary(timings_ms),
            }

    speedups = {}
    for label, fact_k, agg_k in [
        ("service_summary", "service_summary_from_fact", "service_summary_from_agg"),
        ("traffic_daily", "daily_trend_from_fact", "daily_trend_from_agg"),
        ("traffic_hourly", "hourly_trend_from_fact", "hourly_trend_from_agg"),
    ]:
        f_ms = results[fact_k]["p50_ms"]
        a_ms = results[agg_k]["p50_ms"]
        speedups[label] = {
            "fact_p50_ms": f_ms,
            "agg_p50_ms": a_ms,
            "speedup_x": round(f_ms / a_ms, 2) if a_ms > 0 else None,
        }

    return {"queries": results, "olap_speedup": speedups}


def benchmark_ml_pipeline(conn, runs: int) -> dict:
    # Measure end-to-end window extraction from Doris
    extract_ms = []
    windows = None
    for _ in range(min(3, runs)):
        t0 = perf_counter()
        windows = cold_ml.load_windows_from_doris(conn)
        extract_ms.append((perf_counter() - t0) * 1000.0)

    assert windows is not None and len(windows) >= 50

    class_counts = windows["label_name"].value_counts().to_dict()
    total_win = len(windows)
    class_balance = {
        k: {"windows": int(v), "share_pct": round(100.0 * v / total_win, 2)}
        for k, v in class_counts.items()
    }

    # Exact session-based 80/20 split from run_cold_ml.py
    rng = random.Random(cold_ml.SEED)
    test_sessions = set()
    for lbl in cold_ml.LABELS:
        sessions = sorted(windows.loc[windows["label_name"] == lbl, "session_id"].unique())
        rng.shuffle(sessions)
        n_test = max(1, min(len(sessions) - 1, round(len(sessions) * 0.20)))
        test_sessions.update(sessions[:n_test])

    is_test = windows["session_id"].isin(test_sessions)
    train_df = windows[~is_test].reset_index(drop=True)
    test_df = windows[is_test].reset_index(drop=True)

    x_train = train_df[cold_ml.FEATURES].to_numpy(dtype=float)
    y_train = train_df["label_name"].to_numpy()
    x_test = test_df[cold_ml.FEATURES].to_numpy(dtype=float)
    y_test = test_df["label_name"].to_numpy()
    x_all = windows[cold_ml.FEATURES].to_numpy(dtype=float)

    rf_fit_ms, rf_pred_test_ms, rf_pred_all_ms = [], [], []
    hyb_fit_ms, hyb_pred_test_ms, hyb_pred_all_ms = [], [], []
    last_rf_pred = None
    last_hyb_pred = None
    last_test_routes = None
    last_all_routes = None
    last_all_clusters = None
    last_approved_rules = None

    for _ in range(runs):
        # 1. Random Forest baseline
        t0 = perf_counter()
        rf_model = RandomForestClassifier(
            n_estimators=30, max_depth=5, random_state=cold_ml.SEED
        ).fit(x_train, y_train)
        rf_fit_t = (perf_counter() - t0) * 1000.0
        rf_fit_ms.append(rf_fit_t)

        t1 = perf_counter()
        rf_pred = rf_model.predict(x_test)
        rf_pred_test_ms.append((perf_counter() - t1) * 1000.0)

        t2 = perf_counter()
        _ = rf_model.predict(x_all)
        rf_pred_all_ms.append((perf_counter() - t2) * 1000.0)

        # 2. Hybrid HDBSCAN + RF
        t3 = perf_counter()
        scaler = StandardScaler().fit(x_train)
        clusterer = hdbscan.HDBSCAN(
            min_cluster_size=cold_ml.MIN_CLUSTER_SIZE,
            min_samples=cold_ml.MIN_SAMPLES,
            prediction_data=True,
        ).fit(scaler.transform(x_train))
        tr_clusters = clusterer.labels_
        tr_strengths = clusterer.probabilities_
        cluster_ids = sorted(set(tr_clusters) - {-1})

        val_rng = random.Random(cold_ml.SEED)
        val_mask = np.zeros(len(train_df), dtype=bool)
        for lbl in cold_ml.LABELS:
            tr_sess = sorted(
                train_df.loc[train_df["label_name"] == lbl, "session_id"].unique()
            )
            if len(tr_sess) >= 2:
                val_rng.shuffle(tr_sess)
                val_mask |= train_df["session_id"].isin(
                    tr_sess[: max(1, len(tr_sess) // 4)]
                )

        approved_rules = {}
        for cid in cluster_ids:
            in_tr = (~val_mask) & (tr_clusters == cid) & (tr_strengths >= cold_ml.MIN_MEMBERSHIP)
            in_va = val_mask & (tr_clusters == cid) & (tr_strengths >= cold_ml.MIN_MEMBERSHIP)
            if in_tr.sum() < cold_ml.MIN_BRANCH_WINDOWS:
                continue
            counts = pd.Series(y_train[in_tr]).value_counts()
            purity = counts.iloc[0] / len(y_train[in_tr])
            rule = None
            if purity >= cold_ml.MIN_TRAIN_PURITY:
                rule = {
                    "kind": "majority_label",
                    "feature_index": None,
                    "threshold": None,
                    "labels": [counts.index[0]],
                }
            elif len(counts) == 2 and in_tr.sum() >= 2 * cold_ml.MIN_BRANCH_WINDOWS:
                stump = DecisionTreeClassifier(
                    max_depth=1,
                    min_samples_leaf=cold_ml.MIN_BRANCH_WINDOWS,
                    random_state=cold_ml.SEED,
                ).fit(x_train[in_tr], y_train[in_tr])
                tree = stump.tree_
                if tree.node_count == 3:
                    lbls = [
                        stump.classes_[tree.value[c, 0].argmax()]
                        for c in (tree.children_left[0], tree.children_right[0])
                    ]
                    if lbls[0] != lbls[1]:
                        rule = {
                            "kind": "one_threshold",
                            "feature_index": int(tree.feature[0]),
                            "threshold": float(tree.threshold[0]),
                            "labels": lbls,
                        }
            if (
                rule
                and in_va.sum() >= cold_ml.MIN_VALIDATION_WINDOWS
                and train_df.loc[in_va, "session_id"].nunique()
                >= cold_ml.MIN_VALIDATION_GROUPS
            ):
                if rule["feature_index"] is None:
                    va_pred = np.full(in_va.sum(), rule["labels"][0])
                else:
                    branches = (
                        x_train[in_va, rule["feature_index"]] > rule["threshold"]
                    ).astype(int)
                    va_pred = np.asarray(rule["labels"], dtype=object)[branches]
                if np.mean(va_pred == y_train[in_va]) >= cold_ml.MIN_VALIDATION_ACCURACY:
                    approved_rules[cid] = rule

        hyb_fit_ms.append(rf_fit_t + (perf_counter() - t3) * 1000.0)

        def predict_hybrid(features: np.ndarray):
            if not cluster_ids:
                clusters = np.full(len(features), -1, dtype=int)
                strengths = np.zeros(len(features))
            else:
                clusters, strengths = hdbscan.approximate_predict(
                    clusterer, scaler.transform(features)
                )
            pred = np.empty(len(features), dtype=object)
            routes = np.full(len(features), "random_forest", dtype="<U16")
            for cid, rule in approved_rules.items():
                elig = (clusters == cid) & (strengths >= cold_ml.MIN_MEMBERSHIP)
                if rule["feature_index"] is None:
                    pred[elig] = rule["labels"][0]
                else:
                    br = (features[elig, rule["feature_index"]] > rule["threshold"]).astype(int)
                    pred[elig] = np.asarray(rule["labels"], dtype=object)[br]
                routes[elig] = rule["kind"]
            is_out = (clusters == -1) & (routes == "random_forest")
            if np.any(is_out):
                probas = rf_model.predict_proba(features[is_out])
                conf = probas.max(axis=1) >= cold_ml.RF_CONFIDENCE_THRESHOLD
                guess = rf_model.classes_[probas.argmax(axis=1)]
                pred[is_out] = np.where(conf, guess, "Unknown")
                routes[is_out] = np.where(conf, "rf_from_outlier", "unknown_outlier")
            fb = routes == "random_forest"
            if np.any(fb):
                pred[fb] = rf_model.predict(features[fb])
            return pred, routes, clusters

        t4 = perf_counter()
        hyb_pred, test_routes, _ = predict_hybrid(x_test)
        hyb_pred_test_ms.append((perf_counter() - t4) * 1000.0)

        t5 = perf_counter()
        _, all_routes, all_clusters = predict_hybrid(x_all)
        hyb_pred_all_ms.append((perf_counter() - t5) * 1000.0)

        last_rf_pred = rf_pred
        last_hyb_pred = hyb_pred
        last_test_routes = test_routes
        last_all_routes = all_routes
        last_all_clusters = all_clusters
        last_approved_rules = approved_rules

    def eval_model(pred_arr, fit_list, pred_test_list, pred_all_list) -> dict:
        rep = classification_report(
            y_test, pred_arr, labels=list(cold_ml.LABELS), output_dict=True, zero_division=0
        )
        cm = confusion_matrix(y_test, pred_arr, labels=list(cold_ml.LABELS))
        fit_s = stats_summary(fit_list)
        pt_s = stats_summary(pred_test_list)
        pa_s = stats_summary(pred_all_list)
        return {
            "accuracy": round(float(np.mean(pred_arr == y_test)), 6),
            "macro_f1": round(
                float(f1_score(y_test, pred_arr, labels=cold_ml.LABELS, average="macro", zero_division=0)),
                6,
            ),
            "per_class": {
                lbl: {
                    "precision": round(float(rep[lbl]["precision"]), 6),
                    "recall": round(float(rep[lbl]["recall"]), 6),
                    "f1": round(float(rep[lbl]["f1-score"]), 6),
                    "support": int(rep[lbl]["support"]),
                }
                for lbl in cold_ml.LABELS
            },
            "confusion_matrix": {
                "Gaming_as_Gaming": int(cm[0, 0]),
                "Gaming_as_Streaming": int(cm[0, 1]),
                "Streaming_as_Gaming": int(cm[1, 0]),
                "Streaming_as_Streaming": int(cm[1, 1]),
            },
            "fit_latency": fit_s,
            "predict_test_latency": pt_s,
            "predict_all_latency": pa_s,
            "inference_throughput_windows_per_sec": round(
                len(x_all) / (pa_s["p50_ms"] / 1000.0), 1
            )
            if pa_s["p50_ms"] > 0
            else None,
        }

    def route_breakdown(routes_arr) -> dict:
        vc = pd.Series(routes_arr).value_counts().to_dict()
        n = len(routes_arr)
        return {
            str(k): {"windows": int(v), "share_pct": round(100.0 * v / n, 2)}
            for k, v in vc.items()
        }

    outlier_count = int(np.sum(last_all_clusters == -1))

    return {
        "total_windows_30s": total_win,
        "train_windows": int(len(train_df)),
        "test_windows": int(len(test_df)),
        "total_sessions": int(windows["session_id"].nunique()),
        "test_sessions": int(len(test_sessions)),
        "class_balance": class_balance,
        "window_extraction_from_doris": stats_summary(extract_ms),
        "approved_hdbscan_rule_clusters": {
            str(k): {"kind": v["kind"], "labels": v["labels"]}
            for k, v in (last_approved_rules or {}).items()
        },
        "hdbscan_outliers_all_windows": {
            "count": outlier_count,
            "share_pct": round(100.0 * outlier_count / total_win, 2),
        },
        "hybrid_routing_test": route_breakdown(last_test_routes),
        "hybrid_routing_all": route_breakdown(last_all_routes),
        "models": {
            "random_forest": eval_model(last_rf_pred, rf_fit_ms, rf_pred_test_ms, rf_pred_all_ms),
            "hybrid_hdbscan_rf": eval_model(
                last_hyb_pred, hyb_fit_ms, hyb_pred_test_ms, hyb_pred_all_ms
            ),
        },
    }


def benchmark_superset_dashboard(creds: dict[str, str], dashboard_id: int, runs: int) -> dict:
    base = "http://localhost:8085"
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

    def api(path, method="GET", body=None, token=None, csrf=None):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if csrf:
            headers["X-CSRFToken"] = csrf
            headers["Referer"] = base + "/"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
        with opener.open(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))

    username = creds.get("SUPERSET_ADMIN_USERNAME", "admin")
    password = creds.get("SUPERSET_ADMIN_PASSWORD", "admin123")
    tok = api(
        "/api/v1/security/login",
        "POST",
        {"username": username, "password": password, "provider": "db"},
    )["access_token"]
    csrf = api("/api/v1/security/csrf_token/", token=tok)["result"]

    dash = api(f"/api/v1/dashboard/{dashboard_id}", token=tok)["result"]
    pos = json.loads(dash["position_json"])
    chart_ids = [
        v["meta"]["chartId"]
        for v in pos.values()
        if isinstance(v, dict) and v.get("type") == "CHART"
    ]

    charts_bench = []
    for cid in chart_ids:
        c = api(f"/api/v1/chart/{cid}", token=tok)["result"]
        params = json.loads(c["params"])
        ds_id = int(params["datasource"].split("__")[0])
        viz = params["viz_type"]

        query_obj = {
            "time_range": params.get("time_range", "No filter"),
            "filters": [
                {"col": f["subject"], "op": f["operator"], "val": f["comparator"]}
                for f in params.get("adhoc_filters", [])
                if f.get("expressionType") == "SIMPLE"
            ],
            "row_limit": params.get("row_limit", 1000),
        }
        if viz == "table" and params.get("query_mode") == "raw":
            query_obj["columns"] = params["all_columns"]
            query_obj["metrics"] = []
            if params.get("order_by_cols"):
                query_obj["orderby"] = [json.loads(o) for o in params["order_by_cols"]]
        else:
            cols = []
            if params.get("x_axis"):
                cols.append(params["x_axis"])
            for g in params.get("groupby", []):
                if g not in cols:
                    cols.append(g)
            query_obj["columns"] = cols
            query_obj["metrics"] = params.get("metrics", [])
            if params.get("metrics"):
                query_obj["orderby"] = [[params["metrics"][0], not params.get("order_desc", True)]]

        def run_mode(force_flag: bool) -> tuple[list[float], int, str]:
            payload = {
                "datasource": {"id": ds_id, "type": "table"},
                "force": force_flag,
                "queries": [query_obj],
                "form_data": params,
                "result_format": "json",
                "result_type": "full",
            }
            samples = []
            last_rows = 0
            last_status = "unknown"
            for _ in range(runs):
                t0 = perf_counter()
                res = api("/api/v1/chart/data", "POST", payload, token=tok, csrf=csrf)
                samples.append((perf_counter() - t0) * 1000.0)
                r0 = res["result"][0]
                last_rows = int(r0.get("rowcount", len(r0.get("data", []))))
                last_status = str(r0.get("status", "unknown"))
            return samples, last_rows, last_status

        uncached_ms, rowcount, status = run_mode(True)
        cached_ms, _, _ = run_mode(False)

        charts_bench.append(
            {
                "chart_id": cid,
                "slice_name": c["slice_name"],
                "viz_type": viz,
                "status": status,
                "rows": rowcount,
                "uncached": stats_summary(uncached_ms),
                "cached": stats_summary(cached_ms),
            }
        )

    return {
        "dashboard_id": dashboard_id,
        "dashboard_title": dash["dashboard_title"],
        "chart_count": len(charts_bench),
        "all_succeeded": all(c["status"] == "success" and c["rows"] > 0 for c in charts_bench),
        "sum_uncached_p50_ms": round(sum(c["uncached"]["p50_ms"] for c in charts_bench), 2),
        "max_uncached_p50_ms": round(max(c["uncached"]["p50_ms"] for c in charts_bench), 2),
        "sum_cached_p50_ms": round(sum(c["cached"]["p50_ms"] for c in charts_bench), 2),
        "max_cached_p50_ms": round(max(c["cached"]["p50_ms"] for c in charts_bench), 2),
        "charts": charts_bench,
    }


def build_markdown_summary(report: dict) -> str:
    env = report["environment"]
    ds = report["dataset_profile"]
    rec = report["reconciliation"]
    olap = report["doris_olap"]
    ml = report["ml_benchmark"]
    sup = report["superset_benchmark"]

    lines = [
        "# Kết quả Benchmark Luồng COLD (Apache Doris · Hybrid AI · Superset)",
        "",
        f"- **Thời điểm đo:** `{report['timestamp']}`",
        f"- **Môi trường:** {env['os']} · Host CPU: `{env['host_cpu_count']}` · Docker: `{env['docker_cpus']}` CPUs / `{env['docker_mem_gib']}` GiB RAM",
        f"- **Quy mô dữ liệu trong Doris:** `{ds['fact_events']:,}` sự kiện (`{ds['fact_traffic_gb']:.3f} GB`), từ `{ds['first_event_time']}` đến `{ds['last_event_time']}`",
        f"- **Đối soát 4 bảng Doris (`fact` = `service_summary` = `traffic_daily` = `traffic_hourly`):** `{'PASS 100%' if rec['all_reconciled'] else 'MISMATCH'}`",
        "",
        "## 1. Tốc độ truy vấn OLAP trên Apache Doris (Bảng gốc vs Bảng tổng hợp)",
        "",
        "| Bài toán truy vấn | Quét `traffic_event_fact` p50 (ms) | Bảng tổng hợp p50 (ms) | Tăng tốc (Speedup) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for tbl, info in olap["olap_speedup"].items():
        lines.append(
            f"| `{tbl}` | {info['fact_p50_ms']:.2f} | {info['agg_p50_ms']:.2f} | **{info['speedup_x']}x** |"
        )

    lines.extend(
        [
            "",
            "## 2. Tốc độ & Độ chính xác Mô hình AI (`random_forest` vs `hybrid_hdbscan_rf`)",
            "",
            f"- Tổng cửa sổ 30s: `{ml['total_windows_30s']:,}` (`train={ml['train_windows']:,}`, `test={ml['test_windows']:,}`, chia theo phiên độc lập).",
            f"- Cân bằng lớp: Gaming `{ml['class_balance']['Gaming']['windows']:,}` ({ml['class_balance']['Gaming']['share_pct']}%) · Streaming `{ml['class_balance']['Streaming']['windows']:,}` ({ml['class_balance']['Streaming']['share_pct']}%).",
            f"- Thời gian trích xuất cửa sổ 30s từ Doris: p50 = `{ml['window_extraction_from_doris']['p50_ms']:.2f} ms`.",
            "",
            "| Mô hình | Accuracy | Macro F1 | F1 (Gaming) | F1 (Streaming) | Fit p50 (ms) | Predict 5.081 win p50 (ms) | Throughput (win/s) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for m_name, m in ml["models"].items():
        lines.append(
            f"| `{m_name}` | {m['accuracy']:.4f} | {m['macro_f1']:.4f} | "
            f"{m['per_class']['Gaming']['f1']:.4f} | {m['per_class']['Streaming']['f1']:.4f} | "
            f"{m['fit_latency']['p50_ms']:.2f} | {m['predict_all_latency']['p50_ms']:.2f} | "
            f"{m['inference_throughput_windows_per_sec']:,.1f} |"
        )

    lines.extend(
        [
            "",
            "### Phân bổ định tuyến Hybrid HDBSCAN + RF (toàn bộ 5.081 cửa sổ)",
            "",
            "| Nhánh định tuyến (`route`) | Số cửa sổ | Tỷ lệ (%) |",
            "| --- | ---: | ---: |",
        ]
    )
    for route, info in ml["hybrid_routing_all"].items():
        lines.append(f"| `{route}` | {info['windows']:,} | {info['share_pct']}% |")

    lines.extend(
        [
            "",
            "## 3. Độ trễ phản hồi 9 biểu đồ Dashboard Superset (API `/api/v1/chart/data`)",
            "",
            f"- Tất cả 9 biểu đồ thành công: `{'PASS (9/9)' if sup['all_succeeded'] else 'FAIL'}`",
            f"- Tổng độ trễ tuần tự (không cache / có cache): `{sup['sum_uncached_p50_ms']:.1f} ms` / `{sup['sum_cached_p50_ms']:.1f} ms`",
            f"- Biểu đồ chậm nhất (critical path, không cache / có cache): `{sup['max_uncached_p50_ms']:.1f} ms` / `{sup['max_cached_p50_ms']:.1f} ms`",
            "",
            "| Biểu đồ | Số dòng | Không cache p50 (ms) | Có cache p50 (ms) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for c in sup["charts"]:
        lines.append(
            f"| {c['slice_name']} | {c['rows']:,} | {c['uncached']['p50_ms']:.2f} | {c['cached']['p50_ms']:.2f} |"
        )

    if env["containers"]:
        lines.extend(
            [
                "",
                "## 4. Mức tiêu thụ tài nguyên Docker (khi chạy COLD Serving: Doris + Superset)",
                "",
                "| Container | CPU % | RAM Usage / Limit | RAM % |",
                "| --- | ---: | --- | ---: |",
            ]
        )
        for ct in env["containers"]:
            lines.append(
                f"| `{ct['name']}` | {ct['cpu_perc']} | {ct['mem_usage']} | {ct['mem_perc']} |"
            )

    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Benchmark GAVIST 5G COLD OLAP, AI, and Superset serving.")
    parser.add_argument("--olap-runs", type=int, default=10, help="Timed runs per Doris OLAP query.")
    parser.add_argument("--ml-runs", type=int, default=5, help="Repeated fit/predict runs for ML models.")
    parser.add_argument("--superset-runs", type=int, default=3, help="Timed runs per Superset chart mode.")
    parser.add_argument("--dashboard-id", type=int, default=1, help="Superset Dashboard ID to benchmark.")
    args = parser.parse_args()

    creds = load_credentials()
    doris_cfg = cold_ml.load_doris_config()

    print("[1/5] Collecting environment & Docker resource stats...")
    env = collect_environment()

    conn = pymysql.connect(**doris_cfg)
    try:
        print("[2/5] Profiling dataset & verifying 4-table Doris reconciliation...")
        dataset_profile, reconciliation = collect_dataset_and_reconciliation(conn)

        print(f"[3/5] Benchmarking Apache Doris OLAP queries ({args.olap_runs} runs each)...")
        doris_olap = benchmark_doris_olap(conn, args.olap_runs)

        print(f"[4/5] Benchmarking Hybrid HDBSCAN + RF ML speed & metrics ({args.ml_runs} runs)...")
        ml_benchmark = benchmark_ml_pipeline(conn, args.ml_runs)
    finally:
        conn.close()

    print(f"[5/5] Benchmarking Superset 9-chart Dashboard API ({args.superset_runs} runs each)...")
    superset_benchmark = benchmark_superset_dashboard(creds, args.dashboard_id, args.superset_runs)

    now = datetime.now()
    report = {
        "timestamp": now.isoformat(timespec="seconds"),
        "scope": "COLD serving & AI benchmark (Apache Doris OLAP + Hybrid HDBSCAN/RF + Superset 9-chart dashboard)",
        "environment": env,
        "dataset_profile": dataset_profile,
        "reconciliation": reconciliation,
        "doris_olap": doris_olap,
        "ml_benchmark": ml_benchmark,
        "superset_benchmark": superset_benchmark,
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    json_path = RESULTS_DIR / f"cold_path_{now:%Y%m%d_%H%M%S}.json"
    md_path = RESULTS_DIR / "cold_path_latest_summary.md"

    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    summary_md = build_markdown_summary(report)
    md_path.write_text(summary_md, encoding="utf-8")

    print(f"\nSaved JSON report: {json_path}")
    print(f"Saved Markdown summary: {md_path}\n")
    print(summary_md)


if __name__ == "__main__":
    main()
