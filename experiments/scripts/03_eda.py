from common import *
from records import manifest
from signals import features,inputs
from charts import *
def main():
    guard(3)
    m=manifest().query("split=='development'")
    f=facts()
    f=f[f.session_id.isin(m.session_id)].copy()
    sec=pd.read_parquet(DATA/"seconds_development.parquet")
    assert len(f)==sec.n_events.sum()
    sec["mbps"]=sec.traffic_bytes*8/1e6
    inv=pd.read_csv(RESULTS/"dataset_inventory.csv")
    session=inv[inv.session_id.isin(m.session_id)].copy().merge(
        sec.groupby("session_id",as_index=False).agg(
        mean_mbps=("mbps","mean"),median_mbps=("mbps","median"),p95_mbps=("mbps",lambda s:s.quantile(.95)),
        median_second_rtt_ms=("rtt","median"),mean_second_rtt_ms=("rtt","mean"),
        p95_second_rtt_ms=("rtt",lambda s:s.quantile(.95))),on="session_id",validate="1:1")
    session["observed_fraction"]=session.observed_seconds/session.duration_s
    session["duration_min"]=session.duration_s/60
    session["bytes_per_elapsed_s"]=session.traffic_bytes/session.duration_s
    session=session[["session_id","application","scope","events","duration_min","observed_seconds","observed_fraction",
          "mean_mbps","median_mbps","p95_mbps","median_second_rtt_ms","mean_second_rtt_ms","p95_second_rtt_ms","bytes_per_elapsed_s"]]
    csv("eda_sessions.csv",session)
    k=["session_id","event_time","protocol","org","country","city","region","connection","traffic_bytes","latency_ms"]
    f["dup_projection"]=f.duplicated(k)
    events=f.groupby("service_type",observed=True).agg(events=("seq","size"),bytes=("traffic_bytes","sum"),
        event_bytes_median=("traffic_bytes","median"),event_bytes_p95=("traffic_bytes",lambda s:s.quantile(.95)),
        zero_length=("traffic_bytes",lambda s:(s==0).sum()),missing_rtt=("latency_ms",lambda s:s.isna().sum()),
        rtt_ms_median=("latency_ms","median"),rtt_ms_mean=("latency_ms","mean"),rtt_ms_p95=("latency_ms",lambda s:s.quantile(.95)),
        repeated_projection=("dup_projection","sum")).reset_index().rename(columns={"service_type":"application"})
    events["share_events"]=events.events/len(f)
    sm=session.groupby("application").agg(sessions=("session_id","size"),median_minutes=("duration_min","median"),
        median_observed_fraction=("observed_fraction","median"),median_session_mean_mbps=("mean_mbps","median"),
        median_session_rtt_ms=("median_second_rtt_ms","median"),mean_mbps_q25=("mean_mbps",lambda s:s.quantile(.25)),
        mean_mbps_q75=("mean_mbps",lambda s:s.quantile(.75))).reset_index()
    csv("eda_applications.csv",events.merge(sm,on="application"))
    missing=[]
    for c in f.columns:
        if c!="dup_projection":
            missing.append(dict(column=c,n=len(f),missing=f[c].isna().sum(),unknown=f[c].eq("Unknown").sum() if str(f[c].dtype)=="category" else 0))
    csv("eda_missingness.csv",missing)
    print(events.to_string(index=False))
    print(sm.to_string(index=False))
    core=session.select_dtypes(include="number").corr(method="spearman")
    csv("eda_session_correlations.csv",core.rename_axis("feature").reset_index())
    cor=inputs(30)[features("ABCD")].corr(method="spearman")
    csv("eda_window_correlations.csv",cor.rename_axis("feature").reset_index())
    order=["LOL","TFT","VAL","Crave","Netflix","PrimeVideo","YouTube"]
    fig,axes=plt.subplots(1,2,figsize=(11,4.7),layout="constrained")
    rng=np.random.default_rng(SEED)
    for ax,c,title,unit in zip(axes,["mean_mbps","median_second_rtt_ms"],
                  ["Mean traffic on observed seconds","Median of per-second network RTT"],["Mbps · log scale","ms"]):
        for i,name in enumerate(order):
            z=session[session.application==name][c].to_numpy()
            color=TEAL if name in GAMES else BLUE
            ax.boxplot(z,positions=[i],vert=False,widths=.52,showfliers=False,patch_artist=True,
                     medianprops=dict(color=INK,linewidth=1.6),boxprops=dict(facecolor=color+"25",edgecolor=color),
                     whiskerprops=dict(color=color),capprops=dict(color=color))
            ax.scatter(z,i+rng.uniform(-.16,.16,len(z)),s=17,c=color,alpha=.7,linewidths=.3,edgecolor="white",zorder=3)
        ax.set_yticks(range(len(order)),[short(k) for k in order])
        ax.invert_yaxis();ax.grid(axis="x");ax.set_xlabel(unit);ax.set_title(title,loc="left",fontsize=12)
    axes[0].set_xscale("log")
    fig.suptitle("Traffic separates the two categories more clearly than individual apps",x=.01,ha="left",fontsize=15,weight="bold")
    fig.supxlabel("One dot per development session   /   86 sessions   /   Whiskers extend to 1.5 × IQR",fontsize=9,color=MUTED)
    finish_plot(fig,"eda","session_distributions")
    coverage=pd.read_csv(RESULTS/"window_coverage.csv").query("split=='development'")
    fig,axes=plt.subplots(1,2,figsize=(11.5,4.6),layout="constrained")
    for ax,key,label in zip(axes,["window_coverage","signal_coverage"],["A   ·   Aligned windows retained","B   ·   Observed seconds retained"]):
        t=coverage.pivot(index="application",columns="window_s",values=key).loc[order]
        heat(ax,t,[short(x) for x in t.index],[f"{x}s" for x in t.columns],label,fmt=".1%")
    fig.suptitle("Long windows discard a large share of sparse Netflix traffic",x=.01,ha="left",fontsize=15,weight="bold")
    fig.supxlabel("Development only   /   Minimum observed seconds at 5, 10, 15, 30, 60 s respectively: 2, 4, 5, 10, 20",fontsize=9,color=MUTED)
    finish_plot(fig,"eda","window_coverage")
    fig,ax=plt.subplots(figsize=(8,6.6),layout="constrained")
    names=["events","duration_min","observed_fraction","mean_mbps","median_mbps","p95_mbps","median_second_rtt_ms","p95_second_rtt_ms"]
    labels=["Events","Duration","Coverage","Mean rate","Median rate","P95 rate","Median RTT","P95 RTT"]
    heat(ax,core.loc[names,names],labels,labels,"Session-level Spearman correlation · 86 development sessions",cmap="RdBu_r",vmin=-1,vmax=1)
    ax.tick_params(axis='x',labelrotation=40)
    finish_plot(fig,"eda","session_correlations")
    fig,axes=plt.subplots(1,3,figsize=(11,4.5),layout="constrained")
    for ax,frame,col,title in zip(axes,[events,sm,coverage.query("window_s==30")],["events","sessions","kept"],["A   ·   Event rows","B   ·   Sessions","C   ·   Windows at 30 s"]):
        y=frame.set_index("application").loc[order,col]
        bars=ax.barh(range(7),y,color=[TEAL if k in GAMES else BLUE for k in order],height=.6)
        ax.set_yticks(range(7),[short(k) for k in order] if ax==axes[0] else [])
        ax.invert_yaxis();ax.set_xticks([]);ax.set_xlim(0,y.max()*1.43);ax.set_title(title,loc="left")
        ax.bar_label(bars,labels=[f"{v:,}" for v in y],padding=4,fontsize=9)
    fig.suptitle("The unit of analysis changes the apparent class balance",x=.01,ha="left",weight="bold",fontsize=15)
    fig.supxlabel("Development partition   /   Teal denotes gaming, blue denotes streaming",fontsize=9,color=MUTED)
    finish_plot(fig,"eda","class_balance")
if __name__=="__main__":
    main()
