"""Figures from aggregate tables only. All panels retain units and denominators."""
from common import *
from charts import *
from heldout import sealed_pass
from matplotlib.ticker import PercentFormatter,MaxNLocator
DEST="learning_curves"
def heading(fig,title,subtitle):
    fig.text(.06,.963,title,fontsize=16,fontweight="bold",va="top",ha="left")
    fig.text(.06,.910,subtitle,fontsize=10,color=MUTED,va="top",ha="left")
def curves():
    data=pd.read_csv(RESULTS/"learning_curves_summary.csv")
    panels=[("binary","RF","RF · Hai nhóm"),("multiclass","RF","RF · 7 ứng dụng"),
            ("multiclass","XGBoost","XGBoost · 7 ứng dụng"),("hierarchical","XGBoost","XGBoost · Phân cấp")]
    for metric,title in [("macro_f1","Macro F1"),("accuracy","Accuracy")]:
        fig,axes=plt.subplots(2,2,figsize=(11.6,8.4))
        fig.subplots_adjust(left=.09,right=.96,top=.795,bottom=.11,hspace=.56,wspace=.24)
        heading(fig,"Số phiên huấn luyện và khả năng khái quát",
            f"{title}  /  ABCD · 30 giây  /  Vùng tô là ±1 độ lệch chuẩn giữa 4 fold sau khi lấy trung bình 2 thứ tự nhóm.")
        for ax,(task,name,lab) in zip(axes.flat,panels):
            g=data[(data.task==task)&(data.model==name)].sort_values("fraction")
            x=g.train_sessions_mean.to_numpy()
            ax.set_title(lab,loc="left",fontsize=11)
            for col,c,l in [("train",BLUE,"Huấn luyện"),("val",TEAL,"Validation")]:
                mu=g[col+"_"+metric+"_mean"].to_numpy()
                sd=g[col+"_"+metric+"_std"].to_numpy()
                ax.plot(x,mu,color=c,lw=2,marker="o",ms=5,label=l)
                ax.fill_between(x,np.maximum(0,mu-sd),np.minimum(1,mu+sd),alpha=.13,color=c)
            ax.grid(axis="y");ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.set_xticks(x,[f"{i:.1f}" for i in x])
            ax.set_xlabel("Số phiên trung bình")
            if task!="binary":ax.set_ylim(min(.70,ax.get_ylim()[0]),1.017)
        axes[0,0].legend(loc="lower right",fontsize=9)
        finish_plot(fig,DEST,"sessions_"+metric)
def validation():
    data=pd.read_csv(RESULTS/"validation_curves_summary.csv",keep_default_na=False)
    fig,axes=plt.subplots(2,2,figsize=(11.6,8.4))
    fig.subplots_adjust(left=.09,right=.96,top=.795,bottom=.1,hspace=.54,wspace=.24)
    heading(fig,"Độ phức tạp của Random Forest","Macro F1 trung bình ± 1 độ lệch chuẩn  /  ABCD · 30 giây  /  60 cây  /  4 fold theo nhóm.")
    for i,task in enumerate(["binary","multiclass"]):
        for j,param in enumerate(["max_depth","min_samples_leaf"]):
            ax=axes[i,j]
            g=data[(data.task==task)&(data.parameter==param)]
            name="Hai nhóm" if i==0 else "7 ứng dụng"
            ax.set_title(name+"  ·  "+param,loc="left",fontsize=11)
            pos=np.arange(len(g))
            for stage,c,label in [("train",BLUE,"Huấn luyện"),("val",TEAL,"Validation")]:
                mu=g[stage+"_macro_f1_mean"].to_numpy();sd=g[stage+"_macro_f1_std"].to_numpy()
                ax.plot(pos,mu,marker="o",ms=5,lw=2,color=c,label=label)
                ax.fill_between(pos,np.maximum(0,mu-sd),np.minimum(1,mu+sd),color=c,alpha=.13)
            ax.set_xticks(pos,["∞" if k=="None" else str(k) for k in g.setting])
            ax.grid(axis="y");ax.yaxis.set_major_locator(MaxNLocator(5))
    axes[0,0].legend(fontsize=9,loc="lower right")
    finish_plot(fig,DEST,"validation_rf")
