from datetime import datetime
from fractions import Fraction
from math import isfinite
from statistics import mean, stdev


def number(value, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError("Expected a finite nonnegative number")
    return value


def volume_check(baseline: int, observed: int, minimum: float = 0.75) -> dict:
    number(baseline); number(observed); number(minimum)
    if minimum > 1:
        raise ValueError("Minimum must be between zero and one")
    ratio = observed / baseline if baseline else None
    return {"volume_ratio": ratio, "action": "WARN" if ratio is None or ratio < minimum else "PASS"}


def freshness_check(checked_at: str, latest_published_at: str, max_minutes: float = 15) -> dict:
    number(max_minutes, positive=True)
    checked, published = (datetime.fromisoformat(t.replace("Z", "+00:00")) for t in (checked_at, latest_published_at))
    if checked.tzinfo is None or published.tzinfo is None:
        raise ValueError("Timezone is required")
    age = (checked - published).total_seconds() / 60
    if age < 0:
        raise ValueError("Publication is in the future")
    return {"age_minutes": age, "action": "WARN" if age > max_minutes else "PASS"}


def baseline_band(history: list, observed, sensitivity: float = 3, direction: str = "drop") -> dict:
    if len(history) < 2 or direction not in {"drop", "spike", "both"}:
        raise ValueError("Need two history points and a supported direction")
    for value in [*history, observed]:
        number(value)
    number(sensitivity, positive=True)
    expected, std = mean(history), stdev(history)
    lower, upper = expected - sensitivity * std, expected + sensitivity * std
    warn = (direction in {"drop", "both"} and observed < lower) or (direction in {"spike", "both"} and observed > upper)
    return {"expected": round(expected, 2), "lower": round(lower, 2), "upper": round(upper, 2),
            "z_score": round((observed - expected) / std, 2) if std else None,
            "action": "WARN" if warn else "PASS"}


def distribution_check(history: list, observed: dict, value: str = "paid", sensitivity: float = 3) -> dict:
    def share(batch):
        for count in batch.values():
            number(count)
        total = sum(batch.values())
        if not total:
            raise ValueError("Empty distribution")
        return batch.get(value, 0) / total
    current = share(observed)
    return {"share": round(current, 2), **baseline_band([share(b) for b in history], current, sensitivity, "both")}


def slo_check(good: int, total: int, target: float = 0.99) -> dict:
    if type(good) is not int or type(total) is not int or not 0 <= good <= total or not 0 < number(target) < 1:
        raise ValueError("Invalid SLO counts or target")
    if not total:
        return {"sli": None, "budget_remaining": None, "action": "PASS"}
    objective, sli = Fraction(str(target)), Fraction(good, total)
    budget = 1 - Fraction(total - good, 1) / ((1 - objective) * total)
    return {"sli": float(sli), "budget_remaining": float(budget), "action": "PASS" if sli >= objective else "WARN"}
