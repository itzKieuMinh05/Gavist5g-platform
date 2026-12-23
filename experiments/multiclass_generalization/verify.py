from models import *
import re
from PIL import Image
from sklearn.metrics import f1_score
assert len(man)==122 and man.events.sum()==913987
assert man.related.nunique()==96 and man.conflict.sum()==20
assert len(read('duplicate_audit'))==7381
assert len(read('hyperparameter_results'))==324
assert len(read('cross_validation_results'))==80
assert len(read('model_comparison'))==16
assert len(read('per_class_metrics'))==672
assert len(read('hybrid_routing_metrics'))==24
z=load()
assert set(F)==set('mean_mbps std_mbps max_mbps min_mbps p50_mbps p95_mbps burst_ratio cv_mbps dl_bytes_ratio ul_mbps_mean pkt_len_mean pkt_len_std pkt_len_max artt_mean artt_std artt_p95 artt_jitter udp_ratio events_per_sec'.split())
for i in range(6):
    t,v=partition(z,i)
    assert v.y.nunique()==t.y.nunique()==7
    for j in range(3):
        a=t[t['inner'+str(i)]==j]
        b=t[t['inner'+str(i)]!=j]
        assert not set(a.related)&set(b.related) and a.y.nunique()==b.y.nunique()==7
for file,results in [('predictions','cross_validation_results'),('test_predictions','test_results')]:
    pred=read(file)
    for r in read(results).itertuples():
        a=pred[(pred.outer==r.outer)&(pred.model==r.model)&(pred.features==r.features)]
        _,v=partition(z,r.outer)
        assert a[['session_id','window_id','related','y']].reset_index(drop=True).equals(v[['session_id','window_id','related','y']].reset_index(drop=True).astype({'y':'int64'}))
        assert np.isclose(f1_score(a.y,a.p,labels=list(range(7)),average='macro',zero_division=0),r.f1)
        assert np.isclose((a.p==a.y).mean(),r.accuracy)
        if r.outer==5:
            obj=pickle.loads(Path(f'{r.model}_{r.features}.pkl').read_bytes())
            assert np.array_equal(predict(obj,mat(v,r.features)),a.p)
for k in ['deep_cv','deep_test']:
    for r in read(k).itertuples():
        a=read(f'deep_{r.model}_{r.outer}')
        assert np.isclose(score(a.y,a.p)[1],r.f1)
c=read('coverage_metrics')
assert (c.candidate==c.valid+c.excluded+c['empty']).all()
assert np.allclose(c.correct/c.candidate,c.correct_yield)
for file,n in [('computational_benchmark',80),('deep_benchmark',15)]:
    d=read(file)
    assert len(d)==n and set(d.batch)=={1,128,512,1024,2000}
    assert (d.batch_p95_ms>=d.batch_p50_ms).all()
assert len(list(Path('figures').glob('*.png')))==14
for p in Path('figures').glob('*.png'):
    with Image.open(p) as im:im.verify()
for p in Path('.').glob('*.md'):
    for q in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf8')):
        if not q.startswith('https:'):assert Path(q).exists(),(p,q)
print('PASS: split, 96 tabular and 18 sequence evaluations, artifacts, coverage, benchmarks, figures and local links')
