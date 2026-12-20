"""Comparable workloads only. Plot estimates and units with a consistent ordering."""
from common import *
from charts import *
from heldout import sealed_pass
from matplotlib.ticker import FuncFormatter,MaxNLocator
from matplotlib.lines import Line2D
FOLDER="benchmark"
TASK_NAMES={"binary":"Hai nhóm","multiclass":"7 ứng dụng","hierarchical":"Phân cấp"}
NAMES={"DecisionTree":"Cây quyết định","Dummy":"Dummy","Logistic":"Logistic","KNN":"KNN","RF":"RF",
       "LightGBM":"LightGBM","XGBoost":"XGBoost","SVM":"SVM","Hybrid":"Hybrid","HDBSCAN":"HDBSCAN"}
def comparison():
    return pd.concat([pd.read_csv(RESULTS/(task+"_model_comparison.csv")) for task in TASK_NAMES],ignore_index=True)
def title(fig,text,subtitle):
    fig.text(.037,.974,text,ha="left",va="top",fontsize=16,fontweight="bold")
    fig.text(.037,.923,subtitle,ha="left",va="top",fontsize=10.5,color=MUTED)
def aligned(d,footprint):
    fig,axes=plt.subplots(3,3,figsize=(13.7,13.4),gridspec_kw={"height_ratios":[10,10,8],"width_ratios":[1,1,1.22]})
    fig.subplots_adjust(left=.165,right=.951,top=.836,bottom=.069,hspace=.40,wspace=.30)
    if footprint:
        title(fig,"Chi phí của từng mô hình trên cùng 2.325 cửa sổ",
            "ABCD · 30 giây  /  Lô 128 gồm tính đặc trưng và suy luận  /  Mỗi mô hình chạy trong tiến trình riêng trên cùng nhân logic.")
    else:
        title(fig,"Độ chính xác và thời gian xử lý một cửa sổ",
          "ABCD · 30 giây  /  Cùng 26 phiên  /  Accuracy và Macro F1 trên test  /  Độ trễ tính từ ma trận đã căn đến nhãn.")
    for i,(task,label) in enumerate(TASK_NAMES.items()):
        g=d[(d.task==task)&(d.source=="nested")].sort_values("macro_f1",ascending=False)
        n=len(g);pos=np.arange(n)
        for j in range(3):
            ax=axes[i,j];ax.set_ylim(n-.4,-.6)
            ax.set_yticks(pos,[NAMES[k] for k in g.model] if j==0 else [""]*n)
            ax.tick_params(length=0,pad=5)
            for y in pos:ax.axhline(y,color="#E6EDEE",lw=.65,zorder=0)
            ax.grid(axis="x",which="major")
            if footprint:
                col,header,unit=[("batch_windows_s","Cửa sổ / giây",",.0f"),
                                  ("inference_peak_mib","Đỉnh RAM đến khi suy luận (MiB)",".1f"),
                                  ("model_mib","Tệp mô hình (MiB)",".3f")][j]
                values=g[col].to_numpy()
                if j==1:
                    ax.set_xlim(0,max(d.inference_peak_mib)*1.24)
                    ax.xaxis.set_major_locator(MaxNLocator(5))
                else:
                    ax.set_xscale("log")
                    ax.set_xlim(min(values)*.70,max(values)*(5 if j==2 else 3))
                    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_:f"{x:g}"))
                ax.scatter(values,pos,color=PAL[j],s=38,zorder=3)
                for y,v in zip(pos,values):
                    ax.annotate(format(v,unit),(v,y),xytext=(6,0),textcoords="offset points",va="center",fontsize=8)
            elif j<2:
                header="Accuracy" if j==0 else "Macro F1"
                col="accuracy" if j==0 else "macro_f1"
                ax.set_xlim(-.02,1.245);ax.set_xticks([0,.25,.5,.75,1])
                for y,(_,r) in enumerate(g.iterrows()):
                    ax.hlines(y,r[col+"_low"],r[col+"_high"],color="#6D9C9F",lw=1.8)
                    ax.scatter(r[col],y,color=PAL[j],s=32,zorder=3)
                    ax.text(1.05,y,f"{r[col]:.4f}",fontsize=8.5,va="center")
            else:
                header="Xử lý một mẫu (ms) · p50 đến p95"
                ax.set_xscale("log")
                ax.set_xlim(.8*g.single_combined_p50_ms.min(),g.single_combined_p95_ms.max()*2.55)
                ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_:f"{x:g}"))
                for y,(_,r) in enumerate(g.iterrows()):
                    a=r.single_combined_p50_ms;b=r.single_combined_p95_ms
                    ax.hlines(y,a,b,color=GOLD,lw=1.8)
                    ax.scatter(a,y,color=GOLD,s=34,zorder=3)
                    ax.scatter(b,y,color=WINE,s=18,zorder=3)
                    ax.annotate(f"{b:.2f}",(b,y),xytext=(6,0),textcoords="offset points",va="center",fontsize=8.3)
            ax.set_title((label+"  ·  " if j==0 else "")+header,loc="left",fontsize=10.5)
    note=("Trục tốc độ và kích thước tệp dùng thang log. RAM gồm Python, thư viện, dữ liệu và mô hình. Dung lượng tệp là joblib nén mức 3."
      if footprint else "Hai cột đầu có khoảng bootstrap 95% theo nhóm. Cột thời gian dùng thang log, số ghi bên phải là p95. Không tính 30 giây chờ quan sát.")
    fig.text(.047,.017,note,fontsize=9.2,color=MUTED)
    finish_plot(fig,FOLDER,"resources" if footprint else "accuracy_latency")
