import os,sys,random,json,hashlib,pickle,warnings
from pathlib import Path
from time import perf_counter as clock
os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0,str(Path('_deps').resolve()))
for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:
    os.environ[key]='1'
import numpy as np
import pandas as pd
S=42
SEED=S
P=Path('..')
F=json.loads((P/'results/summary.json').read_text())['features']
assert len(F)==19 and len([x for x in F if not x.startswith('artt')])==15
MIN_OBS_MAP={10:4,30:10,60:20}
source=(P/'build_colab_notebook.py').read_text(encoding='utf8')
# Reuse the original feature extractor and legacy splitter verbatim.
exec(source[source.index('def build_window_dataset'):source.index('def model_size_mb')])
import math
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(rows,name):
    pd.DataFrame(rows).to_csv(name+'.csv',index=False)
def read(name):
    return pd.read_csv(name+'.csv')
def note(name,body):
    Path(name+'.md').write_text(body.strip()+'\n',encoding='utf8')
data=P/'gavist5g_per_second_914k.csv.gz'
