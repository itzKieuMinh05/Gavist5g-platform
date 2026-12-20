"""Single-threaded estimators and fixed search budget. Serializable only under experiments/."""
from common import *
from records import category
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.neighbors import KNeighborsClassifier
from sklearn.dummy import DummyClassifier
from sklearn.metrics import f1_score
import hdbscan
import xgboost as xgb
import lightgbm as lgb
import joblib

GRID={
 "Dummy":[dict(strategy="prior")],
 "Logistic":[dict(C=v,solver="lbfgs",max_iter=2000,class_weight="balanced",tol=.0001) for v in [.1,2.]],
 "DecisionTree":[dict(max_depth=depth,min_samples_leaf=leaf,class_weight="balanced") for depth,leaf in [(5,12),(10,5)]],
 "KNN":[dict(n_neighbors=v,weights="distance",algorithm="brute",p=2) for v in [7,21]],
 "SVM":[dict(kernel="rbf",C=v,gamma="scale",class_weight="balanced",cache_size=256) for v in [1.,6.]],
 "RF":[dict(n_estimators=80,max_depth=depth,min_samples_leaf=leaf,max_features="sqrt",
      max_samples=.80,class_weight="balanced_subsample") for depth,leaf in [(8,4),(15,2)]],
 "XGBoost":[dict(n_estimators=110,max_depth=d,learning_rate=.09,subsample=.85,colsample_bytree=.8,
      reg_alpha=.1,reg_lambda=2.,min_child_weight=4,tree_method="hist",max_bin=128) for d in [3,5]],
 "LightGBM":[dict(n_estimators=110,max_depth=d,num_leaves=leaves,learning_rate=.09,min_child_samples=15,
      subsample=.85,subsample_freq=1,colsample_bytree=.8,reg_alpha=.1,reg_lambda=2.,max_bin=127,
      verbosity=-1,force_col_wise=True,deterministic=True) for d,leaves in [(4,12),(7,24)]],
}
ROUTES=[dict(purity=.90,membership=.50),dict(purity=.98,membership=.75),dict(purity=.995,membership=.90)]
HDB=dict(min_cluster_size=60,min_samples=10,prediction_data=True,core_dist_n_jobs=1,cluster_selection_method="eom")
CLUSTER_CAP=6000
TASKS=("binary","multiclass","hierarchical")
def labels(task):
    return BINARY if task=="binary" else APPS
def y_of(df,task):
    return df["category" if task=="binary" else "application"].to_numpy()
def macro(y,p,task):
    return f1_score(y,p,labels=labels(task),average="macro",zero_division=0)
def measure(y,p,task):
    return dict(accuracy=float(np.mean(y==p)),macro_f1=float(macro(y,p,task)))
def simple(name,p):
    if name=="Dummy": return DummyClassifier(**p)
    if name=="Logistic":return LogisticRegression(random_state=SEED,**p)
    if name=="DecisionTree": return DecisionTreeClassifier(random_state=SEED,**p)
    if name=="KNN":return KNeighborsClassifier(n_jobs=1,**p)
    if name=="SVM":return SVC(random_state=SEED,**p)
    if name=="RF":return RandomForestClassifier(random_state=SEED,n_jobs=1,**p)
    if name=="XGBoost":return xgb.XGBClassifier(random_state=SEED,n_jobs=1,**p)
    if name=="LightGBM":return lgb.LGBMClassifier(random_state=SEED,n_jobs=1,**p)
    raise KeyError(name)
def basic_config(task,name,params,steps=None):
    return dict(task=task,name=name,params=params,steps=steps or {})
def routing_config(task,name,route,rf=None):
    return dict(task=task,name=name,route=route,rf=rf if name=="Hybrid" else None,
                cluster=HDB.copy(),cluster_cap=CLUSTER_CAP)
class Stage:
    def __init__(self,name,params):
        self.name=name
        self.params=params.copy()
    def fit(self,x,y,validation=None):
        self.fill=SimpleImputer(strategy="median",keep_empty_features=True)
        z=self.fill.fit_transform(x)
        self.scale=StandardScaler().fit(z) if self.name in ("KNN","Logistic","SVM") else None
        if self.scale is not None:
            z=self.scale.transform(z)
        self.classes_,ids=np.unique(y,return_inverse=True)
        assert len(self.classes_)>=2
        p=self.params.copy()
        options={}
        if validation is not None and self.name in ("LightGBM","XGBoost"):
            xv,yv=validation
            assert set(yv)<=set(self.classes_)
            options["eval_set"]=[(self.transform(xv),np.searchsorted(self.classes_,yv))]
            if self.name=="XGBoost":
                p["early_stopping_rounds"]=12
                options["verbose"]=False
            else:
                options["callbacks"]=[lgb.early_stopping(12,verbose=False)]
        self.learner=simple(self.name,p).fit(z,ids,**options)
        self.rounds=None
        if options:
            self.rounds=int(self.learner.best_iteration+1 if self.name=="XGBoost" else self.learner.best_iteration_)
        return self
    def transform(self,x):
        z=self.fill.transform(x)
        return self.scale.transform(z) if self.scale is not None else z
    def predict(self,x):
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore",message="X does not have valid feature names.*",category=UserWarning)
            return self.classes_[self.learner.predict(self.transform(x)).astype(int)]
