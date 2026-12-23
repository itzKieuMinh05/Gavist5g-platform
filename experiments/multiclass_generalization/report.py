from models import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
def table(df):
    return df.to_markdown(index=False,floatfmt='.4f')
def link(name):
    return f'![{name}](figures/{name}.png)'
figs=Path('figures')
figs.mkdir(exist_ok=True)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold','axes.titlepad':15,'axes.prop_cycle':matplotlib.cycler(color=['#096b78','#da672e','#64499b','#3868ac'])})
def fig(name,title,x,y,kind='bar',percent=True):
    ax=x.plot(kind=kind,figsize=(10,5.5),rot=20 if kind=='bar' else 0,legend=True,grid=False)
    ax.set_title(title,loc='left')
    ax.set_ylabel(y)
    ax.grid(axis='y',alpha=.2)
    ax.set_axisbelow(True)
    if percent:ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.22),ncol=4,frameon=False)
    plt.tight_layout()
    plt.savefig(figs/(name+'.png'),dpi=155,bbox_inches='tight')
    plt.close()
def scatter(name,title,x,y,df):
    fig,ax=plt.subplots(figsize=(10,5.5))
    for i,r in enumerate(df.itertuples()):
        a,b=getattr(r,x),getattr(r,y)
        ax.scatter(a,b,s=75,label=r.model)
        ax.annotate(str(i+1),(a,b),xytext=(4,4),textcoords='offset points')
    ax.legend([str(i+1)+'  '+s for i,s in enumerate(df.model)],bbox_to_anchor=(1,.95),frameon=False)
    ax.set(title=title,xlabel=x,ylabel=y)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    if x=='batch_p50_ms':ax.set_xscale('log')
    ax.grid(alpha=.2)
    fig.tight_layout()
    fig.savefig(figs/(name+'.png'),dpi=155)
    plt.close(fig)
m=read('model_comparison').sort_values(['features','cv_f1'],ascending=False)
best=m[m.selected].set_index('features')
cv=read('cross_validation_results')
pc=read('per_class_metrics')
controls=read('controls')
cov=read('coverage_metrics')
bench=read('computational_benchmark')
r=read('hybrid_routing_metrics')
s=m[m.features==19].set_index('model')
selected=best.loc[19,'model']
main=s.drop(index='HDBSCAN')
for k,t,cols in [('train_validation','Huấn luyện và kiểm định',['train_f1','cv_f1']),('gap','Chênh lệch Macro F1 giữa train và validation',['gap']),('accuracy','Accuracy theo mô hình',['cv_accuracy','test_acc']),('macro_f1','Macro F1 theo mô hình',['cv_f1','test_f1']),('training_time','Thời gian fit trung bình qua 5 fold',['fit_s'])]:
    fig(k,t+' · 30 s, offline',main[cols],'Giây' if k=='training_time' else 'Tỷ lệ',percent=k!='training_time')
a=controls[controls.control=='all'].groupby(['width','features']).f1.mean().unstack()
fig('window_size','RF cố định · Macro F1 theo cửa sổ',a,'Macro F1')
fig('artt','Ảnh hưởng của ARTT · 30 s, kiểm định nhóm',m[m.model!='HDBSCAN'].pivot(index='model',columns='features',values='cv_f1'),'Macro F1')
curve=controls[(controls.width==30)&controls.control.isin(['curve_0.4','curve_0.7','all'])].groupby(['features','control'])[['train_groups','f1']].mean().reset_index()
fig('learning_curve','RF cố định · học từ các nhóm phiên development',curve.pivot(index='train_groups',columns='features',values='f1'),'Macro F1','line')
fig('hybrid','Thay đổi khi thêm HDBSCAN · 30 s',s.loc[['RF','H+RF','LGBM','H+LGBM'],['cv_f1','test_f1']],'Macro F1')
p=pc[(pc.model==selected)&(pc.features==19)]
fig('per_class_f1',selected+' · F1 từng ứng dụng, offline',p.groupby(['application','stage']).f1.mean().unstack(),'F1')
cm=read('confusion_19_'+selected)[labels].values
f,ax=plt.subplots(figsize=(9,7))
ax.imshow(cm/np.maximum(1,cm.sum(1,keepdims=True)),cmap='Blues',vmin=0,vmax=1)
for i,j in np.ndindex(cm.shape):
    ax.text(j,i,str(cm[i,j]),ha='center',va='center',color='white' if cm[i,j]>.55*cm[i].sum() else '#143246')
