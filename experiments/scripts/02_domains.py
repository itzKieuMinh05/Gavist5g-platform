from common import *
from records import manifest
from domains import evaluate_domains
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score
def main():
    guard(2)
    m=manifest()
    legacy=pd.read_parquet(DATA/"legacy_doris_30s.parquet").drop(columns=["application"]).merge(m,on="session_id",validate="m:1")
    dev=legacy[legacy.split=="development"]
    out=evaluate_domains(dev,list(OLD),lambda:RandomForestClassifier(n_estimators=30,max_depth=5,n_jobs=1,random_state=SEED),"legacy_RF_A30")
    csv("domain_baseline.csv",out)
    print(out[out.status=="evaluated"][["domain","unseen_value","task","evaluated_sessions","classes","macro_f1"]].to_string(index=False))
    # Historical diagnostic only. No test-based choice of features, model or split.
    pr=pd.read_parquet(DATA/"legacy_predictions.parquet")
    pr=pr[pr.variant=="benchmark"].merge(m[["session_id","group"]],on="session_id",validate="m:1")
    tr=pr[pr.split=="train"]; te=pr[pr.split=="test"]
    old_rows=[]
    for desc,s in [("legacy_entire_test",te),("legacy_sibling_group_removed_from_scoring",te[~te.group.isin(tr.group)])]:
        for name in ["rf","hybrid"]:
            old_rows.append(dict(analysis=desc,model=name,windows=len(s),sessions=s.session_id.nunique(),
                correct=(s[name]==s.label_name).sum(),accuracy=(s[name]==s.label_name).mean(),
                macro_f1=f1_score(s.label_name,s[name],labels=BINARY,average="macro",zero_division=0)))
    print(pd.DataFrame(old_rows))
    csv("legacy_group_sensitivity.csv",old_rows)
if __name__=="__main__":
    main()
