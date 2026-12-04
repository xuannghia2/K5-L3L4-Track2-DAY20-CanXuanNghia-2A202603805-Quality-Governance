from collections import defaultdict
from lib.clock import parse_utc


def check_training(rows):
    future, splits = set(), defaultdict(set)
    for row in rows:
        if parse_utc(row["available_at"]) > parse_utc(row["prediction_at"]):
            future.add(row["feature_id"])
        splits[row["order_id"]].add(row["split"])
    overlap = sorted(order for order, values in splits.items() if len(values) > 1)
    return {"decision": "HOLD" if future or overlap else "PASS", "future_features": sorted(future), "overlap_orders": overlap}