ax.set(xticks=range(7),yticks=range(7),xticklabels=labels,yticklabels=labels,xlabel='Dự đoán',ylabel='Nhãn nguồn',title=selected+' · test lịch sử 30 s, màu chuẩn hóa theo hàng')
f.tight_layout()
f.savefig(figs/'confusion_matrix.png',dpi=155)
plt.close(f)
b=bench[(bench.features==19)&(bench.batch==1)]
fig('inference','Một cửa sổ có sẵn đặc trưng · CPU',b.set_index('model')[['batch_p50_ms','batch_p95_ms']],'ms',percent=False)
scatter('latency_accuracy','Accuracy test và độ trễ p50 · 30 s offline','batch_p50_ms','test_acc',b.merge(main.reset_index(),on='model'))
cc=cov[(cov.model=='RF-fixed')&(cov.partition=='test')&(cov.application=='ALL')].copy()
cc['model']=cc.width.astype(str)+' s / '+cc.features.astype(str)
scatter('coverage_accuracy','RF cố định · test lịch sử','coverage','accuracy',cc)
note('DATA_LEAKAGE_AUDIT',f"""# Kiểm toán rò rỉ dữ liệu

[Chuẩn bị dữ liệu](../prepare_colab_dataset.py) tổng hợp theo giây. [Notebook](../GAViST5G_8Class_SOTA_Colab.ipynb) và [mã sinh notebook](../build_colab_notebook.py) tạo cửa sổ không chồng, bù trung vị và chuẩn hóa bằng train, ánh xạ cụm qua kiểm tra nội bộ. RF cũ 100 cây sâu 12, LightGBM 250 cây 31 lá tốc độ 0,06. Đã đối chiếu [bảng thí nghiệm](../results/exp2_sota_benchmark.csv) với [báo cáo](../../report_updated/coldpath.tex) tại 30 s. Bốn cặp accuracy/F1 của LGBM, Hybrid LGBM, RF và Hybrid RF lần lượt 99,16/97,11, 99,09/97,06, 97,47/92,04 và 97,47/92,04 phần trăm. Đây là số công bố nội bộ cho 7 nhãn. [Bài chạy cục bộ](../run_local_8class_check.py), [OOD](../run_external_ood_test.py), [artifact Phase 09](../phase09/models/) và [luồng production](../../scripts/run_cold_ml.py) khác giao thức. Không nạp artifact cũ vào nghiên cứu.

## Phát hiện

- Không thấy chia cùng session_id ở hai phía trong bộ chia cũ. Tuy vậy khi tái dựng seed 42 với 3.079 cửa sổ test, có 6 nhóm liên quan đi qua ranh giới, hai nhóm có xung đột nhãn. [Đếm](legacy_audit.csv).
- Đã kiểm 7.381 cặp tệp. So đa tập hash 64 bit của Time, Source, Destination, Protocol, Length, bỏ ARTT và địa lý. Không có cặp trùng toàn bộ đa tập hai chiều. Có 10 cặp chứa đủ 100% sự kiện của phía nhỏ hơn, tương quan byte trên giây chung trên 0,99999. Cả 10 là Crave và YouTube. Không phân xử nhãn. Hash có xác suất va chạm và tiêu chí không phát hiện mọi phép dịch đồng hồ.
- [Audit](duplicate_audit.csv) nối cặp nếu giao đa tập đạt 80% phía nhỏ hơn hoặc có ít nhất 60 giây chung với Pearson ≥ 0,995. Hợp bắc cầu với 19 cạnh chồng giờ và 15 cạnh cùng chỉ số trận global cùng ngày trong [audit trước](../results/group_edges.csv). Đây là quy tắc phòng ngừa, không chứng minh mọi cạnh cùng người dùng.
- [Chuỗi byte](trajectory_pairs.csv) theo cách của [Phase 02](../scripts/02_leakage.py) đòi cùng vị trí giây thiếu và tỷ số byte+1 từng giây trong hệ số 1,01. Fold −1 là split notebook, 0–4 là outer, 5 là test. 30 s giảm từ 58 cặp trùng và 89 cặp gần trùng tính cả trùng xuống 0 ở từng fold và test. Còn một cặp trùng và 26 cặp gần trùng ở test 10 s. [Ba vector trùng giữa nhóm](collisions.csv) với 15 đặc trưng thuộc VAL, tín hiệu ngắn 95 byte/sự kiện. Tương đồng tín hiệu không đủ chứng minh cùng phiên. Cần thận trọng với 10 s.
- Feature đầu vào chỉ lấy danh sách công bố, không có định danh, nhãn, IP hoặc timestamp tuyệt đối. Hướng truyền suy ra từ địa chỉ private ở bước tổng hợp, vẫn có thể phản ánh môi trường. Không thấy bằng chứng scaler hoặc trung vị dùng test. Chưa kiểm soát mọi tương quan nhà mạng và thiết bị.
- [Tác giả dữ liệu](https://www.researchgate.net/publication/392038832_Descriptor_Gaming_And_Video_Streaming_Traffic_for_5G_Dataset_GAViST5G) mô tả ping máy chủ mười lần cuối phiên. ARTT đưa thông tin tương lai vào dự đoán sớm. Tập 15 biến chỉ dùng tín hiệu tới lúc đóng cửa sổ, chưa xác nhận bằng replay thời gian thực. Chia nhóm không kiểm định ngoại suy thời gian.
- Notebook so nhiều tham số và mô hình trên cùng test. Chọn điểm cao nhất có rủi ro thiên lệch. Không có căn cứ để kết luận có chủ ý chọn seed. Tập lịch sử vẫn bị phơi lộ ở cấp nghiên cứu.

## Chạy lại trên đúng 3.079 cửa sổ cũ

{table(read('legacy_replay'))}

Purge chỉ bỏ các nhóm train có quan hệ test cũ. Phép đối chứng này chạy sau khi khóa lựa chọn. Chênh lệch bao gồm giảm lượng train, không phân lập quan hệ nhân quả. Không trộn với xếp hạng mới.

## Độ nhạy nhãn ở 30 s, RF cố định

{table(controls[(controls.width==30)&controls.control.str.startswith(('omit','common'))].groupby(['features','control'])[['accuracy','f1']].mean().reset_index())}

Omit chỉ bỏ phía được nêu trong 10 cặp ở cả hai phía của mỗi fold. Bỏ Crave hoặc cả cặp làm mất một lớp. Common luôn chấm trên cùng 6 lớp không xung đột, giữ hoặc loại các cặp khỏi train. Điểm của 6 và 7 lớp không so trực tiếp.
""")
note('FEATURE_ABLATION',f"""# Cửa sổ và ARTT

Cấu hình đầy đủ gồm {', '.join(F)}. Bỏ artt_mean, artt_std, artt_p95, artt_jitter để đánh giá riêng khi chưa có phép ping cuối phiên. Cả hai dùng cùng bin và mẫu. Chỉ cấu hình 15 biến thích hợp để khảo sát dự đoán tại thời điểm đóng cửa sổ. Nguồn đo được xác minh trong [audit](DATA_LEAKAGE_AUDIT.md).

## RF cố định trên development

{table(controls[controls.control=='all'].groupby(['width','features']).agg(accuracy=('accuracy','mean'),f1=('f1','mean'),sd=('f1','std')).reset_index())}

RF 32 cây sâu 8, lá 5, tách 10, sqrt, balanced. Chênh lệch ở 30 s giữa 19 và 15 biến là {(a.loc[30,19]-a.loc[30,15])*100:.2f} điểm phần trăm Macro F1. Đây là đối chứng giữ nguyên tham số. So sánh giữa độ rộng còn chịu ảnh hưởng bởi tập cửa sổ hợp lệ thay đổi.

## Test lịch sử với cùng RF

{table(cc[['width','features','candidate','empty','excluded','valid','coverage','accuracy','correct_yield']])}

Coverage = hợp lệ / ứng viên. Accuracy = đúng / hợp lệ. Yield = đúng / ứng viên. Các khoảng thưa vẫn có trong mẫu số yield. [Chi tiết từng ứng dụng](coverage_metrics.csv).

{link('window_size')}
{link('artt')}
{link('coverage_accuracy')}
""")
deep=read('deep_cv').groupby('model').agg(cv_acc=('accuracy','mean'),cv_f1=('f1','mean'),sd=('f1','std'),gap=('gap','mean')).reset_index().merge(read('deep_test')[['model','accuracy','f1']])
def rank(n):
    return table(m[m.features==n][['model','train_accuracy','train_f1','cv_accuracy','accuracy_sd','cv_f1','f1_sd','gap','test_acc','test_f1','selected']])
