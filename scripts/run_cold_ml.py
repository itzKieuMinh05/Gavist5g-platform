from datetime import datetime
from pathlib import Path
import random
from time import perf_counter
import hdbscan
import numpy as np
import pandas as pd
import pymysql
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATE_FILE = PROJECT_ROOT / ".cold_ml_last_state.txt"

SEED = 42
LABELS = ("Gaming", "Streaming")
FEATURES = ["mean_mbps", "std_mbps", "max_mbps", "p95_mbps", "burst_ratio"]
MIN_CLUSTER_SIZE = 100
MIN_SAMPLES = 15
MIN_MEMBERSHIP = 0.70
MIN_TRAIN_PURITY = 0.99
MIN_VALIDATION_ACCURACY = 0.99
MIN_VALIDATION_WINDOWS = 30
MIN_VALIDATION_GROUPS = 2
MIN_BRANCH_WINDOWS = 15
RF_CONFIDENCE_THRESHOLD = 1.0  # 100% cây đồng thuận mới cứu điểm ngoài cụm (-1)


def load_doris_config() -> dict:
  """Tự động đọc cấu hình Doris từ file .env.credentials của repo."""
  creds = {}
  env_path = PROJECT_ROOT / ".env.credentials"
  if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
      line = line.strip()
      if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        creds[k.strip()] = v.strip()

  return {
      "host": "127.0.0.1",
      "port": 9030,
      "user": creds.get("DORIS_USER", "gavist5g"),
      "password": creds.get("DORIS_PASSWORD", "admin123"),
      "database": creds.get("DORIS_DB", "gavist5g_warehouse"),
      "charset": "utf8mb4",
  }


def ensure_ai_tables(db_config: dict):
  """Tạo 5 bảng ai_* chuẩn theo schema CSV của notebook + 1 bảng lưu chi tiết nhánh HDBSCAN."""
  admin_config = {**db_config, "user": "root", "password": ""}
  ddl_statements = [
      """
        CREATE TABLE IF NOT EXISTS ai_predictions (
            run_id VARCHAR(64),
            model VARCHAR(64),
            session_id VARCHAR(255),
            window_start DATETIME,
            actual_label VARCHAR(32),
            predicted_label VARCHAR(32),
            observed_seconds INT,
            mean_mbps DOUBLE,
            std_mbps DOUBLE,
            max_mbps DOUBLE,
            p95_mbps DOUBLE,
            burst_ratio DOUBLE
        )
        UNIQUE KEY(run_id, model, session_id, window_start)
        DISTRIBUTED BY HASH(session_id) BUCKETS 4
        PROPERTIES ("replication_num" = "1")
        """,
      """
        CREATE TABLE IF NOT EXISTS ai_model_metrics (
            run_id VARCHAR(64),
            model VARCHAR(64),
            accuracy DOUBLE,
            macro_f1 DOUBLE,
            fit_seconds DOUBLE,
            train_windows INT,
            test_windows INT
        )
        UNIQUE KEY(run_id, model)
        DISTRIBUTED BY HASH(model) BUCKETS 1
        PROPERTIES ("replication_num" = "1")
        """,
      """
        CREATE TABLE IF NOT EXISTS ai_confusion_matrix (
            run_id VARCHAR(64),
            model VARCHAR(64),
            actual_label VARCHAR(32),
            predicted_label VARCHAR(32),
            window_count INT
        )
        UNIQUE KEY(run_id, model, actual_label, predicted_label)
        DISTRIBUTED BY HASH(model) BUCKETS 1
        PROPERTIES ("replication_num" = "1")
        """,
      """
        CREATE TABLE IF NOT EXISTS ai_clusters (
            run_id VARCHAR(64),
            session_id VARCHAR(255),
            window_start DATETIME,
            label_name VARCHAR(32),
            cluster INT,
            observed_seconds INT,
            mean_mbps DOUBLE,
            std_mbps DOUBLE,
            max_mbps DOUBLE,
            p95_mbps DOUBLE,
            burst_ratio DOUBLE
        )
        UNIQUE KEY(run_id, session_id, window_start)
        DISTRIBUTED BY HASH(session_id) BUCKETS 4
        PROPERTIES ("replication_num" = "1")
        """,
      """
        CREATE TABLE IF NOT EXISTS ai_cluster_summary (
            run_id VARCHAR(64),
            cluster INT,
            label_name VARCHAR(32),
            window_count INT,
            avg_window_mbps DOUBLE,
            avg_burst_ratio DOUBLE
        )
        UNIQUE KEY(run_id, cluster, label_name)
        DISTRIBUTED BY HASH(cluster) BUCKETS 1
        PROPERTIES ("replication_num" = "1")
        """,
      """
        CREATE TABLE IF NOT EXISTS ai_routing_details (
            run_id VARCHAR(64),
            session_id VARCHAR(255),
            window_start DATETIME,
            application VARCHAR(64),
            actual_label VARCHAR(32),
            rf_prediction VARCHAR(32),
            hybrid_prediction VARCHAR(32),
            route VARCHAR(32),
            cluster INT,
            membership_strength DOUBLE
        )
        UNIQUE KEY(run_id, session_id, window_start)
        DISTRIBUTED BY HASH(session_id) BUCKETS 4
        PROPERTIES ("replication_num" = "1")
        """,
  ]
  admin_conn = pymysql.connect(**admin_config)
  try:
    with admin_conn.cursor() as cur:
      for stmt in ddl_statements:
        cur.execute(stmt)
    admin_conn.commit()
  finally:
    admin_conn.close()


