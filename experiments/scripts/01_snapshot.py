"""Fixed SELECT queries only. Freeze a canonical Doris projection without writing to the warehouse."""
from common import *
import pymysql
from contextlib import closing
import re
QUERY="""SELECT event_id,event_time,dataset_scope,service_category,service_type,
traffic_bytes,latency_ms,protocol,connection,country,region,city,org,
kafka_partition,kafka_offset FROM traffic_event_fact"""
SIG="""SELECT COUNT(*),SUM(traffic_bytes),MIN(event_time),MAX(event_time),
COUNT(DISTINCT event_id), SUM(latency_ms) FROM traffic_event_fact"""
def connect():
    keys={}
    for line in (REPO/".env.credentials").read_text(encoding="utf-8-sig").splitlines():
        k,sep,v=line.strip().partition("=")
        if sep and k in {"DORIS_USER","DORIS_PASSWORD"}:
            keys[k]=v.strip().strip("'\"")
    return pymysql.connect(host="127.0.0.1",port=9030,user=keys["DORIS_USER"],
            password=keys["DORIS_PASSWORD"],database="gavist5g_warehouse", charset="utf8mb4",
            connect_timeout=8,read_timeout=240,autocommit=True)
def query(conn, sql):
    assert sql.upper().startswith(("SELECT ","SHOW ")) and ";" not in sql
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()
def main():
    assert not SNAP.exists()
    t=perf_counter()
    with closing(connect()) as conn:
        before=query(conn,SIG)[0]
        print("Doris fact",before)
        schema=query(conn,"SHOW COLUMNS FROM traffic_event_fact")
        prior=query(conn,"SELECT run_id,model,accuracy,macro_f1,train_windows,test_windows FROM ai_model_metrics ORDER BY run_id DESC LIMIT 30")
        print("Prior AI metric rows",len(prior))
        num_preds=query(conn,"SELECT run_id,COUNT(DISTINCT session_id),COUNT(*) FROM ai_predictions GROUP BY run_id ORDER BY run_id DESC LIMIT 30")
        tables=query(conn,"SHOW TABLES")
        print(tables)
        parts=[]
        with conn.cursor(pymysql.cursors.SSCursor) as cur:
            cur.execute(QUERY)
            cols=[c[0] for c in cur.description]
            while block:=cur.fetchmany(30000):
                frame=pd.DataFrame.from_records(block,columns=cols)
                for col in ["dataset_scope","service_type","service_category","country","region","city","org","connection","protocol"]:
                    frame[col]=frame[col].astype("category")
                parts.append(frame)
                if len(parts)%10==0:
                    print("Read",len(parts)*30000,flush=True)
        after=query(conn,SIG)[0]
        assert before==after
    df=pd.concat(parts,ignore_index=True)
    del parts
    assert len(df)==before[0]==before[4] and df.event_id.is_unique
    assert df.traffic_bytes.sum()==before[1]
    assert df.event_time.min()==before[2] and df.event_time.max()==before[3]
    assert np.isclose(df.latency_ms.sum(),before[5])
    assert df.event_id.str.contains(r":\d+$").all()
    pair=df.pop("event_id").str.rsplit(":",n=1,expand=True)
    df["session_id"]=pair[0].astype("category")
    df["seq"]=pair[1].astype("int32")
    for c in ["service_category","service_type","dataset_scope","country","region","city","org","protocol","connection"]:
        df[c]=df[c].astype("category")
    df.sort_values(["session_id","seq"],inplace=True,ignore_index=True)
    assert (df.groupby("session_id",observed=True).cumcount()==df.seq).all()
    assert all(s.is_monotonic_increasing for _,s in df.groupby("session_id",observed=True).event_time)
    df.to_parquet(SNAP,index=False,compression="zstd")
    assert len(facts(["seq"]))==len(df)
    save(DATA/"doris_snapshot.json",dict(source="gavist5g_warehouse.traffic_event_fact",query=QUERY,
        signature_query=SIG,signature_before=list(before),signature_after=list(after),
        schema=[list(r) for r in schema],tables=[x[0] for x in tables],
        ai_runs=[list(r) for r in prior],ai_predictions_summary=[list(r) for r in num_preds],
        created_utc=now(),seconds=perf_counter()-t,content_file=SNAP.name,sha256=sha(SNAP)))
    print(df.groupby(["service_type","dataset_scope"],observed=True).agg(events=("seq","size"),sessions=("session_id","nunique")))
    print("Extracted",len(df),"rows in",round(perf_counter()-t,2),"s")
if __name__=="__main__":
    main()