note('MODEL_COMPARISON',f"""# Đối chứng ở cửa sổ 30 s

Điểm 0–1. Mỗi fold cùng trọng số. Thứ tự theo validation, không xếp theo test. Với HDBSCAN đứng riêng, từ chối bị tính là bỏ sót. [Kết quả](model_comparison.csv) gồm cả tỷ lệ nhận dự đoán, train sau refit và khoảng tin cậy.

## Offline, 19 biến

{rank(19)}

## Không ARTT, 15 biến

{rank(15)}

## Chuỗi 30 × 7 có ARTT, 2 epoch CPU

{table(deep)}

Hai cột cuối là test. Đây là lần train mới theo cùng nhóm, với biểu diễn và ngân sách riêng. Không tái lập số công bố GPU của notebook.

## Ba nhóm QoS

{table(controls[controls.control=='qos'].groupby('features')[['accuracy','f1']].mean().reset_index())}

RF cố định, 5 fold development. Dùng ánh xạ ứng dụng sang eSports_Gaming, LowRTT_OTT và HighRTT_Streaming trong script nguồn. Đây là nhãn quy ước theo ứng dụng, không phải phép đo QoS độc lập.

{link('accuracy')}
{link('macro_f1')}
""")
opens=read('open_set').query("status=='ok'").groupby(['model','unseen'])[['unknown','known','tp','fp','known_correct']].sum().reset_index()
opens['recall']=opens.tp/opens.unknown
opens['f1']=2*opens.tp/(opens.unknown+opens.tp+opens.fp)
opens['false_reject']=opens.fp/opens.known
opens['known_accuracy']=opens.known_correct/opens.known
save(opens,'open_summary')
note('HDBSCAN_HYBRID_EVALUATION',f"""# Định tuyến và từ chối Unknown

## Test có 7 nhãn đã biết

{table(r[r.stage=='test'].drop(columns=['stage','outer']))}

Early là tỷ lệ kết thúc tại cụm. Changed đếm khác biệt so với classifier thuần trên cùng hàng. Fixed và harmed đếm sửa đúng và đổi đúng thành sai. Delta là Hybrid trừ classifier thuần. Unknown_rate là tỷ lệ sẽ bị từ chối nếu bật luật ngoài cụm và xác suất tối đa dưới 0,85. Điểm closed-set dùng dự đoán trước khi từ chối. Overhead tính theo ms/cửa sổ cho một lượt batch, xem thêm [benchmark](COMPUTATIONAL_BENCHMARK.md).

{table(m[m.model=='HDBSCAN'][['features','accepted','test_acc','test_f1']])}

Accepted của HDBSCAN độc lập dùng mẫu số cửa sổ hợp lệ. Không có classifier dự phòng. [Theo fold](hybrid_routing_metrics.csv).

## Giữ lại từng ứng dụng làm Unknown

{table(opens[['model','unseen','recall','f1','false_reject','known_accuracy']])}

Gộp đếm ngoài fold development, 19 biến, RF cố định, cụm leaf 40/8, membership 0,70, purity 0,90. Mỗi lượt bỏ mọi nhóm train chứa ứng dụng giữ lại. RF từ chối dưới 0,85, Hybrid còn yêu cầu là outlier và chưa thoát sớm. Không hiệu chỉnh trên test. Không thể giữ riêng YouTube mà còn đủ sáu lớp huấn luyện vì tất cả Crave đều cùng nhóm YouTube. [Nhật ký](open_set.csv) ghi cả năm trường hợp đó. Sáu phép thử còn lại chưa xác nhận mô hình 7 lớp cộng Unknown trên dữ liệu ngoài.

{link('hybrid')}
""")
chosen=cov[(cov.application=='ALL')&(cov.partition=='test')].merge(best.reset_index()[['features','model']])
note('GENERALIZATION_REPORT',f"""# Khả năng tổng quát hóa trên phiên khác nhóm

{table(best.reset_index()[['features','model','train_f1','cv_f1','f1_sd','gap','test_acc','acc_lo','acc_hi','test_f1','f1_lo','f1_hi','complete_draws']])}

Gap là trung bình Macro F1 train trừ validation của từng fold ngoài. Khoảng 95% theo percentile của 2.000 lần lấy mẫu có hoàn lại 20 nhóm test, giữ nguyên mọi cửa sổ trong nhóm. Accuracy dùng mọi lần lấy mẫu. Macro F1 chỉ dùng lượt đủ cả 7 nhãn, nên là khoảng có điều kiện. Không bao hàm bất định do train lại hay lựa chọn mô hình. Nhóm ít và dữ liệu lịch sử làm giới hạn khả năng suy rộng. Độ lệch giữa các fold, khoảng cách train–validation và độ nhạy ARTT cần được xem cùng nhau. Không thể loại trừ overfitting.

{table(chosen[['features','model','candidate','valid','coverage','correct','accuracy','correct_yield']])}

## Chi tiết test

{table(pc[pc.stage=='test'].merge(best.reset_index()[['features','model']])[['model','application','precision','recall','f1','support']])}

[Chi tiết CV](cross_validation_results.csv) · [Từng lớp](per_class_metrics.csv) · [Bootstrap và refit](model_comparison.csv). Mỗi tệp confusion_N_model.csv có hàng là nhãn thật, cột là dự đoán. Đường học dùng RF cố định, lấy khoảng 40%, 70% và 100% nhóm theo lớp trong train, chấm trên cùng validation. Một lượt con mỗi mức và fold nên đường có thể không đơn điệu.

{link('train_validation')}
{link('gap')}
{link('learning_curve')}
{link('confusion_matrix')}
{link('per_class_f1')}
""")
hardware=json.loads(Path('hardware.json').read_text())
note('COMPUTATIONAL_BENCHMARK',f"""# Hiệu năng cục bộ

AMD Ryzen 7 5700U, {hardware['ram_GiB']:.1f} GiB RAM khả dụng cho hệ điều hành theo psutil, Python {hardware['python']}. Mô hình bảng một luồng, PyTorch CPU hai luồng. Thời lượng quan sát 30 s độc lập với chi phí xử lý. ARTT còn cần đợi kết thúc phiên.

## Tạo đặc trưng từ dữ liệu theo giây trong RAM

{table(read('feature_timing'))}

Bộ trích đặc trưng chạy trên toàn bộ dữ liệu sau khi nạp, 5 lượt đo sau warmup. Amortized là thời gian chia cho số cửa sổ hợp lệ, không phải độ trễ xử lý một cửa sổ riêng.

## Offline 19 biến, một cửa sổ

{table(b[['model','fit_s','load_p50_ms','load_p95_ms','batch_p50_ms','batch_p95_ms','throughput','artifact_bytes']])}

[80 phép đo bảng](computational_benchmark.csv) · [15 phép đo mạng](deep_benchmark.csv). Batch 1, 128, 512, 1024, 2000. Bỏ một lượt làm nóng, đo 100 lần cho batch 1, 20 lần cho batch lớn và 10 lần đọc artifact từ ổ đĩa có thể đã cache. Mỗi lần chọn một đoạn liên tục với seed 42. Throughput = 1000 × batch / p50 ms. Inference gồm bù giá trị, biến đổi cần thiết, định tuyến và chọn lớp. Mạng dùng microbatch tối đa 256. Thời gian fit cuối không gồm tuning, Hybrid cộng thời gian fit hai thành phần. Artifact ở định dạng pickle hoặc pt, chưa nén.

Đỉnh working set tích lũy của tiến trình benchmark bảng {hardware['peak_MiB']:.1f} MiB, mạng {read('deep_benchmark').process_peak_MiB.max():.1f} MiB. Đây là đỉnh toàn tiến trình đo gồm dữ liệu và thư viện, không phải RAM riêng của mỗi mô hình hoặc đỉnh khi tìm tham số. p95 với ít lượt đo chỉ mang tính tham khảo.

Đọc/ghi Doris và end-to-end qua hệ thống chưa đo. Benchmark COLD cũ dùng pipeline và artifact khác. Không cộng thời gian cũ vào số mới.

{link('training_time')}
{link('inference')}
{link('latency_accuracy')}
""")
url='https://arxiv.org/pdf/2307.07756'
literature=[dict(source=url,status='Published',model='LightGBM / XGB / CatBoost',task='2 classes, physical channel',metric='accuracy',value='>95%',setting='section IV, Fig 7, 10 ms, th=150'),dict(source=url,status='Published',model='LightGBM',task='2 classes, physical channel',metric='batch inference',value='>2000 samples in <1 s',setting='section IV, p.5'),dict(source=url,status='Published',model='LightGBM',task='2 classes, physical channel',metric='accuracy',value='92% to 96%',setting='section IV text Fig 9, 10 ms, th=75 to 300')]
for name in ['ET-BERT','YaTC','NetMamba']:
    literature.append(dict(source='../results/sota_literature_2022_2026.csv',model=name,status='Not Reproduced',task='encrypted traffic',metric='qualitative',value='not measured',setting='different representation'))
