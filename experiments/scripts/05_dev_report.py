"""Development reports use validation only. Read before locking the final shortlist."""
from common import *
from ablate import *
def data(stem):
    return pd.read_csv(RESULTS/(stem+".csv"))
def wide(df,idx,col,value):
    return df.pivot(index=idx,columns=col,values=value).reset_index()
def main():
    guard(5); verify_plan();assert not (CFG/"model_lock.json").exists()
    grid=data("feature_ablation")
    fixed=grid[grid.eligible]
    assert len(grid)==226 and len(fixed)==210
    views=[]
    for task in ["binary","multiclass"]:
        z=grid[(grid.task==task)&(grid.width_s==30)]
        views.append(table(wide(z,"bundle","model","val_macro_f1").set_index("bundle").loc[
            ["A","AB","C_signal","C","ABC","ABD","ABCD"],NAMES].reset_index(),5))
    gains=data("paired_ablation_effects")
    gains=gains.query("width_s==30 and task=='multiclass' and model=='RF' and baseline!='direct'")
    paired=table(gains[["baseline","alternative","improved","lost","groups_changed","delta_macro_f1",
                       "macro_delta_low","macro_delta_high"]],5)
    common=data("common_signal_support")
    union=common[common.width_s==5]
    win=fixed[(fixed.bundle=="ABCD")&(fixed.model=="RF")&(fixed.task=="multiclass")]
    win=win[["width_s","windows","val_macro_f1","val_macro_f1_sd","pooled_oof_macro_f1",
        "session_weighted_macro_f1","common_seconds_macro_f1","window_coverage","least_class_window_coverage"]]
    best=fixed.loc[fixed.groupby(["task","width_s"]).val_macro_f1.idxmax(),["task","width_s","model","bundle",
             "val_macro_f1","val_macro_f1_sd","train_macro_f1","f1_gap"]]
    sparse=data("coverage_sensitivity").query("width_s==30 and score_rule!='at_least_two_thirds'")
    sparse=sparse[["task","fit_rule","score_rule","windows","coverage","accuracy","macro_f1_present","fraction_candidates_correct"]]
    neg=data("rf_group_shuffle").groupby("task",as_index=False).agg(draws=("draw","size"),
             mean=("macro_f1","mean"),sd=("macro_f1","std"),maximum=("macro_f1","max"),
             min_train_classes=("min_classes_seen_train","min"))
    spl=data("split_sensitivity")
    gap=wide(spl,["task","bundle"],"mode","mean_fold_macro_f1")
    fit=data("learning_curves_summary")
    fits=fit[fit.fraction.isin([.25,1])][["task","model","train_sessions_mean","train_macro_f1_mean",
                "val_macro_f1_mean","val_macro_f1_std","val_accuracy_mean","f1_gap_mean"]]
    valid=data("validation_curves_summary").query("task=='multiclass' and parameter=='max_depth'")
    valid=valid.fillna({"setting":"∞"})[["setting","train_macro_f1_mean","val_macro_f1_mean","val_macro_f1_std","f1_gap_mean"]]
    rep=data("repeated_group_results").groupby(["task","model","bundle"],as_index=False).agg(
          mean=("macro_f1","mean"),sd=("macro_f1","std"),low=("macro_f1","min"),high=("macro_f1","max"))
    conf=data("conflict_sensitivity")
    sensitivity=wide(conf,["task","model","bundle"],"drop_both_from_train","macro_f1").rename(
         columns={False:"Crave_in_train",True:"Crave_removed"})
    gs=data("generalization_results")
    valid_domain=gs[gs.status=="evaluated"]
    ctx=data("context_time_challenges")
    ctx=ctx.query("mode=='all_train_apps' and model=='RF'")[["challenge","task","bundle","eval_sessions",
        "eval_groups","accuracy","macro_f1_present","mean_session_accuracy","out_of_eval_labels"]]
    joint=data("joint_environment_support")
    overlap=joint[joint.categories==2]
    within=data("within_context_results")
    within=within[["operator","connection","category","n_classes","model","bundle","sessions","accuracy","macro_f1"]]
    scope=gs[(gs.domain=="scope")&(gs.task=="multiclass")]
    out=f"""# Phase 05 · Kiểm tra khả năng khái quát trên development

Đã kiểm tra {len(grid)} cấu hình cố định × 4 fold. {len(fixed)} cấu hình chính gồm 200 phép so chéo hai tác vụ trực tiếp, năm độ dài, năm bộ biến và bốn thuật toán, cùng mười cấu hình phân cấp. 16 cấu hình chỉ để kiểm tra độ nhạy. Cùng 86 phiên, 76 nhóm cho mọi độ dài. Chưa mở dự đoán test khi lập báo cáo này.

## Đặc trưng thay đổi điểm như thế nào

A gồm năm biến cũ. AB thêm phân vị và phân tán băng thông. C dùng sáu thống kê RTT và số giây có RTT. C_signal bỏ biến đếm. ABC nối băng thông và RTT. D bổ sung đặc trưng động học và khoảng trống. ABD loại toàn bộ RTT. [Định nghĩa từng biến](feature_spec.md).

**Macro F1 nhị phân** · Trung bình không trọng số qua bốn fold ở 30 giây.

{views[0]}

**Macro F1 bảy ứng dụng** · Dự đoán trực tiếp ở 30 giây.

{views[1]}

RF có 60 cây, độ sâu tối đa 12 và ít nhất 3 mẫu mỗi lá. Hybrid dùng cùng RF, purity tối thiểu 0,98 và membership tối thiểu 0,75. HDBSCAN học tối đa 6.000 cửa sổ trong train. Dùng chung hình học không nhãn và tọa độ chiếu trong một fold cho hai tác vụ. Quy tắc cụm chỉ nhìn nhãn train của từng tác vụ. XGBoost và LightGBM có 80 vòng cố định, không early stopping trên fold đánh giá. [Cấu hình đầy đủ](../configs/ablation_plan.json) · [Chi tiết từng fold](../results/ablation_folds.csv) · [Toàn bộ ablation](../results/feature_ablation.csv).

### Thay đổi khi thêm đặc trưng vào RF 7 lớp

Mỗi dòng so phương án sau trừ phương án trước trên đúng 9.416 dự đoán ngoài fold. Improved và lost chỉ đếm thay đổi đúng/sai. Groups_changed đếm nhóm có ít nhất một dự đoán thay đổi. Khoảng phân vị 95% ghép cặp trên 2.000 lần lấy lại nhóm, lấy Macro F1 gộp trên các lần đủ lớp. Không hiệu chỉnh nhiều phép so. Khi khoảng phủ 0, không thể kết luận lợi ích nhất quán. [Mọi cặp](../results/paired_ablation_effects.csv).

{paired}

## Độ dài cửa sổ và mẫu thực sự được chấm

Các cấu hình dẫn đầu của lưới cố định cho từng độ dài. Đây là kết quả mô tả, có thiên lệch khi chọn số cao nhất trong nhiều phép thử. Chọn chính thức còn xét các mô hình nested CV, chi phí và độ dài quan sát.

{table(best,5)}

RF với ABCD, phân loại trực tiếp. Macro F1 theo giây chung dùng trọng số là số giây ghi nhận trong cửa sổ mà cả năm cách chia đều giữ. Giao này có {int(union.common_seconds.sum()):,} giây thuộc {int(union.common_sessions.sum())} phiên. Mỗi cách chia nhận cùng trọng số cho từng giây chung dù có thể sử dụng ngữ cảnh dài ngắn khác nhau. Cột session_weighted_macro_f1 cho mỗi phiên tổng trọng số 1. Cột cuối là độ phủ thấp nhất trong bảy ứng dụng. [Cửa sổ](../results/window_size_comparison.csv) · [Giao theo lớp](../results/common_signal_support.csv).

{table(win,5)}

### Độ nhạy với bản ghi thưa

ABCD, RF, 30 giây. Primary giữ tối thiểu 10 giây, any_observed giữ ít nhất 1 giây và below_cutoff chỉ chấm đoạn có 1–9 giây. Hàng fit primary và score below_cutoff là kiểm tra ngoại suy. Giây thiếu vẫn giữ NaN. Không gán nhãn quan sát cho cửa sổ hoàn toàn rỗng. Coverage là số cửa sổ được chấm chia toàn bộ ứng viên gồm cả khoảng trống. Fraction_candidates_correct là phần ứng viên nhận được dự đoán đúng. Mẫu số này khác accuracy có điều kiện trên cửa sổ được chấm.

{table(sparse,5)}

[Độ nhạy 5, 30 và 60 giây](../results/coverage_sensitivity.csv) · [Từng ứng dụng](../results/coverage_sensitivity_by_app.csv). Độ phủ Netflix thấp làm thay đổi trọng số của lớp này trong accuracy. Điểm khi loại đoạn thưa không đại diện toàn bộ thời gian chạy ứng dụng.

## Overfitting và đối chứng âm

Trung bình Macro F1 trên bốn fold ở 30 giây với RF. Cột random_window_unsafe cố tình đưa cửa sổ cùng file vào cả hai phía, chỉ làm đối chứng. By_file_only tách file nhưng vẫn có thể tách nhóm thu liên quan. Phương án chính là grouped. Các cách chia cũng thay đổi thành phần fold nên chênh lệch không phải ước lượng nhân quả của leakage.

{table(gap,5)}

[Chi tiết độ giao nhóm](../results/split_sensitivity.csv) · [Train và validation của 254 cấu hình](../results/overfitting_analysis.csv).

### Xáo nhãn

Hoán đổi vector nhãn nguyên nhóm giữa các nhóm có cùng số phiên, không đổi cửa sổ trong phiên. RF ABCD, 30 giây, 20 lần, báo Macro F1 gộp ngoài fold. Đối chứng bổ sung cho [50 lần xáo ở Phase 02](../results/session_shuffle.csv). Các nhóm lớn ít hoán đổi được, các lần xáo có phụ thuộc, không chuyển kết quả thành p-value.

{table(neg,5)}

### Học theo số phiên và độ phức tạp

Giữ nguyên validation, lấy 25%, 50%, 75% và 100% số nhóm train. Chọn trước ít nhất một nhóm mỗi lớp, sau đó thêm các nhóm theo hai thứ tự ngẫu nhiên lồng nhau. Số phiên trung bình có phần thập phân. Độ lệch chuẩn giữa bốn fold sau khi lấy trung bình hai thứ tự. Hai đầu đường học cho biết độ nhạy với số phiên. Ở 100% hai thứ tự cho cùng tập huấn luyện.

{table(fits,5)}

Đường validation theo độ sâu RF, giữ min_samples_leaf bằng 3, nhãn ∞ là không giới hạn độ sâu. Thí nghiệm riêng cho số mẫu tối thiểu mỗi lá được giữ ở độ sâu 12.

{table(valid,5)}

[Learning curves](../results/learning_curves_summary.csv) · [Validation curves](../results/validation_curves_summary.csv). Gap nhỏ cần được đọc cùng độ phủ lớp và kiểm tra môi trường. Các mô hình có gap lớn có nguy cơ học đặc thù phiên.

### Thay đổi phân hoạch nhóm

Năm lần chia bốn fold khác nhau, lấy năm seed đầu từ 5042 cho đủ bảy lớp trong mọi fold, không theo điểm. Báo trung bình, độ lệch chuẩn và biên của năm trung bình theo fold. Cùng tập development được tái sử dụng nên đây là phân tích độ nhạy, không phải năm lần kiểm chứng độc lập.

{table(rep,5)}

[Seed và nhóm](../results/repeated_group_splits.csv) · [Điểm từng lần](../results/repeated_group_results.csv).

### Loại cả hai phía của các cặp có tín hiệu chồng lấn

Trong development có {86-int(conf.eval_sessions.iloc[0])} file Crave còn lại của các cặp đã phát hiện ở Phase 02. Tất cả file YouTube bao trùm đã bị loại từ đầu. Hai cột chấm trên cùng {int(conf.eval_sessions.iloc[0])} phiên của sáu ứng dụng khác. Cột đầu giữ Crave trong train, cột sau loại hoàn toàn. Dự đoán Crave ở cột đầu là lỗi. Macro F1 dùng sáu nhãn đích hoặc hai nhãn nhị phân. Không có bằng chứng độc lập để xác nhận nhãn của các đoạn trùng. [Kết quả](../results/conflict_sensitivity.csv).

{table(sensitivity,5)}

## Miền truy cập và thời điểm chưa thấy

Trong {len(gs)} tổ hợp miền × mô hình × tác vụ có {len(valid_domain)} phép đo được và {len(gs)-len(valid_domain)} trường hợp thiếu ít nhất hai lớp chung. Phép thử gỡ mọi nhóm liên quan ở phía train, sau đó chỉ học và chấm các ứng dụng có ở cả hai miền. Giữ lại cả trường hợp không khả thi trong [bảng đầy đủ](../results/generalization_results.csv). Phân biệt Local và Global chỉ kiểm tra được LOL, TFT, VAL, YouTube.

{table(wide(scope,"model","unseen_value","macro_f1"),5)}

Trong {len(joint)} tổ hợp quốc gia, nhà mạng và kết nối, chỉ {len(overlap)} có cả game và video. Tách đồng thời {int(overlap.sessions.sum())} phiên thuộc các tổ hợp này, gỡ nhóm liên quan rồi huấn luyện trên phần còn lại. Thử thứ hai dùng nhóm kết thúc trước 01/08/2024 để dự đoán nhóm bắt đầu từ mốc đó. Giờ nguồn có thể khác múi giờ. Không có mốc thời gian toàn cục cho đủ bảy ứng dụng ở cả hai phía, vì PrimeVideo kết thúc trước khi Crave bắt đầu. [Hỗ trợ theo thời gian](../results/chronology_support.csv) · [Theo môi trường](../results/joint_environment_support.csv).

Bảng sau dùng RF học toàn bộ lớp có ở train. Macro F1 chỉ lấy trung bình trên nhãn thật xuất hiện ở phía đánh giá, dự đoán ngoài tập đó vẫn tính sai. [Cả phương án giới hạn lớp chung](../results/context_time_challenges.csv).

{table(ctx,5)}

Kiểm tra nội bộ cùng quốc gia, operator, kết nối và category. Chỉ dùng môi trường một category có ít nhất hai ứng dụng và tám nhóm. Huấn luyện và chấm ngoài fold trong từng môi trường. Tách riêng độ khó phân biệt ứng dụng sau khi loại bỏ ranh giới game–video.

{table(within,5)}

Các lớp streaming chuyên biệt tập trung ở Rogers 5G Canada, game tại cùng nhà mạng chủ yếu dùng 5GHotspot. Không dùng nhãn môi trường làm đầu vào mô hình. Tuy vậy, RTT, băng thông và mật độ bản ghi có thể mang thông tin gián tiếp. Chưa đủ cơ sở suy rộng cho người dùng, thiết bị, nhà mạng hoặc ứng dụng mới. [Đối chứng trong miền](../results/within_context_results.csv).
"""
    write(REPORT/"development_diagnostics.md",out+env_note("05 · development",[
       "ablate.py","05_collect.py","05_diagnostics.py","05_coverage.py","05_robustness.py","05_dev_report.py"]))
    print(table(gap,5));print(table(rep,5));print(table(sensitivity,5))
if __name__=="__main__":main()
