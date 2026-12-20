"""Generate a matched test/CV table and visualize the actual denominators by application."""
from common import *
from charts import *
from heldout import sealed_pass

def main():
    guard(8)
    lock=sealed_pass()
    def data(name):
        return pd.read_csv(RESULTS/(name+".csv"))
    cv=data("overfitting_analysis")
    perf=pd.concat([data(t+"_model_comparison") for t in ("binary","multiclass","hierarchical")])
    test=data("final_test_metrics")
    test=test.merge(cv[["id","train_macro_f1","val_macro_f1","val_macro_f1_sd","f1_gap","train_accuracy","val_accuracy","accuracy_gap"]],on="id",how="left",validate="1:1")
    test["test_minus_val_macro_f1"]=test.macro_f1-test.val_macro_f1
    test["test_minus_val_accuracy"]=test.accuracy-test.val_accuracy
    out=test.merge(perf[["id","single_combined_p50_ms","single_combined_p95_ms","batch_windows_s","batch_size","fit_mean_s","model_mib","lifetime_peak_mib"]],on="id",validate="1:1")
    assert set(out.id)==set(lock["models"])
    assert set(out.loc[out.val_macro_f1.isna(),"id"])=={"legacy_binary_RF_A30"}
    # The legacy control has a pooled score only, never insert it as a mean CV value.
    assert set(out.query("selected_for==selected_for").id)==set(lock["selections"].values())
    app=lock["selections"]["application"]
    cls=data("final_test_classes").query("id==@app")
    w=int(test.loc[test.id==app,"width_s"].iloc[0])
    coverage=data("window_coverage").query("split=='test' and window_s==@w")
    c=coverage[["application","candidates","kept","empty","window_coverage","signal_coverage"]].merge(
        cls[["label","groups","sessions","correct","support","precision","recall","f1"]],left_on="application",right_on="label",validate="1:1")
    c=c.drop(columns=["label","support"]).sort_values("window_coverage",ascending=False)
    c["incorrect"]=c.kept-c.correct
    c["excluded"]=c.candidates-c.kept
    c["correct_per_candidate"]=c.correct/c.candidates
    assert c.correct.sum()==1108 and c.incorrect.sum()==16 and c.excluded.sum()==1079
    assert np.array_equal(c.kept,cls.set_index("label").loc[c.application,"support"])
    fig=plt.figure(figsize=(11.8,5.6))
    fig.text(.03,.945,"Có bao nhiêu cửa sổ đủ dữ liệu để nhận diện ứng dụng?",weight="bold",fontsize=16)
    fig.text(.03,.884,"Random Forest  ·  60 giây  ·  26 phiên kiểm tra  ·  Cần ít nhất 20 giây có dữ liệu trong mỗi cửa sổ",fontsize=10.5,color=MUTED)
    ax=fig.add_axes([.155,.20,.48,.58])
    ys=np.arange(len(c))
    ax.barh(ys,np.ones(len(c)),height=.54,color="#E8EEF1")
    ax.barh(ys,c.window_coverage,height=.54,color=[TEAL if v>.25 else GOLD for v in c.window_coverage])
    ax.set(yticks=ys,yticklabels=c.application,xlim=(0,1),ylim=(len(c)-.5,-.5))
    ax.set_xticks([0,.25,.5,.75,1],["0%","25%","50%","75%","100%"])
    ax.tick_params(length=0,pad=9)
    for x,head in [(0,"Phần đủ dữ liệu"),(1.10,"Tỷ lệ"),(1.36,"Giữ / tổng"),(1.54,"F1"),(1.70,"Nhóm")]:
        ax.text(x,1.045,head,ha="left" if not x else "right",transform=ax.transAxes,weight="bold",fontsize=9.7)
    for i,r in enumerate(c.itertuples()):
        for x,s in [(1.10,f"{100*r.window_coverage:.1f}%"),(1.36,f"{r.kept} / {r.candidates}"),(1.54,f"{r.f1:.3f}"),(1.70,str(r.groups))]:
            ax.text(x,i,s,ha="right",va="center",fontsize=10.6,color=INK)
    fig.text(.03,.05,"Chỉ tính F1 trên cửa sổ được giữ. Netflix có 3 cửa sổ đủ dữ liệu. PrimeVideo chỉ có một nhóm thu.",color=MUTED,fontsize=10.4)
    finish_plot(fig,"summary","application_coverage")
    csv("final_summary.csv",out)
    csv("application_test_coverage.csv",c)
    print("Summary",len(out),len(c))
if __name__=="__main__":
    main()