def get_fact_signature(conn) -> str:
  """Lấy tổng số dòng và mốc thời gian mới nhất trong traffic_event_fact để phát hiện cập nhật."""
  with conn.cursor() as cur:
    cur.execute(
        "SELECT COUNT(*), COALESCE(MAX(event_time), '1970-01-01 00:00:00') FROM"
        " traffic_event_fact"
    )
    row_count, max_time = cur.fetchone()
  return f"{row_count}|{max_time}"


def load_windows_from_doris(conn) -> pd.DataFrame:
  """Gom byte theo từng giây trên Doris SQL rồi tính 5 đặc trưng cửa sổ 30 giây."""
  sql = """
    SELECT
        REGEXP_REPLACE(event_id, ':[0-9]+$', '') AS session_id,
        COALESCE(NULLIF(TRIM(service_type), ''), 'Unknown') AS application,
        CASE
            WHEN LOWER(TRIM(service_category)) IN ('online gaming', 'gaming') THEN 'Gaming'
            WHEN LOWER(TRIM(service_category)) IN ('video streaming', 'streaming') THEN 'Streaming'
        END AS label_name,
        DATE_FORMAT(event_time, '%Y-%m-%d %H:%i:%s') AS sec_str,
        SUM(traffic_bytes) * 8.0 / 1000000.0 AS mbps
    FROM traffic_event_fact
    WHERE LOWER(TRIM(service_category)) IN ('online gaming', 'gaming', 'video streaming', 'streaming')
      AND event_time IS NOT NULL
      AND traffic_bytes >= 0
    GROUP BY 1, 2, 3, 4
    """
  df = pd.read_sql(sql, conn)
  if df.empty:
    return df

  df["second"] = pd.to_datetime(df["sec_str"], format="%Y-%m-%d %H:%M:%S")
  df["window_start"] = df["second"].dt.floor("30s")

  grouped = df.groupby(
      ["session_id", "application", "label_name", "window_start"], as_index=False
  ).agg(
      observed_seconds=("mbps", "count"),
      mean_mbps=("mbps", "mean"),
      std_mbps=("mbps", lambda s: float(np.std(s, ddof=0))),
      max_mbps=("mbps", "max"),
      p95_mbps=("mbps", lambda s: float(np.percentile(s, 95))),
  )
  windows = grouped[grouped["observed_seconds"] >= 10].copy()
  windows["burst_ratio"] = np.where(
      windows["mean_mbps"] > 0, windows["max_mbps"] / windows["mean_mbps"], 0.0
  )
  return windows.reset_index(drop=True)


