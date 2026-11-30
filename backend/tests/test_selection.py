"""留一批验证选模与等宽相位窗的算法行为。"""
from src.business.algorithm import analyze
from src.business.demo import demo_rows
from src.business.observations import ReelRun
from src.business.selection import select_concentration
from src.business.windows import Window


def batch(name, *angles):
    return ReelRun(name, tuple(float(angle) for angle in angles))


def rows_for(frame, groups):
    rows = []
    for (split, tag), angles in groups.items():
        for index, angle in enumerate(angles):
            rows.append({
                "sample_id": f"{frame}-{tag}-{index}", "frame": frame,
                "batch": f"{frame}-{tag}", "split": split, "phase_deg": float(angle) % 360,
            })
    return rows


def test_leave_one_out_uses_minimum_rate_and_defaults_to_64():
    # 留出的 B 批有一半测次落在另一峰位，任何浓度的最低命中率都是 0.5，并列取默认 64。
    first = batch("R1", *([100.0] * 40))
    second = batch("R2", *([100.0] * 20 + [250.0] * 20))
    concentration, score = select_concentration([first, second], 42)
    assert concentration == 64.0
    assert score == 0.5


def test_supplementary_reference_batch_adds_a_peak():
    # 补录的第三批参考多出一个峰，全部参考批拟合后应出现第二个等宽窗。
    groups = {
        ("参考", "R1"): [100.0] * 30,
        ("参考", "R2"): [100.0] * 30,
        ("参考", "R3"): [100.0] * 20 + [250.0] * 15,
        ("复验", "V1"): [100.0] * 10 + [250.0] * 5,
        ("复验", "V2"): [100.0] * 10 + [250.0] * 5,
    }
    result = analyze(rows_for("PH-T1", groups), 42)
    (row,) = result["rows"]
    assert row["decision"] == "待签复验窗口"
    assert row["windows"] == 2
    centers = {window["center_deg"] for window in result["cards"][0]["windows_detail"]}
    assert centers == {100, 250}
    assert row["concentration"] == 64.0
    assert row["holdout_rate"] > 0.5


def test_window_crossing_zero_counts_hits_as_usual():
    window = Window(356, 42, 0.9)
    assert window.wraps
    assert window.contains(355.0)
    assert window.contains(2.0)
    assert not window.contains(100.0)
    groups = {
        ("参考", "R1"): [356.0] * 24,
        ("参考", "R2"): [356.0] * 24,
        ("复验", "V1"): [358.0] * 12,
        ("复验", "V2"): [2.0] * 12,
    }
    (row,) = analyze(rows_for("PH-T2", groups), 42)["rows"]
    assert row["primary_wraps"] is True
    assert row["blind_share"] == 1.0
    assert row["decision"] == "待签复验窗口"


def test_recheck_batches_stay_out_of_selection_and_keep_original_thresholds():
    # 复验批整体偏离参考峰位：不参与选模（浓度仍为默认 64），验收沿用原门槛判偏移。
    groups = {
        ("参考", "R1"): [100.0] * 24,
        ("参考", "R2"): [100.0] * 24,
        ("复验", "V1"): [300.0] * 12,
        ("复验", "V2"): [300.0] * 12,
    }
    (row,) = analyze(rows_for("PH-T3", groups), 42)["rows"]
    assert row["concentration"] == 64.0
    assert row["blind_share"] == 0.0
    assert row["decision"] == "复验故障组"
    assert row["reason"] == "独立复验或单批命中不足"


def test_demo_scenario_regression():
    result = analyze(demo_rows(), 42)
    rows = {row["sample_id"]: row for row in result["rows"]}
    assert rows["PH-R03"]["decision"] == "待签复验窗口"
    assert rows["PH-R03"]["primary_wraps"] is True
    assert 355 <= rows["PH-R03"]["primary_center"] <= 359
    assert 0.98 <= rows["PH-R03"]["mass"] <= 1.0
    assert rows["PH-R03"]["concentration"] == 64.0
    assert rows["PH-R07"]["decision"] == "复验故障组"
    assert rows["PH-R07"]["blind_share"] == 0.5
    assert rows["PH-R11"]["windows"] == 2