class TreeOfModels:
    def __init__(self,cfg):
        self.cfg=cfg
    def fit(self,x,y,validation=None):
        self.stages={}
        self.rounds={}
        hierarchy=self.cfg["task"]=="hierarchical"
        for key in (["root",*BINARY] if hierarchy else ["root"]):
            def subset(x,y):
                if not hierarchy: return x,y
                c=category(y)
                if key=="root":return x,c
                return x[c==key],y[c==key]
            p=self.cfg["params"].copy()
            if key in self.cfg["steps"]:p["n_estimators"]=self.cfg["steps"][key]
            stage=Stage(self.cfg["name"],p).fit(*subset(x,y),validation=subset(*validation) if validation is not None else None)
            self.stages[key]=stage
            if stage.rounds is not None:self.rounds[key]=stage.rounds
        return self
    def predict(self,x):
        p=self.stages["root"].predict(x)
        if self.cfg["task"]=="hierarchical":return self.children(x,p)
        return p
    def children(self,x,gates):
        out=np.empty(len(x),dtype=object)
        for c in BINARY:
            k=gates==c
            if k.any():out[k]=self.stages[c].predict(x[k])
        return out
    def errors(self,x,y,p):
        true_gate=category(y); pred_gate=category(p)
        oracle=self.children(x,true_gate)
        fail=true_gate!=pred_gate
        assert np.all(p[~fail]==oracle[~fail])
        return dict(windows=len(y),gate_errors=int(fail.sum()),child_errors_with_right_gate=int(((p!=y)&~fail).sum()),
                    wrong_total=int((p!=y).sum()),oracle_correct=int((y==oracle).sum()),
                    oracle_accuracy=float(np.mean(oracle==y)),oracle_f1=macro(y,oracle,"multiclass"),
                    gate_cost_accuracy=float(np.mean(oracle==y)-np.mean(p==y)))

class Density:
    """Unsupervised geometry. Only the training sample and its labels determine cluster rules."""
    def __init__(self,params,cap):
        self.params=params
        self.cap=cap
    def fit(self,x):
        self.rows=np.sort(np.random.default_rng(SEED).choice(len(x),min(len(x),self.cap),replace=False))
        sample=x[self.rows]
        self.impute=SimpleImputer(strategy="median",keep_empty_features=True)
        self.scale=StandardScaler()
        z=self.scale.fit_transform(self.impute.fit_transform(sample))
        self.cluster=hdbscan.HDBSCAN(**self.params).fit(z)
        self.ids=np.unique(self.cluster.labels_[self.cluster.labels_>=0])
        return self
    def rules(self,y):
        labels=y[self.rows]
        rules={}
        for cid in self.ids:
            lab,cnt=np.unique(labels[self.cluster.labels_==cid],return_counts=True)
            index=cnt.argmax()
            rules[int(cid)]=(str(lab[index]),float(cnt[index]/cnt.sum()),int(cnt.sum()))
        return rules
    def project(self,x):
        if not len(self.ids):
            return np.full(len(x),-1,dtype=int),np.zeros(len(x))
        z=self.scale.transform(self.impute.transform(x))
        return hdbscan.approximate_predict(self.cluster,z)
def choose_route(project,rules,threshold):
    clusters,strengths=project
    p=np.full(len(clusters),"Unknown",dtype=object)
    for cid,(label,purity,_) in rules.items():
        if purity>=threshold["purity"]:
            p[(clusters==cid)&(strengths>=threshold["membership"])]=label
    return p
class RouteModel:
    def __init__(self,cfg):
        self.cfg=cfg
    def fit(self,x,y):
        self.density=Density(self.cfg["cluster"],self.cfg["cluster_cap"]).fit(x)
        self.rules=self.density.rules(y)
        self.fallback=TreeOfModels(self.cfg["rf"]).fit(x,y) if self.cfg["rf"] else None
        return self
    def routed(self,x):
        clusters,strengths=self.density.project(x)
        p=choose_route((clusters,strengths),self.rules,self.cfg["route"])
        fb=p=="Unknown"
        if self.fallback is not None and fb.any():
            p[fb]=self.fallback.predict(x[fb])
        return p,~fb,clusters,strengths
    def predict(self,x):
        return self.routed(x)[0]
def estimator(cfg):
    return RouteModel(cfg) if cfg["name"] in ["Hybrid","HDBSCAN"] else TreeOfModels(cfg)
def route_metrics(y,p,mask,task):
    keep=p!="Unknown"
    return dict(coverage=float(keep.mean()),unknown=int((~keep).sum()),cluster_coverage=float(mask.mean()),
        accepted_macro_f1=macro(y[keep],p[keep],task) if keep.any() else None,
        accepted_accuracy=float(np.mean(p[keep]==y[keep])) if keep.any() else None,
        routed_accuracy=float(np.mean(p[mask]==y[mask])) if mask.any() else None,
        routed_macro_f1=macro(y[mask],p[mask],task) if mask.any() else None)
