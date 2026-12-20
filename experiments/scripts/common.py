"""Reproducible, local experiment utilities. Import before numerical libraries."""
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
DATA, RESULTS, CFG, FIG, REPORT, MODELS = [ROOT / s for s in (
    "data", "results", "configs", "figures", "reports", "models")]
for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
            "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS",
            "LOKY_MAX_CPU_COUNT", "ARROW_NUM_THREADS"):
    os.environ[var] = "1"
os.environ["MPLBACKEND"] = "Agg"
os.environ["MPLCONFIGDIR"] = str(ROOT/".cache"/"mpl")
import hashlib
import importlib.metadata as metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from time import perf_counter
import warnings
import numpy as np
import pandas as pd
import psutil
import pyarrow
pyarrow.set_cpu_count(1)
pyarrow.set_io_thread_count(1)
warnings.filterwarnings("ignore", message="'force_all_finite' was renamed to 'ensure_all_finite'", category=FutureWarning)
SEED = 42
APPS = ("Crave", "LOL", "Netflix", "PrimeVideo", "TFT", "VAL", "YouTube")
BINARY = ("Gaming", "Streaming")
GAMES = ("LOL", "TFT", "VAL")
OLD = ("mean_mbps", "std_mbps", "max_mbps", "p95_mbps", "burst_ratio")
SNAP = DATA/"doris_traffic_event_fact.parquet"
ARCHIVE = REPO/"benchmark/results/cold_path_20261203_081008.json"
def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
def encode(v):
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, (datetime, Path)):
        return str(v)
    raise TypeError(type(v))
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def save(path, obj):
    write(path, json.dumps(obj, default=encode, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
def write(path, s):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(s)
def csv(name, df):
    p=RESULTS/name
    p.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(df).to_csv(p, index=False, mode="x", lineterminator="\n", encoding="utf-8")
def table(df, digits=4):
    return df.to_markdown(index=False, floatfmt=f".{digits}f")
def facts(cols=None):
    df=pd.read_parquet(SNAP, columns=cols)
    return df
def environment():
    cpu=platform.processor()
    if sys.platform=="win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu=winreg.QueryValueEx(k,"ProcessorNameString")[0].strip()
    return dict(platform=platform.platform(), python=platform.python_version(), cpu=cpu,
                logical_cpus=psutil.cpu_count(), physical_cores=psutil.cpu_count(logical=False),
                ram_gib=round(psutil.virtual_memory().total/2**30,3), threads=1,
                packages=dict(sorted((d.name,d.version) for d in metadata.distributions())))
def env_note(phase, commands, detail=""):
    env=read(RESULTS/"reproducibility.json")["environment"]
    return ("\n\n## Tái lập Phase "+phase+"\n\n"+detail+"\n\n"
            +f"Seed gốc {SEED}. Chạy tuần tự, giới hạn 1 luồng tính toán trên {env['cpu']} "
            +f"({env['ram_gib']:.2f} GiB RAM), Python {env['python']}. "
            +"Phiên bản đầy đủ trong [reproducibility.json](../results/reproducibility.json) và "
            +"[tệp khóa](../configs/requirements.lock). Lệnh từ thư mục gốc, dùng môi trường riêng.\n\n"
            +"~~~powershell\n"+"\n".join(".\\experiments\\.venv\\Scripts\\python.exe -B -u experiments/scripts/"+s for s in commands)+"\n~~~\n")
def guard(phase):
    """Require a verified prior phase before moving the experiment forward."""
    for n in range(1,phase):
        path=REPORT/f"phase_{n:02d}_check.json"
        check=read(path)
        assert check["can_continue"] and check["phase"]==n, n
        for name,digest in check["outputs"].items():
            assert sha(ROOT/name)==digest, name
def finish(n, status, outputs, assertions, blockers=None, can_continue=True):
    assert status in {"PASS","PARTIAL","BLOCKED"}
    assert assertions and all(assertions.values()), assertions
    files={}
    for p in outputs:
        assert p.is_file() and p.stat().st_size, p
        files[p.relative_to(ROOT).as_posix()]=sha(p)
    save(REPORT/f"phase_{n:02d}_check.json",dict(phase=n, verified_utc=now(),status=status,
         checks=assertions,blockers=blockers or [],can_continue=can_continue,outputs=files))
    print("Verified", n, status, len(files), "artifacts", flush=True)
