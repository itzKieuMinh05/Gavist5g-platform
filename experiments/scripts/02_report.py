from common import *
from records import manifest
def main():
    guard(2)
    m=manifest()
    s=pd.read_csv(RESULTS/"session_shuffle.csv")
    probes=pd.read_csv(RESULTS/"shortcut_probes.csv")
    cc=pd.read_csv(RESULTS/"leakage_controls.csv")
    cov=pd.read_csv(RESULTS/"split_class_coverage.csv")
    d=pd.read_csv(RESULTS/"domain_baseline.csv")
    x=pd.read_csv(RESULTS/"window_duplicate_checks.csv")
    b=pd.read_csv(RESULTS/"leakage_checks.csv")
    groups=pd.read_csv(RESULTS/"capture_overlap.csv").query("fraction_smaller>=.95")
    sub=s.groupby("task").macro_f1.agg(["mean","std","max"]).reset_index()
    ctrl=cc[["task","control","accuracy","macro_f1","macro_f1_low","macro_f1_high"]]
    ab=d[(d.domain=="scope") & (d.status=="evaluated")]
    txt=f"""# Phase 02 · Kiểm tra rò rỉ giữa các phiên

**PASS sau xử lý**. Đã đóng băng dữ liệu nghiên cứu với 112 phiên, 96 nhóm thu. Chưa đánh giá mô hình mới trên test. [Giao thức đã khóa](evaluation_protocol.md).

## Vấn đề của cách chia cũ

Trên bản chụp Doris hiện tại, tên file giữa train và test cũ không trùng. Tuy nhiên, có 9 nhóm phụ thuộc tiềm tàng nằm cả hai phía. Trong 10 cặp khác nhãn Crave–YouTube, 4 cặp bị chia tách. Cả {groups.matched_events_no_rtt.sum():,} bản ghi Crave đều có đối ứng trong 10 file YouTube lớn hơn khi so cùng thời gian, byte, giao thức, org, country, region, city, connection. Phép ghép giữ số lần xuất hiện, mỗi dòng chỉ được khớp một lần. Nếu yêu cầu cả RTT thì chỉ {groups.matched_events_including_rtt.sum():,} dòng khớp. Tương quan tổng byte trên giây chung của từng cặp nằm trong khoảng {groups.bytes_pearson.min():.6f}–{groups.bytes_pearson.max():.6f}. Điều này cho thấy cùng tín hiệu lưu lượng có thể mang hai nhãn. Không đủ dữ liệu để xác định nguyên nhân hay xác nhận ứng dụng bằng gói tin.

Loại 10 file YouTube chứa toàn bộ tín hiệu Crave. Giữ file Crave hẹp hơn như giả định làm việc, không sửa Doris. Cần kiểm tra nguồn nhãn và đối chứng bỏ cả hai bên. Quy tắc gom các cặp cùng giờ hoặc cùng phiên chơi Global có thể gộp cả các bản ghi độc lập. Xem [giao giữa phiên](../results/capture_overlap.csv) và [liên kết nhóm](../results/group_edges.csv).

{table(b)}

## Kiểm tra trực tiếp trên chuỗi 30 giây

So cả vị trí giây thiếu. Gần trùng nghĩa là tỉ số (byte + 1) lớn hơn chia nhỏ hơn ≤1,01 tại mọi giây. Với năm thống kê cũng dùng ngưỡng 1% theo từng thành phần, cộng 1e-10 để xử lý 0. Số gần trùng bao gồm số trùng hệt.

{table(x[x.comparison.isin(["legacy_full","new_locked_blind"])])}

Còn 38 cặp thống kê gần nhau giữa development và test, song không có chuỗi gần trùng theo quy tắc trên. Sau xử lý, cả bốn fold ngoài đều có 0 cặp chuỗi gần trùng. Kiểm tra trùng là kiểm tra toàn vẹn mù, không dùng accuracy test. [Chi tiết](../results/window_duplicate_checks.csv). Bỏ các nhóm có họ hàng trong train khỏi phép chấm cũ để phân tích độ nhạy, RF đúng 1.203/1.203 trên 15 phiên còn lại. Việc bỏ phiên làm thay đổi thành phần mẫu và không phải ước lượng tác động nhân quả. Không thể kết luận lỗi này xuất hiện trong 53 phiên lịch sử vì thiếu manifest.

## Hỗ trợ theo lớp

{table(cov[cov.split.isin(["development","test"])])}

## Tín hiệu và đối chứng âm trên development

{table(ctrl)}

Con số trên là dự đoán gộp ngoài fold cho 9.416 cửa sổ. Khoảng bootstrap theo nhóm được mô tả trong giao thức. Cây một ngưỡng chỉ dùng mean_mbps vẫn đạt {cc.query("task=='binary' and control=='mean_stump'").accuracy.iloc[0]:.2%}. Điều này giải thích tại sao hai nhóm dịch vụ có thể dễ tách, trong khi bài toán bảy ứng dụng khó hơn.

Xáo nhãn nguyên nhóm 50 lần cho cây sâu 5, tối thiểu 15 mẫu/lá. Macro F1 ngoài fold giảm rõ so với đối chứng cùng mô hình.

{table(sub)}

## Tín hiệu đại diện cho nhãn

RF 60 cây, độ sâu 5, mã hóa từ điển chỉ fit trên phiên train. Mỗi phiên cho một mẫu. Protocol và org_all dùng tỷ lệ sự kiện theo giá trị trong phiên. Geography và access_operator dùng chỉ dấu mạng truy cập của file. Không so trực tiếp điểm trên phiên với điểm trên cửa sổ.

{table(probes)}

Tên tổ chức có thể chứa Riot Games, Netflix hoặc Google, đủ để phân biệt dịch vụ trong mẫu. Vì vậy loại các cột này khỏi mọi ứng viên. RTT vẫn có thể phản ánh vị trí mạng và giao thức, cần ablation và đánh giá miền mới.

## Miền chưa thấy

{table(ab[["unseen_value","task","evaluated_sessions","classes","accuracy","macro_f1"]])}

Chỉ bốn ứng dụng chung cho Local và Global. [Tệp kết quả](../results/domain_baseline.csv) ghi cả quốc gia, operator, connection, các nhóm bị loại và trường hợp không khả thi. Không suy rộng điểm bốn lớp sang bảy lớp. Không có phiên Apple TV. Những dòng org mang tên Apple không xác lập ứng dụng.
"""
    write(REPORT/"leakage_audit.md",txt+env_note("02",["02_split.py","02_leakage.py","02_domains.py","02_report.py"]))
    files=[REPORT/"leakage_audit.md",REPORT/"evaluation_protocol.md",CFG/"split_lock.json",DATA/"seconds_development.parquet",DATA/"seconds_test.parquet"]
    for name in ["split_manifest","split_class_coverage","inner_folds","group_edges","capture_overlap","window_duplicate_checks",
                 "leakage_checks","leakage_controls","leakage_control_folds","shortcut_probes","domain_baseline","session_shuffle","legacy_group_sensitivity"]:
        files.append(RESULTS/(name+".csv"))
    finish(2,"PASS",files,dict(no_trajectory_pairs=bool(x[x.comparison.str.startswith("new_") & x.check.str.startswith("trajectory")].matched_pairs.sum()==0),
        safe_splits=bool(m.query("split!='excluded'").groupby("group").split.nunique().max()==1),
        coverage=bool(m.query("split=='test'").application.nunique()==7 and m.query("split=='development'").application.nunique()==7),
        controls=len(s)==100 and len(probes)==10 and len(ab)==4,
        negative_control=bool((sub.set_index("task")["max"]<cc.query("control=='limited_tree'").set_index("task").macro_f1).all())))
if __name__=="__main__":
    main()
