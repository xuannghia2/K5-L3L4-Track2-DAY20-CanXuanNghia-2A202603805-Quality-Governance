from datetime import timedelta
from lib.clock import parse_utc, utc


def validate_raci(change_raci: dict) -> dict:
    accountable = [role for role, value in change_raci.items() if value == "A"]
    valid = len(accountable) == 1 and "R" in change_raci.values() and all(v in {"A", "R", "C", "I"} for v in change_raci.values())
    return {"valid": valid, "accountable": accountable[0] if valid else None}


def escalation_decision(incident: dict, charter: dict) -> dict:
    if not validate_raci(charter["change_raci"])["valid"]:
        raise ValueError("RACI needs exactly one accountable and at least one responsible role")
    rule = next((r for r in charter["escalation"] if r["severity"] == incident["severity"]), None)
    if rule is None:
        raise ValueError("Unknown severity")
    return {"incident_id": incident["id"], "decider": rule["decider"], "exception_approver": rule["exception_approver"],
            "respond_by": utc(parse_utc(incident["detected_at"]) + timedelta(minutes=rule["respond_minutes"])),
            "notify": sorted(c["id"] for c in charter["consumers"] if set(c["columns"]) & set(incident["columns"])),
            "consulted": sorted(role for role, value in charter["change_raci"].items() if value == "C"),
            "evidence": ["results/gate.json", "results/ci/summary.json", "results/lineage/full/events.jsonl"]}
