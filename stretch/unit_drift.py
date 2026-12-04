from math import isfinite
from statistics import median


def classify_unit_change(base_props: list, candidate_props: list) -> list:
    def units(props):
        return {p["name"]: next((v.get("value") for v in p.get("customProperties", [])
                                  if v.get("property") == "unit"), None) for p in props}
    old, new = units(base_props), units(candidate_props)
    return [{"column": name, "from": old[name], "to": new[name], "change": "major"}
            for name in sorted(old.keys() & new.keys()) if old[name] != new[name]]


def unit_drift_check(baseline: list, observed: list, low: float = 0.5, high: float = 2.0) -> dict:
    if not 0 <= low <= high or not all(isfinite(v) for v in (low, high)):
        raise ValueError("Invalid ratio band")
    if not baseline or not observed:
        return {"median_ratio": None, "action": "NO_DATA"}
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) for v in [*baseline, *observed]):
        raise ValueError("Non-finite observation")
    base = median(baseline)
    if not base:
        return {"median_ratio": None, "action": "NO_DATA"}
    ratio = median(observed) / base
    return {"median_ratio": round(ratio, 3), "action": "PASS" if low <= ratio <= high else "BLOCK"}
