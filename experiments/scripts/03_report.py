from common import *
from signals import *
def main():
    guard(3)
    app=pd.read_csv(RESULTS/"eda_applications.csv")
    co=pd.read_csv(RESULTS/"window_coverage.csv")
    dev=co[co.split=="development"]
    tab=dev.groupby("window_s").agg(sessions=("sessions_kept","sum"),candidates=("candidates","sum"),kept=("kept","sum"),
        dropped=("dropped","sum"),seconds=("recorded_seconds","sum"),kept_s=("kept_seconds","sum")).reset_index()
    tab["window_coverage"]=tab.kept/tab.candidates
    tab["signal_coverage"]=tab.kept_s/tab.seconds
    csv("development_coverage.csv",tab)
    collisions=pd.read_csv(RESULTS/"short_signal_collisions.csv")
    corr=pd.read_csv(RESULTS/"eda_session_correlations.csv").set_index("feature")
    feat=pd.read_csv(RESULTS/"feature_inventory.csv")
    spec=read(CFG/"feature_sets.json")
    body=f"""# Phase 03 · Dữ liệu quan sát được và đặc trưng

**PASS**. Thống kê mô tả và hình chỉ sử dụng {int(app.sessions.sum())} phiên development, {int(app.events.sum()):,} sự kiện. Phần test chỉ kiểm tra trùng và coverage mù. Không có Apple TV. VAL là Valorant, LOL là League of Legends, TFT là Teamfight Tactics. Nhãn Crave có thật trong Doris, nhưng có rủi ro về nguồn như đã nêu ở Phase 02.

## Cân bằng và tín hiệu

{table(app[["application","events","sessions","median_minutes","median_observed_fraction","median_session_mean_mbps","median_session_rtt_ms"]],3)}

![Cân bằng theo đơn vị](../figures/eda/class_balance.png)

Hai chỉ số cuối là trung vị qua các phiên của băng thông trung bình trên giây quan sát và của trung vị RTT từng giây. Ví dụ, trung vị theo phiên là 31 ms với YouTube, thấp hơn nhiều phiên game và vẫn có các phiên YouTube RTT rất cao. RTT trong Doris là độ trễ mạng, không đo thời gian chờ phát hoặc rebuffering. Mẫu có cả truy cập cố định. Chưa có cơ sở quy khác biệt cho riêng 5G.

![Băng thông và RTT](../figures/eda/session_distributions.png)

Không có RTT thiếu hoặc sự kiện có byte bằng 0 trên development. Do đó observed_zero_ratio hằng trên các cửa sổ đã tạo. Giữ để kiểm chứng đặc tả, không dùng để suy ra thời gian nhàn rỗi. Có {int(app.repeated_projection.sum()):,} dòng trùng trên hình chiếu các trường đo khi bỏ số thứ tự và Kafka. ID sự kiện khác nhau, schema không giữ IP nên không tự xóa. [Missingness](../results/eda_missingness.csv) · [Theo ứng dụng](../results/eda_applications.csv) · [Theo phiên](../results/eda_sessions.csv).

## Quan hệ giữa các biến

Tương quan Spearman giữa mean_mbps và p95_mbps cấp phiên là {corr.loc['mean_mbps','p95_mbps']:.3f}. Giữa mean_mbps và median_second_rtt_ms là {corr.loc['mean_mbps','median_second_rtt_ms']:.3f}. Đây là quan hệ mô tả, có thể bị chi phối bởi nhóm ứng dụng. Các biến tốc độ tương quan cao cần được kiểm tra bằng loại bỏ nhóm biến. [Ma trận đầy đủ ở cửa sổ 30 s](../results/eda_window_correlations.csv). Ô trống là hệ số không xác định do biến hằng.

![Tương quan theo phiên](../figures/eda/session_correlations.png)

## Mẫu số thay đổi theo cửa sổ

{table(tab)}

Cả 86 phiên development đều có cửa sổ ở mọi kích thước, nên tập phiên chung bao phủ toàn bộ development. Từng độ dài vẫn chọn các đoạn thời gian khác nhau. Netflix ở 30 s chỉ giữ 150/1.672 khoảng và 1.947/7.189 giây quan sát. Ở 60 s, coverage cửa sổ chỉ còn 2,73%. Dùng điểm trên cửa sổ hợp lệ để đánh giá phân loại và báo thêm coverage. Có 5.557 cửa sổ 5 s không đủ cặp liền kề cho sai phân. Không suy diễn hoạt động từ các giây thiếu.

![Độ phủ](../figures/eda/window_coverage.png)

Kiểm tra mù giữa development và holdout có 84 cặp chuỗi byte giống hệt ở 5 s (24 cửa sổ phía holdout) và một cặp ở 10 s. Không có cặp giống cả RTT, không cùng ngày ghi trong Doris, không có chuỗi trùng hệt liên tiếp kéo dài hơn 10 giây. Ở 5 s, trung vị chỉ hai giây có quan sát trong các cặp giống hệt. Chưa có dấu hiệu đoạn thu dài bị sao chép sau xử lý. Va chạm mẫu ngắn vẫn có thể làm cách đánh giá băng thông đơn thuần lạc quan. Không xóa các mẫu theo test.

[Va chạm ngắn](../results/short_signal_collisions.csv) · [Giữ/bỏ theo lớp](../results/window_coverage.csv) · [Đặc tả](feature_spec.md) · [NaN từng biến](../results/feature_missingness.csv).
"""
    write(REPORT/"eda_report.md",body+env_note("03",["03_features.py","03_collisions.py","03_eda.py","03_report.py"]))
    out=[REPORT/"eda_report.md",REPORT/"feature_spec.md",CFG/"feature_sets.json",*sorted((ROOT/"features").glob("*.parquet")),
        *sorted((FIG/"eda").glob("*"))]
    out.extend(RESULTS/(n+".csv") for n in ["feature_inventory","window_coverage","window_session_coverage","feature_missingness",
        "feature_build","all_width_overlap","short_signal_collisions","eda_sessions","eda_applications","eda_missingness",
        "eda_session_correlations","eda_window_correlations","development_coverage"])
    checks=pd.read_csv(RESULTS/"feature_build.csv")
    assert all(sha(ROOT/"features"/f"{r.split}_{r.window_s:02d}s.parquet")==r.sha256 for r in checks.itertuples())
    finish(3,"PASS",out,dict(complete_bundles=feat.name.tolist()==spec["bundles"]["ABCD"],five_widths=set(co.window_s)==set(WIDTHS),
            preserved_sessions=bool((co.common_sessions==co.sessions).all()),valid_candidates=bool((co.kept+co.dropped==co.candidates).all()),
            no_exact_full_repeats=int(collisions.full_signature_exact.sum())==0,dev_only=int(app.sessions.sum())==86,
            feature_files=len(checks)==10))
if __name__=="__main__":
    main()
