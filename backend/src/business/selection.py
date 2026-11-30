"""Select the kernel concentration by leave-one-batch-out validation on reference batches."""
from .density import CONCENTRATION, CircularDensity
from .windows import coverage, find_windows

CANDIDATES = (24.0, 40.0, 64.0, 96.0, 144.0)


def holdout_rates(batches, width, concentration):
    """轮流留出一批参考测次，用其余参考批拟合，返回各留出批的窗口命中率。"""
    rates = []
    for index, held in enumerate(batches):
        training = [angle for offset, batch in enumerate(batches) if offset != index for angle in batch.angles]
        windows = find_windows(CircularDensity(training, concentration), width)
        rates.append(coverage(held.angles, windows))
    return rates


def select_concentration(batches, width):
    """按留一批验证的最低命中率选模型；并列时取最接近默认浓度的候选。"""
    best = None
    for concentration in CANDIDATES:
        score = min(holdout_rates(batches, width, concentration))
        key = (-score, abs(concentration - CONCENTRATION), concentration)
        if best is None or key < best[0]:
            best = (key, concentration, score)
    return best[1], best[2]
