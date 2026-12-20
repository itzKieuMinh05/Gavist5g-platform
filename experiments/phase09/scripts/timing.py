from study import *
from records import category
import inspect,textwrap,importlib,random,functools,io
from unittest.mock import patch
from threadpoolctl import threadpool_limits
from sklearn.ensemble import RandomForestClassifier
SPECS={"original_RF":(30,"five","binary"),"original_Hybrid":(30,"five","binary"),"fast_binary":(10,"bandwidth","binary"),"fast_application":(30,"bw_time","multiclass"),"offline_application":(60,"full","multiclass"),"online_application":(60,"bw_time","multiclass")}
def legacy(d,x):
    sys.path.insert(0,str(REPO/"scripts"));prod=importlib.import_module("run_cold_ml");sys.path.pop(0)
    src=inspect.getsource(prod.run_pipeline);part=textwrap.dedent(src[src.index("    # 1. Random Forest"):src.index("    # 3.")])
    assert "write_table" not in part and "conn." not in part
    namespace={**vars(prod),"x_train":x,"train_df":d.assign(label_name=d.category).reset_index(drop=True),"y_train":d.category.to_numpy(),"x_test":x[:1],"rng":random.Random(SEED)}
    with patch.object(prod.hdbscan,"HDBSCAN",functools.partial(prod.hdbscan.HDBSCAN,core_dist_n_jobs=1)):
        exec(part,namespace)
    return namespace
def worker(name):
    proc=psutil.Process();core=proc.cpu_affinity()[0];proc.cpu_affinity([core])
    w,b,task=SPECS[name];d=versions(frame(w),"V2");d=d[(d.cv_fold!=0)&(d.obs>=(threshold(w) if name.startswith("original") else 1))]
    sec=pd.read_parquet(DATA/"seconds_development.parquet");m=manifest();ids=m[(m.split=="development")&(m.cv_fold.astype(str)=="0")].session_id
    xs=[];rs=[];ys=[]
    for sid,g in sec[sec.session_id.isin(ids)].groupby("session_id"):
        _,x,r,_=align(g,60);mask=(np.isfinite(x[:,:30]).sum(1)>=10)&(np.isfinite(x[:,:10]).sum(1)>0)
        xs.extend(x[mask,:w]);rs.extend(r[mask,:w]);ys.extend([m.set_index("session_id").loc[sid,"application"]]*mask.sum())
    xs=np.asarray(xs);rs=np.asarray(rs);ys=category(ys) if task=="binary" else np.asarray(ys)
    ind=[names.index(n) for n in blocks[b]]
    def extract(x,r):
        if b=="five":return compute(x,r,"A")
        if b=="bandwidth":return compute(x,r,"AB")
        # Same extractor used in research. Conservative timing for subsets.
        vals=np.column_stack([compute(x,r),1-np.isfinite(x).mean(1)])
        vals[vals[:,0]==0,4]=np.nan;vals[vals[:,0]==0,names.index("cv_mbps")]=np.nan
        return vals[:,ind]
    X=d[blocks[b]].to_numpy();target=d.category.to_numpy() if task=="binary" else d.application.to_numpy()
    opt=GRID["XGBoost"][0] if name=="fast_binary" else rf
    fits=[]
    for _ in range(3):
        st=perf_counter()
        if name=="original_RF":
            model=RandomForestClassifier(n_estimators=30,max_depth=5,random_state=42,n_jobs=1).fit(X,target);predict=model.predict
        elif name=="original_Hybrid":
            n=legacy(d,X);model=(n["rf_model"],n["scaler"],n["clusterer"],n["approved_rules"]);predict=lambda x:n["predict_hybrid"](x)[0]
        else:
            model=fit(X,target,"XGBoost" if name=="fast_binary" else "RF",opt);predict=model.predict
        fits.append(perf_counter()-st)
    bio=io.BytesIO();joblib.dump(model,bio,compress=3);nbytes=bio.tell();yhat=predict(extract(xs,rs));rng=np.random.default_rng(42)
    rows=[];res=[]
    for size in [1,128]:
        for stage in ["extract","predict","combined"]:
            measurements=[];cpu_start=time_cpu();wall=perf_counter()
            for j in range(75 if size==1 else 30):
                idx=rng.choice(len(xs),size=size,replace=False);a=xs[idx];r=rs[idx];z=extract(a,r) if stage=="predict" else None
                st=perf_counter()
                if stage=="extract":outval=extract(a,r)
                elif stage=="predict":outval=predict(z)
                else:outval=predict(extract(a,r))
                ms=(perf_counter()-st)*1000
                if stage!="extract":assert np.array_equal(outval,yhat[idx])
                if j>=5:measurements.append(ms)
            mean=np.mean(measurements);p50,p95,p99=np.percentile(measurements,[50,95,99])
            rows.append(dict(model=name,w=w,task=task,stage=stage,batch=size,repeats=len(measurements),mean_ms=mean,sd_ms=np.std(measurements,ddof=1),p50_ms=p50,p95_ms=p95,p99_ms=p99,throughput=size*1000/mean,observation_s=w,local_total_p50_ms=w*1000+p50 if stage=="combined" else np.nan))
            res.append(dict(model=name,batch=size,stage=stage,cpu_pct_including_harness=(time_cpu()-cpu_start)/(perf_counter()-wall)*100,peak_process_mib=proc.memory_info().peak_wset/2**20,artifact_bytes=nbytes,train_mean_s=np.mean(fits),train_sd_s=np.std(fits,ddof=1),train_median_s=np.median(fits),logical_cpu=core,windows=len(xs),accuracy=(yhat==ys).mean(),macro_f1=score(ys,yhat),coverage=(yhat!="Unknown").mean()))
    pd.DataFrame(rows).to_csv(P/"logs"/(name+"_lat.csv"),index=False,mode="x");pd.DataFrame(res).to_csv(P/"logs"/(name+"_res.csv"),index=False,mode="x")
def time_cpu():
    import time
    return time.process_time()
if __name__=="__main__":
    if len(sys.argv)>1:
        with threadpool_limits(1):worker(sys.argv[1])
    else:
        for name in SPECS:
            subprocess.run([sys.executable,"-B",__file__,name],check=True);print("I",name,flush=True)
        lat=pd.concat([pd.read_csv(p) for p in (P/"logs").glob("*_lat.csv")]);res=pd.concat([pd.read_csv(p) for p in (P/"logs").glob("*_res.csv")])
        out("performance_benchmark",lat.merge(res,on=["model","stage","batch"]));out("inference_latency",lat[lat.stage=="predict"]);out("feature_extraction_benchmark",lat[lat.stage=="extract"]);out("model_resource_comparison",res)
