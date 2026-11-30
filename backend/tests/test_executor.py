"""计算中断重试的幂等性：同一计算单只完成一次、只交接一次。"""
from src.config.settings import ARTIFACTS, Session
from src.constants.workflow import Stage
from src.models.audit import Event
from src.models.dataset import Dataset
from src.models.run import Run
from src.services.executor import claim, execute


def make_rows():
    rows = []
    for tag, split, angle, count in [
        ("R1", "参考", 100.0, 24), ("R2", "参考", 100.0, 24),
        ("V1", "复验", 100.0, 12), ("V2", "复验", 100.0, 12),
    ]:
        for index in range(count):
            rows.append({
                "sample_id": f"PH-T9-{tag}-{index}", "frame": "PH-T9",
                "batch": f"PH-T9-{tag}", "split": split, "phase_deg": angle,
            })
    return rows


def audit_actions():
    with Session() as db:
        return [event.action for event in db.query(Event).all()]


def test_interrupted_run_completes_once_and_stale_lease_cannot_overwrite():
    with Session.begin() as db:
        dataset = Dataset(name="d", checksum="c", rows=make_rows(), author="test")
        db.add(dataset)
        db.flush()
        run = Run(dataset_id=dataset.id, label="复验", parameter=42.0, actor="analyst@demo.local")
        db.add(run)
        db.flush()
        run_id = run.id

    job = claim()
    assert job[0] == run_id
    execute(job)
    with Session() as db:
        run = db.get(Run, run_id)
        assert run.status == Stage.SUCCEEDED.value
        artifact = run.artifact
        result = run.result
    assert (ARTIFACTS / artifact).is_file()
    assert audit_actions().count("run_succeeded") == 1

    # 中断重试：没有可重复认领的任务；僵尸租约重放结果也不会覆盖或重复交接。
    assert claim() is None
    execute((run_id, "stale-lease", 42.0, make_rows()))
    with Session() as db:
        run = db.get(Run, run_id)
        assert run.status == Stage.SUCCEEDED.value
        assert run.result == result
        assert run.artifact == artifact
    assert (ARTIFACTS / artifact).is_file()
    assert not (ARTIFACTS / f"{run_id}-stale-lease.csv").exists()
    assert audit_actions().count("run_succeeded") == 1
