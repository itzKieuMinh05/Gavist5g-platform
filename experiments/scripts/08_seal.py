"""Bind the approved scope and local evidence in a single inspectable manifest."""
from common import *
import re
from importlib import import_module
from PIL import Image

def main():
    verify=import_module("08_audit")
    audit=verify.audit()
    lock=read(CFG/"model_lock.json")
    split=read(CFG/"split_lock.json")
    rep=read(RESULTS/"reproducibility.json")
    test=read(ROOT/"evaluation"/"test_pass.json")
    assert test["lock_sha256"]==sha(CFG/"model_lock.json")
    reports=[REPORT/f for f in ("executive_summary.md","FINAL_ML_EVALUATION.md","integration_plan.md","professor_feedback_matrix.md")]
    outputs=[*reports,ROOT/"README.md",RESULTS/"final_summary.csv",RESULTS/"application_test_coverage.csv",
             FIG/"summary"/"application_coverage.png",FIG/"summary"/"application_coverage.pdf"]
    for p in outputs:assert p.stat().st_size>1000 or p.name=="application_test_coverage.csv"
    images=list(FIG.rglob("*.png"))
    for p in images:
        with Image.open(p) as im:
            im.verify()
        assert p.with_suffix(".pdf").read_bytes().startswith(b"%PDF-")
    summary=verify.get("final_summary").set_index("id")
    source=verify.get("final_test_metrics").set_index("id")
    pd.testing.assert_frame_equal(source,summary[source.columns],check_exact=True)
    df=verify.get("application_test_coverage")
    app=lock["selections"]["application"]
    assert set(df.application)==set(APPS)
    assert df.correct.sum()==summary.loc[app,"correct"] and df.kept.sum()==summary.loc[app,"windows"]
    assert df.candidates.sum()==summary.loc[app,"candidate_windows"]
    assert abs(df.f1.mean()-summary.loc[app,"macro_f1"])<1e-12
    for p in (ROOT/"scripts").glob("*.py"):
        compile(p.read_text(encoding="utf-8-sig"),p.name,"exec")
    for p in reports:
        content=p.read_text(encoding="utf8")
        assert len(content)>1400 and "\ufffd" not in content and not re.search(r"(?i)\b(?:todo|tbd|nan)\b",content)
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=REPO,text=True).strip()
    assert head==rep["ref_git"]
    phase_checks=[read(REPORT/f"phase_{p:02d}_check.json") for p in range(1,8)]
    phases=[{k:x[k] for k in ("phase","status","verified_utc","blockers")} for x in phase_checks]
    phases.append(dict(phase=8,status="PASS",blockers=[],scope="Internal synthesis, external comparison deferred by user. Awaiting review."))
    artifacts={}
    skipped={"reports/run_manifest.json","reports/phase_08_check.json"}
    for folder in sorted(ROOT.iterdir()):
        if folder.name in (".venv",".cache","__pycache__"):continue
        for p in (sorted(folder.rglob("*")) if folder.is_dir() else [folder]):
            if not p.is_file() or "__pycache__" in p.parts or p.suffix==".pyc":continue
            rel=p.relative_to(ROOT).as_posix()
            if rel in skipped:continue
            artifacts[rel]={"bytes":p.stat().st_size,"sha256":sha(p)}
    for p in outputs:assert p.relative_to(ROOT).as_posix() in artifacts
    record=dict(created_utc=now(),run_id="gavist5g-doris-"+test["lock_sha256"][:12],git_head=head,
        scope="Internal research only. Literature comparison deferred. No production integration.",
        approval_status="awaiting_review",production_changes=False,model_replacement=False,
        phases=phases,primary_report="reports/FINAL_ML_EVALUATION.md",summary="reports/executive_summary.md",
        data_source=rep["data_source"],snapshot_sha256=rep["snapshot_sha256"],split=split,
        environment=rep["environment"],seed=SEED,selected=lock["selections"],lock_utc=lock["locked_utc"],
        test_started_utc=test["started_utc"],test_finished_utc=test["finished_utc"],lock_sha256=test["lock_sha256"],
        test_pass_sha256=sha(ROOT/"evaluation"/"test_pass.json"),test_evaluation_passes=lock["heldout_passes"],
        frozen_model_count=len(lock["models"]),audit=audit,figure_pairs=len(images),
        results={key:summary.loc[mid,["correct","windows","candidate_windows","accuracy","macro_f1","window_coverage","signal_coverage",
                     "single_combined_p50_ms","single_combined_p95_ms","batch_windows_s"]].to_dict() for key,mid in lock["selections"].items()},
        instructions={p.relative_to(REPO).as_posix():sha(p) for p in sorted((REPO/"prompts"/"ml").glob("*.md"))},
        checksum_scope="Paths relative to experiments. Excludes environment, caches, this manifest and its final phase check to avoid cycles.",
        artifact_count=len(artifacts),artifacts=artifacts)
    manifest=REPORT/"run_manifest.json"
    if manifest.exists():
        assert read(manifest)["artifacts"]==artifacts
    else:
        save(manifest,record)
    links=verify.check_links()
    assert links>145
    print("Verified local links",links,"manifest entries",len(artifacts),"figures",len(images),flush=True)
    finish(8,"PASS",[manifest,*outputs],dict(previous_phase_hashes=True,source_integrity=True,
          cv_and_holdout_disjoint=True,metrics_from_sealed_predictions=True,selection_unchanged=True,benchmark_units=True,
          per_class_support_and_coverage=True,figures_open=True,manifest=True,all_local_links=True,
          user_scope_respected=True,no_production_integration=True),can_continue=False)
if __name__=="__main__":
    main()