def write_table(
    conn,
    table_name: str,
    df: pd.DataFrame,
    columns: list[str],
    delete_run_id: str | None = None,
):
  if df.empty:
    return
  with conn.cursor() as cur:
    cur.execute(f"SHOW COLUMNS FROM {table_name}")
    existing_cols = {row[0] for row in cur.fetchall()}

  valid_cols = [c for c in columns if c in existing_cols]
  sub = df[valid_cols].copy()
  if "window_start" in sub.columns:
    sub["window_start"] = pd.to_datetime(sub["window_start"]).dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )
  if "updated_at" in sub.columns:
    sub["updated_at"] = pd.to_datetime(sub["updated_at"]).dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

  placeholders = ", ".join(["%s"] * len(valid_cols))
  col_str = ", ".join(valid_cols)
  sql = f"INSERT INTO {table_name} ({col_str}) VALUES ({placeholders})"
  rows = list(sub.itertuples(index=False, name=None))

  with conn.cursor() as cur:
    if delete_run_id and "run_id" in existing_cols:
      cur.execute(
          f"DELETE FROM {table_name} WHERE run_id = %s", (delete_run_id,)
      )
    for i in range(0, len(rows), 2000):
      cur.executemany(sql, rows[i : i + 2000])
  conn.commit()


def run_pipeline(force: bool = False):
  db_config = load_doris_config()
  ensure_ai_tables(db_config)
  conn = pymysql.connect(**db_config)
  try:
    # ensure_ai_tables(conn)
    sig = get_fact_signature(conn)
    if (
        not force
        and STATE_FILE.exists()
        and STATE_FILE.read_text(encoding="utf-8").strip() == sig
    ):
      print(
          f"[{datetime.now():%H:%M:%S}] Dữ liệu traffic_event_fact chưa thay đổi"
          f" ({sig}). Bỏ qua chạy lại ML."
      )
      return

    windows = load_windows_from_doris(conn)
    print(
        f"[{datetime.now():%H:%M:%S}] Đã nạp {len(windows):,} cửa sổ 30s từ"
        " Doris."
    )
    if len(windows) < 50:
      print("Chưa đủ cửa sổ (tối thiểu 50) để huấn luyện mô hình.")
      return

    # Chia tập theo session_id (80% train, 20% test)
    rng = random.Random(SEED)
    test_sessions = set()
    for lbl in LABELS:
      sessions = sorted(
          windows.loc[windows["label_name"] == lbl, "session_id"].unique()
      )
      if len(sessions) < 2:
        raise ValueError(f"Nhãn {lbl} cần ít nhất 2 phiên độc lập trong Doris.")
      rng.shuffle(sessions)
      n_test = max(1, min(len(sessions) - 1, round(len(sessions) * 0.20)))
      test_sessions.update(sessions[:n_test])

    is_test = windows["session_id"].isin(test_sessions)
    train_df = windows[~is_test].reset_index(drop=True)
    test_df = windows[is_test].reset_index(drop=True)

    x_train = train_df[FEATURES].to_numpy(dtype=float)
    y_train = train_df["label_name"].to_numpy()
    x_test = test_df[FEATURES].to_numpy(dtype=float)
    y_test = test_df["label_name"].to_numpy()

    # 1. Random Forest đối chứng
    t0 = perf_counter()
    rf_model = RandomForestClassifier(
        n_estimators=30, max_depth=5, random_state=SEED
    ).fit(x_train, y_train)
    rf_fit_sec = perf_counter() - t0
    rf_pred = rf_model.predict(x_test)

    # 2. HDBSCAN + Duyệt luật gắn nhãn sớm
    t1 = perf_counter()
    scaler = StandardScaler().fit(x_train)
    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=MIN_CLUSTER_SIZE,
        min_samples=MIN_SAMPLES,
        prediction_data=True,
    ).fit(scaler.transform(x_train))
    tr_clusters = clusterer.labels_
    tr_strengths = clusterer.probabilities_
    cluster_ids = sorted(set(tr_clusters) - {-1})

    val_mask = np.zeros(len(train_df), dtype=bool)
    for lbl in LABELS:
      tr_sess = sorted(
          train_df.loc[train_df["label_name"] == lbl, "session_id"].unique()
      )
      if len(tr_sess) >= 2:
        rng.shuffle(tr_sess)
        val_mask |= train_df["session_id"].isin(
            tr_sess[: max(1, len(tr_sess) // 4)]
        )

    approved_rules = {}
    for cid in cluster_ids:
      in_tr = (~val_mask) & (tr_clusters == cid) & (tr_strengths >= MIN_MEMBERSHIP)
      in_va = val_mask & (tr_clusters == cid) & (tr_strengths >= MIN_MEMBERSHIP)
      if in_tr.sum() < MIN_BRANCH_WINDOWS:
        continue
      counts = pd.Series(y_train[in_tr]).value_counts()
      purity = counts.iloc[0] / len(y_train[in_tr])
      rule = None
      if purity >= MIN_TRAIN_PURITY:
        rule = {
            "kind": "majority_label",
            "feature_index": None,
            "threshold": None,
            "labels": [counts.index[0]],
        }
      elif len(counts) == 2 and in_tr.sum() >= 2 * MIN_BRANCH_WINDOWS:
        stump = DecisionTreeClassifier(
            max_depth=1, min_samples_leaf=MIN_BRANCH_WINDOWS, random_state=SEED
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
          and in_va.sum() >= MIN_VALIDATION_WINDOWS
          and train_df.loc[in_va, "session_id"].nunique()
          >= MIN_VALIDATION_GROUPS
      ):
        if rule["feature_index"] is None:
          va_pred = np.full(in_va.sum(), rule["labels"][0])
        else:
          branches = (
              x_train[in_va, rule["feature_index"]] > rule["threshold"]
          ).astype(int)
          va_pred = np.asarray(rule["labels"], dtype=object)[branches]
        if np.mean(va_pred == y_train[in_va]) >= MIN_VALIDATION_ACCURACY:
          approved_rules[cid] = rule
    hybrid_fit_sec = rf_fit_sec + (perf_counter() - t1)

    def predict_hybrid(features: np.ndarray):
      if not cluster_ids:
        clusters, strengths = np.full(
            len(features), -1, dtype=int
        ), np.zeros(len(features))
      else:
        clusters, strengths = hdbscan.approximate_predict(
            clusterer, scaler.transform(features)
        )
      pred = np.empty(len(features), dtype=object)
      routes = np.full(len(features), "random_forest", dtype="<U16")

      for cid, rule in approved_rules.items():
        elig = (clusters == cid) & (strengths >= MIN_MEMBERSHIP)
        if rule["feature_index"] is None:
          pred[elig] = rule["labels"][0]
        else:
          br = (features[elig, rule["feature_index"]] > rule["threshold"]).astype(
              int
          )
          pred[elig] = np.asarray(rule["labels"], dtype=object)[br]
        routes[elig] = rule["kind"]

      is_out = (clusters == -1) & (routes == "random_forest")
      if np.any(is_out):
        probas = rf_model.predict_proba(features[is_out])
        conf = probas.max(axis=1) >= RF_CONFIDENCE_THRESHOLD
        guess = rf_model.classes_[probas.argmax(axis=1)]
        pred[is_out] = np.where(conf, guess, "Unknown")
        routes[is_out] = np.where(conf, "rf_from_outlier", "unknown_outlier")

      fb = routes == "random_forest"
      if np.any(fb):
        pred[fb] = rf_model.predict(features[fb])
      return pred, routes, clusters, strengths

    # 3. Tính metrics và confusion matrix trên tập test
    hyb_pred, _, _, _ = predict_hybrid(x_test)
    now_ts = datetime.now()
    history_run_id = now_ts.strftime("cold_%Y%m%d_%H%M%S")

    metrics_rows, cm_rows = [], []
    for m_name, p_arr, f_sec in [
        ("random_forest", rf_pred, rf_fit_sec),
        ("hybrid_hdbscan_rf", hyb_pred, hybrid_fit_sec),
    ]:
      metrics_rows.append((
          m_name,
          float(np.mean(p_arr == y_test)),
          float(
              f1_score(
                  y_test, p_arr, labels=LABELS, average="macro", zero_division=0
              )
          ),
          float(f_sec),
          len(train_df),
          len(test_df),
          now_ts,
      ))
      mat = confusion_matrix(y_test, p_arr, labels=LABELS)
      for i, act in enumerate(LABELS):
        for j, prd in enumerate(LABELS):
          cm_rows.append((m_name, act, prd, int(mat[i, j])))

    metrics_base = pd.DataFrame(
        metrics_rows,
        columns=[
            "model",
            "accuracy",
            "macro_f1",
            "fit_seconds",
            "train_windows",
            "test_windows",
            "updated_at",
        ],
    )
    cm_base = pd.DataFrame(
        cm_rows,
        columns=["model", "actual_label", "predicted_label", "window_count"],
    )

    # 4. Dự đoán toàn bộ dữ liệu để phục vụ Dashboard Superset
    x_all = windows[FEATURES].to_numpy(dtype=float)
    all_rf_pred = rf_model.predict(x_all)
    all_hyb_pred, all_routes, all_clusters, all_strengths = predict_hybrid(
        x_all
    )

    pred_rf_df = windows.assign(
        model="random_forest", predicted_label=all_rf_pred, route="random_forest"
    )
    pred_hyb_df = windows.assign(
        model="hybrid_hdbscan_rf",
        predicted_label=all_hyb_pred,
        route=all_routes,
    )
    predictions_base = pd.concat(
        [pred_rf_df, pred_hyb_df], ignore_index=True
    ).rename(columns={"label_name": "actual_label"})

    clusters_base = windows.assign(
        cluster=all_clusters, membership_strength=all_strengths
    )
    cluster_summary_base = clusters_base.groupby(
        ["cluster", "label_name"], as_index=False
    ).agg(
        window_count=("session_id", "size"),
        avg_window_mbps=("mean_mbps", "mean"),
        avg_burst_ratio=("burst_ratio", "mean"),
    )
    
    
    routing_base = windows[
        ["session_id", "window_start", "application", "label_name"]
    ].rename(columns={"label_name": "actual_label"})
    routing_base["rf_prediction"] = all_rf_pred
    routing_base["hybrid_prediction"] = all_hyb_pred
    routing_base["route"] = all_routes
    routing_base["cluster"] = all_clusters
    routing_base["membership_strength"] = all_strengths

    # 5. Ghi vào Doris cho cả run_id='latest' (Superset tự động cập nhật) và run_id lịch sử
    for rid, is_latest in [("latest", True), (history_run_id, False)]:
      del_id = "latest" if is_latest else None
      write_table(
          conn,
          "ai_predictions",
          predictions_base.assign(run_id=rid),
          [
              "run_id",
              "model",
              "session_id",
              "window_start",
              "application",
              "actual_label",
              "predicted_label",
              "route",
              "observed_seconds",
              "mean_mbps",
              "std_mbps",
              "max_mbps",
              "p95_mbps",
              "burst_ratio",
          ],
          delete_run_id=del_id,
      )
      write_table(
          conn,
          "ai_model_metrics",
          metrics_base.assign(run_id=rid),
          [
              "run_id",
              "model",
              "accuracy",
              "macro_f1",
              "fit_seconds",
              "train_windows",
              "test_windows",
              "updated_at",
          ],
          delete_run_id=del_id,
      )
      write_table(
          conn,
          "ai_confusion_matrix",
          cm_base.assign(run_id=rid),
          ["run_id", "model", "actual_label", "predicted_label", "window_count"],
          delete_run_id=del_id,
      )
      write_table(
          conn,
          "ai_clusters",
          clusters_base.assign(run_id=rid),
          [
              "run_id",
              "session_id",
              "window_start",
              "application",
              "label_name",
              "cluster",
              "membership_strength",
              "observed_seconds",
              "mean_mbps",
              "std_mbps",
              "max_mbps",
              "p95_mbps",
              "burst_ratio",
          ],
          delete_run_id=del_id,
      )
      write_table(
          conn,
          "ai_cluster_summary",
          cluster_summary_base.assign(run_id=rid),
          [
              "run_id",
              "cluster",
              "label_name",
              "window_count",
              "avg_window_mbps",
              "avg_burst_ratio",
          ],
          delete_run_id=del_id,
      )

    STATE_FILE.write_text(sig, encoding="utf-8")
    print(
        f"[{datetime.now():%H:%M:%S}] Hoàn tất cập nhật Doris (run_id='latest'"
        f" và '{history_run_id}')."
    )
  finally:
    conn.close()


if __name__ == "__main__":
  run_pipeline()