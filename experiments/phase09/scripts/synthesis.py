from study import *
os.environ["MPLCONFIGDIR"]=str(P/"logs"/"mpl")
import matplotlib.pyplot as plt
from PIL import Image
def res(n):return pd.read_csv(R/(n+".csv"))
def md(d,cols=None):
    return (d if cols is None else d[cols.split()]).to_markdown(index=False,floatfmt=".4f")
def plot(name,fn):
    fig,ax=plt.subplots(figsize=(8,4.8));fn(ax);ax.spines[["top","right"]].set_visible(False);ax.grid(alpha=.2);fig.tight_layout();fig.savefig(P/"figures"/(name+".png"),dpi=150);plt.close(fig)
def main():
    b=res("observation_policy_comparison");c=res("candidate_validation");v=res("dataset_version_comparison");h=res("unknown_detection_metrics");g=res("adaptive_window_comparison");f=res("multiclass_model_comparison");a=res("missingness_ablation");i=res("performance_benchmark");i=i[(i.stage=="combined")&(i.batch==1)].copy()
    cov=res("per_application_coverage");hist=old("application_test_coverage")
    assert (hist.candidates.sum(),hist.kept.sum(),hist["empty"].sum())==(2203,1124,69)
    oldrow=old("final_summary").query("id=='fixed_multiclass_RF_ABCD60'").iloc[0]
    for col,val in [("accuracy",1108/1124),("macro_f1",.965501),("val_macro_f1",.926682),("train_macro_f1",.998050)]:assert abs(oldrow[col]-val)<1e-6
    def trade(ax,metric):
        for w,z in b.groupby("w"):
            z=z.drop_duplicates("min_obs").sort_values("window_coverage");ax.plot(z.window_coverage,z[metric],marker="o",label=f"{w} s")
        ax.legend();ax.set(xlabel="Eligible / all candidate windows",ylabel=metric.replace("_"," "),title="Matched training and observation policies · grouped development")
    for metric,key in [("accuracy","accuracy"),("macro_f1","macro_f1")]:plot("coverage_"+key+"_tradeoff",lambda ax:trade(ax,metric))
    def bar(ax):
        z=a.sort_values("macro_f1");ax.barh(z.block,z.macro_f1,color="#177978");ax.set(xlabel="Pooled out-of-fold Macro F1",title="RF on all nonempty 60-second windows · 76 groups")
    plot("feature_ablation_comparison",bar)
    bt=c.merge(i[["model","p50_ms"]],left_on="candidate",right_on="model")
    for metric in ["accuracy","coverage"]:
        def lat(ax):
            for s in bt.itertuples():
                ax.scatter(s.p50_ms,getattr(s,metric),s=65,label=s.candidate)
            ax.set(xlabel="Single-window feature extraction + prediction p50 (ms)",ylabel=metric,title="Development results and local CPU cost");ax.legend()
        plot(metric+"_latency_tradeoff",lat)
    report("dataset_semantics","""# Ngữ nghĩa dữ liệu GAViST5G

Nhóm tác giả ghi lưu lượng ứng dụng trong các phiên chơi game và xem video với Wireshark trên máy tính và PCAPdroid trên Android. Bộ công bố có cả kết nối 5G lẫn broadband. Bản Kaggle tổng hợp theo giây. Time xuất phát từ dấu thời gian bắt gói. Nhiều dòng tổng hợp vẫn có thể cùng giây. Dự án cộng Length trong phiên và giây, sau đó đổi byte thành Mbps. Nguồn nhãn là thư mục ứng dụng của lượt thu. Một tệp là đơn vị phiên vận hành trong dự án. Các tệp cùng lượt thu có thể liên quan. [Bài mô tả, mục Collection và Records](https://doi.org/10.1109/IEEEDATA.2025.3572868) · [Bản dữ liệu tổng hợp](https://www.kaggle.com/datasets/ahassanein/aggregated-gaming-and-video-streaming-traffic-for-5g).

Tác giả mô tả mười phép ping tới IP máy chủ cuối phiên để ghi thống kê RTT. ARTT biểu thị RTT trung bình theo thông tin bổ sung đó. Trong Doris, latency_ms và các thống kê cửa sổ dùng giá trị này. Với dự đoán trước khi phiên kết thúc, thời điểm thực sự có phép đo rất quan trọng. Các ứng viên trực tuyến chỉ dùng tín hiệu băng thông. [Toàn văn, phần bổ sung dữ liệu](https://www.researchgate.net/publication/392038832_Descriptor_Gaming_And_Video_Streaming_Traffic_for_5G_Dataset_GAViST5G).

Không có bằng chứng đủ để xác định lý do từng giây trống hoặc quy đổi tất cả thời điểm địa phương giữa các nước. Giữ giây trống là NaN, đếm riêng khoảng rỗng và khoảng biên. Bản đo hiện tại gồm Crave, League of Legends, Netflix, Prime Video, Teamfight Tactics, Valorant và YouTube. Apple TV thiếu phiên gắn nhãn.""")
    gaps=res("timestamp_gap_analysis")
    report("dataset_quality_report",f"""# Chất lượng và phạm vi

Snapshot Doris có 913.987 sự kiện, 122 tệp nguồn, 112 phiên được giữ theo V2 gồm 86 development và 26 test lịch sử. Đã giữ riêng mọi nhóm test, kể cả các tệp liên kết được khôi phục ở V1. Các thống kê số liệu lịch sử đọc từ CSV đã lưu.

Tổng số giây nằm giữa hai quan sát và thiếu bản ghi trên 122 tệp là {gaps.missing.sum():,}. Khoảng thiếu dài nhất {gaps.longest.max():,} giây. Chi tiết từng phiên trong timestamp_gap_analysis.csv. Chuỗi ngắn có thể giống nhau một cách tự nhiên. Cửa sổ 5 giây trước đây có 24 cửa sổ test khớp chuỗi byte, 10 giây có 1, từ 15 giây trở lên có 0. Số đo thời gian thu không xác nhận danh tính người dùng.

Mức nhị phân lịch sử là 1.113/1.114. RF chạy lại 2.314/2.316. RF 7 lớp trước đây đạt {oldrow.accuracy:.6f} accuracy, {oldrow.macro_f1:.6f} Macro F1, trung bình CV {oldrow.val_macro_f1:.6f}, train {oldrow.train_macro_f1:.6f}. Mẫu số độ phủ là 2.203 với 1.124 đủ điều kiện. Dữ liệu lịch sử thiếu manifest của lần đo 99,91% đầu tiên.
""")
    report("label_conflict_audit","""# Xung đột nhãn Crave–YouTube

Mười cặp gồm toàn bộ 64.057 bản ghi Crave nằm trong các tệp YouTube lớn hơn khi khớp đa tập theo timestamp, byte và metadata. Chỉ 315 dòng khớp cả RTT. Tương quan byte trên các giây chung vượt 0,99999. Checksum tệp, số giây trùng và từng cặp có trong conflicting_session_pairs.csv. Các bản sao mang nhãn khác nhau và không thể được xác thực độc lập bằng tên tệp. Cả hai phía luôn cùng nhóm, ba cặp thuộc phía test lịch sử hoàn toàn bị cách ly.

**Ưu tiên V3 cho kết luận có nhãn sạch.** Cách xử lý bảo thủ này mất toàn bộ Crave, nên chỉ hỗ trợ sáu lớp. **V2 là phân tích bảy lớp có điều kiện** để duy trì so sánh với dự án. V1 giữ cả hai phía. Chọn theo xuất xứ nhãn trước khi diễn giải điểm số. Dữ liệu gốc giữ nguyên. Các điểm sau đều là RF trên mọi cửa sổ 60 giây có dữ liệu.\n\n"""+md(v)+"\n\n"+md(res("label_conflict_sensitivity")))
    report("adaptive_window_report","""# Quan sát lũy tiến

Mỗi mẫu có chung mốc bắt đầu theo 60 giây. Các mô hình chỉ nhìn tiền tố 10, 30 hoặc 60 giây. Nhị phân sơ bộ ở 10 giây, 7 lớp ở 30 giây khi xác suất đúng hiệu chỉnh đạt 0,90, còn lại đợi 60 giây. Dùng một fold riêng để fit isotonic và hai fold còn lại để huấn luyện trước fold đánh giá. Tất cả chiến lược dùng chung 8.165 mốc có quan sát trong 60 giây. Ghi nhận từ chối nếu tiền tố rỗng. Mốc đầu tiên gồm cả nhãn nhị phân. Revision tính trên nhãn nhóm ban đầu được phát. So sánh này có cách lấy cửa sổ khác lưới cửa sổ liên tiếp 10 hoặc 30 giây.

"""+md(g)+"\n\nLợi ích thời gian trung bình có thật trên tập này, p95 vẫn 60 giây. Mức tăng F1 nhỏ và chưa xác nhận độc lập. compute_ms là chi phí dự đoán theo lô phân bổ trên mẫu, chưa gồm công việc tạo đặc trưng.")
    report("open_set_report","""# Nhận diện ứng dụng chưa thấy

Lần lượt giữ lại mỗi ứng dụng làm unknown. Loại khỏi train và calibration mọi nhóm chứa ứng dụng này. Trong các nhóm huấn luyện, loại tiếp ứng dụng proxy để ước lượng ngưỡng theo F1 unknown. Một phần nhóm calibration dành cho isotonic, phần còn lại dùng chọn ngưỡng. Mô hình cuối học lại với toàn bộ nhãn đã biết. Mỗi ứng dụng xuất hiện 4 lần đánh giá theo fold. Điểm tổng hợp lấy trung bình ngang hàng qua bảy ứng dụng bị giữ lại.

"""+md(h)+"\n\nProxy có thể ít mẫu trong một fold. Ngưỡng có thể kém ổn định và không đại diện mọi ứng dụng tương lai. Thời gian trong bảng là chi phí dự đoán theo lô của RF hoặc cụm, chưa gồm chi phí fit và hiệu chỉnh. HDBSCAN thường từ chối cả lớp quen thuộc. Noise ở đây là tín hiệu từ chối gán lớp, chưa có nhãn sự cố mạng. Chưa chọn mô hình open-set để tích hợp.")
    costs=i.set_index("model");c["compute_p50_ms"]=c.candidate.map(costs.p50_ms);pareto=[]
    for row in c.itertuples():
        z=c[(c.task==row.task)&(c.candidate!=row.candidate)]
        # Feature availability is a hard constraint for live use.
        if row.candidate!="offline_application":z=z[z.candidate!="offline_application"]
        dominated=((z.f1>=row.f1)&(z.yield_correct>=row.yield_correct)&(z.window_s<=row.window_s)&(z.compute_p50_ms<=row.compute_p50_ms)&((z.f1>row.f1)|(z.yield_correct>row.yield_correct)|(z.window_s<row.window_s)|(z.compute_p50_ms<row.compute_p50_ms))).any()
        pareto.append(not dominated)
    c["pareto_within_shortlist"]=pareto;out("selection_pareto",c)
    select=md(c,"candidate window_s f1 mean_grouped_cv sd_grouped_cv gap nonempty_coverage yield_correct compute_p50_ms pareto_within_shortlist")
    report("MODEL_SELECTION","""# Quyết định trên development

Các ứng viên yêu cầu ít nhất một giây thực, từ chối khi rỗng. Ưu tiên độ phủ, yield, tính sẵn có của tín hiệu, thời gian quan sát và chi phí. Bảng Pareto chỉ áp dụng cho bốn ứng viên được benchmark và theo tác vụ. Chọn XGBoost 10 giây cho nhị phân, RF 30 giây dùng băng thông và động học cho đa lớp sớm, RF 60 giây với đủ biến cho offline. RF 60 giây bỏ RTT là lựa chọn khi có thêm thời gian quan sát trực tuyến. V2 giữ Crave theo giả định cũ, vẫn cần nguồn nhãn độc lập trước khi dùng bảy lớp trong thực tế. Chưa có lựa chọn đáng tin cho unknown.\n\n"""+select+"\n\nTham số, thứ tự biến, seed, checksum và thời điểm khóa ở configs/candidate_lock.json. Artifact joblib đã fit trên development. Không đánh giá xác nhận trên dữ liệu mới trong Phase 09.")
    return b,c,v,h,g,f,a,i,cov