for row in best.reset_index().itertuples():
    literature.append(dict(source='model_comparison.csv',status='Internal',model=row.model,task='7 apps',metric='accuracy',value=f'{row.test_acc:.4%}',setting=f'30 s / {row.features} features'))
for row in read('legacy_replay').query("protocol=='original' and features==19").itertuples():
    literature.append(dict(source='legacy_replay.csv',status='Reproduced internal baseline',model=row.model,task='7 apps',metric='accuracy',value=f'{row.accuracy:.4%}',setting='notebook split, 30 s'))
save(literature,'sota_comparison')
note('SOTA_COMPARISON',f"""# Đối chiếu nghiên cứu

Đã đọc trực tiếp [Fei và cộng sự, Real-time Traffic Classification for 5G NSA Encrypted Data Flows With Physical Channel Records, 2023]({url}), mục IV–V, trang 5–6.

- Công bố trên khoảng 170.000 bản ghi kênh vật lý, hai loại lưu lượng duyệt web và video YouTube. Máy AMD EPYC-7302, Python 3.9.16. Với cửa sổ 10 ms và ngưỡng lọc 150 TB trên mỗi subframe, bài báo mô tả LightGBM, XGBoost và CatBoost đạt trên 95% accuracy ở phần thảo luận Hình 7.
- Theo văn bản giải thích Hình 9, tăng ngưỡng từ 75 lên 300 làm accuracy LightGBM tăng từ 92% lên 96%. Các con số này được tác giả nêu trực tiếp. Không ước lượng thêm từ độ cao cột.
- **LightGBM** dự đoán hơn 2.000 mẫu trong dưới 1 giây. Không có căn cứ chuyển số này sang RF hoặc coi 10 ms là độ trễ inference từng mẫu. Không tái lập thí nghiệm kênh vật lý.
- [Đối chứng định tính cũ](../results/sota_literature_2022_2026.csv) gồm ET-BERT học biểu diễn byte mã hóa, YaTC dùng biểu diễn dạng ảnh và Transformer, NetMamba dùng kiến trúc trạng thái Mamba. Cả ba ghi Not Reproduced vì biểu diễn đầu vào và cơ chế tiền huấn luyện khác bản tổng hợp theo giây.

[Phân loại nguồn số liệu](sota_comparison.csv) tách published, reproduced internal baseline và internal. Không có giá trị ước lượng từ hình. Dữ liệu, nhãn, thời gian quan sát, giao thức và phần cứng khác nhau nên không xếp hạng chung hoặc tuyên bố vượt SOTA.
""")
def pct(x):
    return f'{x:.2%}'.replace('.',',')