def routing():
    e=pd.read_csv(RESULTS/"paired_hybrid_benchmark.csv").sort_values(["task","width_s","bundle","rf"]).reset_index(drop=True)
    labels=[("2 nhóm" if r.task=="binary" else "7 lớp")+f" · {r.bundle} {r.width_s}s"+(" · cố định" if r.rf.startswith("fixed") else " · nested") for r in e.itertuples()]
    fig,axes=plt.subplots(1,3,figsize=(13.5,6.1))
    fig.subplots_adjust(left=.245,right=.97,top=.735,bottom=.17,wspace=.26)
    title(fig,"Nhánh phân cụm xử lý bao nhiêu mẫu và tốn bao lâu?",
        "Mỗi dòng ghép Hybrid với RF cùng đầu vào và cùng cấu hình RF. Tỷ số thời gian trên 1 nghĩa là Hybrid chậm hơn.")
    pos=np.arange(len(e))
    for j,(col,name) in enumerate([("cluster_coverage","Cụm quyết định (%)"),("single_p50_ratio","Tỷ số p50 một mẫu"),("batch_throughput_ratio","Tỷ số thông lượng lô")]):
        ax=axes[j]
        ax.set_title(name,fontsize=11,loc="left");ax.set_ylim(len(e)-.5,-.5)
        values=e[col].to_numpy()*(100 if j==0 else 1)
        ref=0 if j==0 else 1.
        ax.axvline(ref,color=MUTED,lw=.9,linestyle="--")
        ax.set_yticks(pos,labels if j==0 else [""]*len(e));ax.tick_params(length=0,pad=6)
        ax.set_xlim(0,max(max(values),ref,1)*1.28)
        ax.grid(axis="x");ax.xaxis.set_major_locator(MaxNLocator(5))
        for i,v in enumerate(values):
            ax.hlines(i,ref,v,color=PAL[j],lw=2)
            ax.scatter(v,i,color=PAL[j],s=46,zorder=3)
            ax.annotate(f"{v:.2f}",(v,i),xytext=(7,0),textcoords="offset points",va="center",fontsize=9)
    fig.text(.045,.045,"Thời gian và thông lượng bao gồm tính đặc trưng. Tỷ số thông lượng trên 1 nghĩa là Hybrid xử lý được nhiều cửa sổ hơn mỗi giây.",fontsize=9.2,color=MUTED)
    finish_plot(fig,FOLDER,"hybrid_routing")
def selected(lock):
    ids=[lock["selections"]["binary"],"legacy_binary_RF_A30",lock["selections"]["application"],
         "fixed_multiclass_Hybrid_ABCD60","multiclass_RF_ABCD30","multiclass_Hybrid_ABCD30",lock["selections"]["hierarchical"]]
    names=[]
    for mid in ids:
        m=lock["models"][mid]
        names.append(f"{TASK_NAMES[m['task']]} · {m['name']} · {m['bundle']} {m['width_s']}s")
    d=pd.read_csv(RESULTS/"inference_benchmark.csv")
    fig,axes=plt.subplots(1,2,figsize=(13.1,6.5))
    fig.subplots_adjust(left=.31,right=.97,top=.76,bottom=.21,wspace=.18)
    title(fig,"Thời gian xử lý theo công đoạn","Ba phép đo độc lập  /  Trung vị mili giây cho cả yêu cầu  /  Độ dài quan sát nằm cạnh tên mô hình.")
    pos=np.arange(len(ids))
    for j,b in enumerate([1,128]):
        ax=axes[j]
        for k,(stage,label) in enumerate([("extract","Tạo đặc trưng"),("predict","Dự đoán"),("combined","Cả hai bước")]):
            cut=d[(d.batch==b)&(d.stage==stage)].set_index("id").loc[ids]
            ax.scatter(cut.p50_ms,pos+(k-1)*.20,color=PAL[k],s=44,marker=["o","s","D"][k],label=label)
        ax.set_ylim(len(ids)-.5,-.5);ax.set_yticks(pos,names if j==0 else [""]*len(ids))
        ax.tick_params(length=0,pad=7)
        for y in pos[:-1]:ax.axhline(y+.5,color="#E6EDEE",lw=.75)
        ax.set_title("Một cửa sổ" if b==1 else "Lô 128 cửa sổ",fontsize=11,loc="left")
        ax.set_xscale("log");ax.set_xlabel("ms (thang log)");ax.grid(axis="x")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_:f"{x:g}"))
    fig.legend(*axes[0].get_legend_handles_labels(),ncol=3,loc="lower center",bbox_to_anchor=(.58,.025))
    finish_plot(fig,FOLDER,"latency_stages")
if __name__=="__main__":
    guard(6);lock=sealed_pass()
    d=comparison()
    aligned(d,False);aligned(d,True);routing();selected(lock)
    print("Benchmark figures complete")