def performance():
    d=pd.read_csv(RESULTS/"feature_ablation.csv")
    fig,axes=plt.subplots(1,2,figsize=(12.5,5.85))
    fig.subplots_adjust(left=.07,right=.97,top=.74,bottom=.20,wspace=.25)
    fig.text(.055,.95,"Cửa sổ dài hơn thay đổi cả chất lượng và mẫu được giữ",fontsize=15,fontweight="bold",va="top")
    fig.text(.055,.876,"Cùng 86 phiên development  /  4 fold theo nhóm  /  Bộ đặc trưng ABCD  /  Điểm trung bình theo fold.",color=MUTED)
    m=d[(d.bundle=="ABCD") & d.model.isin(["RF","LightGBM","XGBoost"])]
    for i,(task,name) in enumerate([("multiclass","RF"),("multiclass","LightGBM"),("multiclass","XGBoost"),("hierarchical","XGBoost")]):
        v=m[(m.task==task)&(m.model==name)].sort_values("width_s")
        label=name if task=="multiclass" else "XGBoost phân cấp"
        axes[0].plot(v.width_s,v.val_macro_f1,label=label,marker="o",ms=4.7,lw=1.9,color=PAL[i])
    axes[0].set_title("Macro F1 · 7 ứng dụng",loc="left",fontsize=11)
    c=pd.read_csv(RESULTS/"development_coverage.csv")
    g=pd.read_csv(RESULTS/"window_coverage.csv").query("split=='development' and application=='Netflix'")
    for y,l,col in [(c.window_coverage,"Cửa sổ · toàn bộ",TEAL),(c.signal_coverage,"Giây đã ghi · toàn bộ",BLUE),
                    (g.window_coverage.values,"Cửa sổ · Netflix",WINE)]:
        axes[1].plot(c.window_s,y,marker="o",ms=4.7,lw=2,color=col,label=l)
    axes[1].set_ylim(0,1);axes[1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1].set_title("Độ phủ theo từng mẫu số",loc="left",fontsize=11)
    for ax in axes:
        ax.grid(axis="y");ax.set_xticks([5,10,15,30,60]);ax.set_xlabel("Cửa sổ (giây)")
        ax.legend(fontsize=8.6,loc="best")
    finish_plot(fig,DEST,"window_tradeoff")
    b=["A","AB","C_signal","C","ABC","ABD","ABCD"]
    names=["RF","Hybrid","XGBoost","LightGBM"]
    fig,axes=plt.subplots(1,2,figsize=(12,5.5))
    fig.subplots_adjust(left=.095,right=.985,top=.745,bottom=.11,wspace=.31)
    fig.text(.035,.961,"Đóng góp của các nhóm đặc trưng",fontsize=15,fontweight="bold",va="top")
    fig.text(.035,.866,"Macro F1 validation, 30 giây  /  Các ô có chung 9.416 cửa sổ. Hai bảng dùng thang màu riêng.",color=MUTED)
    for ax,task,name,lo in zip(axes,["binary","multiclass"],["Hai nhóm","7 ứng dụng"],[.88,.5]):
        z=d[(d.task==task)&(d.width_s==30)].pivot(index="bundle",columns="model",values="val_macro_f1").loc[b,names]
        heat(ax,z,b,names,name,fmt=".4f",vmin=lo,vmax=1,fs=9.3)
    finish_plot(fig,DEST,"ablation_30s")
def holdout(lock):
    mid=lock["selections"]["application"]
    m=lock["models"][mid]
    c=pd.read_csv(RESULTS/"final_test_confusion.csv")
    z=c[c.id==mid].pivot(index="actual",columns="prediction",values="count").loc[list(APPS),list(APPS)]
    p=z.div(z.sum(axis=1),axis=0)
    fig,ax=plt.subplots(figsize=(9.7,6.4));fig.subplots_adjust(left=.19,right=.965,top=.76,bottom=.13)
    heading(fig,"Lỗi giữa các ứng dụng trên 26 phiên giữ riêng",
           f"{m['name']} · {m['bundle']} · {m['width_s']} giây  /  Số cửa sổ từng ô  /  Màu biểu diễn tỷ lệ theo nhãn thật.")
    ax.imshow(p,vmin=0,vmax=1,aspect="auto",cmap=SEA)
    ax.set_xticks(range(7),APPS);ax.set_yticks(range(7),[f"{s}  ({int(n):,})" for s,n in zip(APPS,z.sum(axis=1))])
    ax.tick_params(length=0,pad=8)
    for (i,j),v in np.ndenumerate(z.to_numpy()):
        ax.text(j,i,str(v) if v>0 else "·",ha="center",va="center",color="white" if p.iloc[i,j]>.65 else (WINE if i!=j and v else INK),
                fontweight="bold" if v else "normal",fontsize=10.6)
    ax.set_xlabel("Dự đoán",labelpad=10);ax.set_ylabel("Nhãn thật",labelpad=10)
    finish_plot(fig,DEST,"test_application_confusion")
    s=pd.read_csv(RESULTS/"final_test_sessions.csv")
    s=s[s.id==mid]
    fig,ax=plt.subplots(figsize=(10.6,6.2));fig.subplots_adjust(left=.17,right=.94,top=.775,bottom=.14)
    heading(fig,"Phân bố lỗi giữa các phiên test","Mỗi chấm là accuracy của một phiên. Hình thoi là trung bình theo cửa sổ của ứng dụng.")
    for i,label in enumerate(APPS):
        a=s[s.application==label].sort_values("accuracy")
        y=np.arange(len(a))*.077-(len(a)-1)*.077/2+i
        ax.scatter(a.accuracy,y,color=TEAL,edgecolors="white",lw=.6,s=62,zorder=3)
        ax.scatter(a.correct.sum()/a.windows.sum(),i,marker="D",s=78,facecolors="none",edgecolors=GOLD,lw=1.45,zorder=4)
        ax.axhline(i,color="#E8EEEE",lw=.65,zorder=0)
    ax.set_yticks(range(7),APPS);ax.invert_yaxis();ax.set_xlim(-.02,1.03)
    ax.xaxis.set_major_formatter(PercentFormatter(1));ax.grid(axis="x")
    ax.set_xlabel("Tỷ lệ dự đoán đúng trong phiên")
    finish_plot(fig,DEST,"test_session_accuracy")
if __name__=="__main__":
    lock=sealed_pass()
    curves();validation();performance();holdout(lock)
    print("Saved",len(list((FIG/DEST).glob("*.png"))),"paired PNG and PDF figures")