old=read('legacy_replay').query("model=='LGBM'").set_index(['protocol','features'])
assert selected=='CatBoost' and best.at[15,'model']=='XGB'
assert r.query("stage=='test'").changed.sum()==0
note('FINAL_REPORT',f"""# GAViST5G · Kiểm định phân loại COLD

**Chọn theo development ở 30 giây.** CatBoost là ứng viên offline. XGBoost là ứng viên khi chưa có phép đo cuối phiên. Đây là kết quả nghiên cứu nội bộ trên test lịch sử, chưa thay thế mô hình production.

{table(best.reset_index()[['features','model','cv_f1','f1_sd','gap','test_acc','test_f1']])}

**Độ phủ giới hạn giá trị sử dụng.** Trong 4.848 khoảng test, 238 rỗng và 1.969 quá thưa. Còn 2.641 cửa sổ hợp lệ (54,48%). CatBoost đúng trên 53,36% toàn bộ khoảng, XGBoost 51,84%. Không suy rộng accuracy trên cửa sổ hợp lệ ra mọi thời điểm.

**Kiểm chứng 99,16%.** LightGBM tái lập đúng số cũ. Giữ test cũ và bỏ nhóm liên quan khỏi train làm accuracy còn {pct(old.loc[('purge_related',19),'accuracy'])}, Macro F1 từ {pct(old.loc[('original',19),'f1'])} lên {pct(old.loc[('purge_related',19),'f1'])}. Chỉ bỏ ARTT trên split cũ làm accuracy còn {pct(old.loc[('original',15),'accuracy'])}. Các chênh lệch này cho thấy ảnh hưởng của tập biến và phép chia khác nhau. Chưa thể quy toàn bộ điểm cao cho leakage hoặc loại trừ overfitting. Trong giao thức mới HistGB offline đạt {pct(s.at['HistGB','test_acc'])} accuracy test nhưng chỉ {pct(s.at['HistGB','cv_f1'])} Macro F1 validation trung bình. Không đổi lựa chọn sau test.

**Hybrid.** Hai classifier đều giữ nguyên mọi dự đoán test khi thêm HDBSCAN ở cả hai cấu hình. Tỷ lệ thoát sớm 16,28% và 35,29% chưa chứng minh lợi ích tốc độ. Unknown còn giới hạn do xung đột Crave–YouTube. Cần thu thêm phiên độc lập, kiểm tra nguồn nhãn và thời điểm có đặc trưng trước khi cân nhắc triển khai.

| Phase | Trạng thái | Bằng chứng |
|---|---|---|
| 1. Audit | PASS | [Kiểm tra nguồn và phát hiện](DATA_LEAKAGE_AUDIT.md) |
| 2. Nhóm phiên | PASS | [7.381 cặp](duplicate_audit.csv), không giao nhóm theo quy tắc đã định |
| 3. Giao thức | PASS | [Khóa test lịch sử, nested 5 × 3](DATASET_VERSION_AND_SPLIT.md) |
| 4. Đặc trưng | PASS | [10/30/60 s, coverage và yield](FEATURE_ABLATION.md) |
| 5. Điều chuẩn | PASS | [324 lượt tìm tham số](MODEL_REGULARIZATION.md), [HDBSCAN và Hybrid](HDBSCAN_HYBRID_EVALUATION.md) |
| 6. Lựa chọn | PASS | [Gap, CI và từng lớp](GENERALIZATION_REPORT.md) |
| 7. Đối chứng | PARTIAL | [Đủ mô hình](MODEL_COMPARISON.md), mạng dùng ngân sách giảm, chỉ 6/7 phép thử Unknown đủ lớp |
| 8. Tính toán | PARTIAL | [Benchmark CPU](COMPUTATIONAL_BENCHMARK.md), chưa đo Doris và end-to-end |
| 9. Tài liệu | PASS | [So sánh có phân biệt nguồn](SOTA_COMPARISON.md) |
| 10. Bàn giao | PASS | [Tái lập](REPRODUCIBILITY.md), [14 biểu đồ](figures/), [kiểm tra](verify.py) |
""")
