from collections import defaultdict, deque

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.clock import parse_utc


def erasure_plan(assets, source, *, effective_date):
    """Nhận tài sản, ID nguồn và thời điểm áp dụng UTC.
    Trả {"actions": [...], "audit": [...]} theo thứ tự duyệt theo chiều rộng từ source
    (tài sản con xếp theo ID). Mỗi phần tử có asset_id, action (delete, retain_legal_hold,
    escalate), reason_code, effective_date, owner. Bỏ tài sản có contains_customer_id = false.
    Thiếu owner thì escalate, xét trước legal hold. audit lặp lại actions, thêm trường event.
    Xét legal hold, thiếu owner và chu trình lineage.
    Một nguồn và 2 dẫn xuất đủ điều kiện có thể sinh 3 mục kế hoạch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch7 s73 và s75–s77.
    """
    parse_utc(effective_date)
    by_id = {asset["id"]: asset for asset in assets}
    if source not in by_id:
        raise ValueError("Unknown source asset")
    children = defaultdict(set)
    for asset in assets:
        for parent in asset.get("parent_ids", []):
            children[parent].add(asset["id"])
    queue, seen, actions = deque([source]), set(), []
    while queue:
        identifier = queue.popleft()
        if identifier in seen:
            continue
        seen.add(identifier)
        queue.extend(sorted(children[identifier]))
        asset = by_id[identifier]
        if asset.get("contains_customer_id", True) is False:
            continue
        owner = asset.get("owner")
        if not owner:
            action, reason = "escalate", "MISSING_OWNER"
        elif asset.get("legal_hold", False):
            action, reason = "retain_legal_hold", "LEGAL_HOLD"
        else:
            action, reason = "delete", "SUBJECT_ERASURE"
        actions.append(dict(asset_id=identifier, action=action, reason_code=reason,
                            effective_date=effective_date, owner=owner))
    return {"actions": actions, "audit": [row | {"event": "ERASURE_DECISION"} for row in actions]}


if __name__ == "__main__":
    import argparse
    from lib.io import read_json, write_json
    from lib.paths import FIXTURES, RESULTS

    parser = argparse.ArgumentParser(description="Lập kế hoạch xóa dữ liệu theo lineage")
    parser.add_argument("--graph", type=Path, default=FIXTURES / "s8/asset_graph.json")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/erasure_plan.json")
    args = parser.parse_args()
    graph = read_json(args.graph)
    write_json(args.out, erasure_plan(graph["assets"], graph["source"],
                                    effective_date=graph["effective_date"]))
