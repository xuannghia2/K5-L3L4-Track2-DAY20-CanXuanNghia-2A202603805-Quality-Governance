from datetime import datetime
from duckdb import DuckDBPyConnection
from lib.clock import parse_utc
from lib.db import compare_groups, compare_orders
from lib.silver_rules import group_by_key
from lib.types import DedupResult, Event, GateResult


def validate_envelope(raw: object) -> str | None:
    if not isinstance(raw, dict) or raw.get("op") not in ("c", "u"):
        return "BAD_OP"
    after = raw.get("after")
    if not isinstance(after, dict):
        return "MISSING_AFTER"
    source = raw.get("source")
    if not isinstance(source, dict):
        return "MISSING_SOURCE"
    if not isinstance(after.get("order_id"), str) or not after["order_id"].strip():
        return "EMPTY_ORDER_ID"
    seq = source.get("source_seq")
    if type(seq) is not int or not 0 <= seq < 2**63:
        return "BAD_SOURCE_SEQ"
    try:
        parse_utc(after.get("event_at"))
        parse_utc(raw.get("ingest_ts"))
    except ValueError:
        return "BAD_TIMESTAMP"
    if not isinstance(raw.get("ingest_id"), str) or not raw["ingest_id"].strip():
        return "BAD_INGEST_ID"
    return None


def deduplicate(events: list[Event]) -> DedupResult:
    kept, replayed, quarantined = [], [], []
    for key, group in sorted(group_by_key(events).items()):
        ordered = sorted(group, key=lambda e: (e.ingest_ts, e.ingest_id))
        if len({event.payload for event in ordered}) > 1:
            quarantined.extend(event.ingest_id for event in ordered)
        else:
            kept.append(ordered[0])
            replayed.extend(event.ingest_id for event in ordered[1:])
    return DedupResult(kept, sorted(replayed), sorted(quarantined))


def reconcile(con: DuckDBPyConnection, candidate_id: str, cutoff: datetime) -> GateResult:
    upstream_hold, silver_count, groups = compare_groups(con, candidate_id, cutoff)
    orders = compare_orders(con, candidate_id, cutoff)
    if upstream_hold:
        reason = "UPSTREAM_HOLD"
    elif not silver_count:
        reason = "EMPTY_SILVER"
    elif groups:
        reason = "GROUP_MISMATCH"
    else:
        reason = "RECONCILED"
    return GateResult("PUBLISH" if reason == "RECONCILED" else "HOLD", reason, groups, orders)
