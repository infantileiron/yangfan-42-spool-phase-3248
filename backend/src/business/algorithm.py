from .density import CircularDensity
from .dispatch import frame_card
from .observations import group_angles
from .selection import CANDIDATES, select_concentration
from .windows import find_windows


def analyze(rows, parameter):
    output = []
    cards = []
    for frame, groups in sorted(group_angles(rows).items()):
        # 仅用参考批做留一批验证选模；独立复验批不参与选模，只用于验收。
        concentration, holdout = select_concentration(groups["参考"], parameter)
        training = [angle for batch in groups["参考"] for angle in batch.angles]
        model = CircularDensity(training, concentration)
        windows = find_windows(model, parameter)
        row, card = frame_card(frame, groups["复验"], windows, model)
        for target in (row, card):
            target["concentration"] = concentration
            target["holdout_rate"] = round(holdout, 6)
        output.append(row)
        cards.append(card)
    passed = sum(row["decision"] == "待签复验窗口" for row in output)
    return {
        "summary": f"{len(output)} 台绕线架，{passed} 台进入复验窗口签发。",
        "rows": output,
        "metrics": [
            {"label": "留一验证候选核浓度", "value": " / ".join(f"{value:g}" for value in CANDIDATES)},
            {"label": "绕线架", "value": len(output)},
            {"label": "待签绕线架", "value": passed},
            {"label": "首选窗口跨零的绕线架", "value": sum(row["primary_wraps"] for row in output)},
        ],
        "notes": [
            "角度根据编码器原点计量；0° 与 360° 代表同一相位。",
            "窗口供复验班安排测次，模型来自模拟试验，不能作为绕线架控制器的运行参数。",
        ],
        "cards": cards,
        "window_width": parameter,
    }
