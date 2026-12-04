from typing import Literal
from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid,
                           logical_type, migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    old, new = contract_columns(base), contract_columns(proposed)
    changes = []
    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", old[field]))
    for field in sorted(new.keys() - old.keys()):
        changes.append(Change(field, "ADD", "BREAKING" if new[field].get("required") else "COMPATIBLE", after=new[field]))
    for field in sorted(old.keys() & new.keys()):
        a, b = old[field], new[field]
        before, after = logical_type(a), logical_type(b)
        if before != after:
            compatible = (before, after) == ("int", "bigint")
            changes.append(Change(field, "TYPE", "COMPATIBLE" if compatible else "BREAKING", before, after))
        before, after = bool(a.get("required")), bool(b.get("required"))
        if before != after:
            changes.append(Change(field, "REQUIRED", "BREAKING" if after else "COMPATIBLE", before, after))
        before, after = enum(a), enum(b)
        if (None if before is None else set(before)) != (None if after is None else set(after)):
            compatible = after is None or (before is not None and set(before) <= set(after))
            changes.append(Change(field, "ENUM", "COMPATIBLE" if compatible else "BREAKING", before, after))
        for attribute, kind in (("description", "DESCRIPTION"), ("classification", "CLASSIFICATION")):
            if a.get(attribute) != b.get(attribute):
                changes.append(Change(field, kind, "COMPATIBLE", a.get(attribute), b.get(attribute)))
    before, after = contract_primary_key(base), contract_primary_key(proposed)
    if before != after:
        changes.append(Change("primary_key", "PRIMARY_KEY", "BREAKING", before, after))
    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    if any(c.classification == "BREAKING" for c in changes):
        return "major"
    return "minor" if any(c.kind != "DESCRIPTION" for c in changes) else "patch"


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")
    changes = classify_changes(base, proposed)
    old, new = version(base), version(proposed)
    bump = required_bump(changes)
    def block(reason, fixture="SKIPPED"):
        return CiResult("BLOCK", reason, fixture, changes)
    major = new[0] > old[0]
    if bump == "major" and not major:
        return block("BREAKING_REQUIRES_MAJOR")
    if new <= old or (bump == "minor" and not (major or new[:2] > old[:2])):
        return block("VERSION_BUMP_TOO_SMALL")
    if major:
        approved = {a.consumer_id for a in trusted_approvals
                    if a.to_version == proposed.document["version"] and a.candidate_sha256 == proposed.sha256}
        if not ownership.required_consumers <= approved:
            return block("MISSING_CONSUMER_APPROVAL")
        if not migration_matches(base, proposed, migration):
            return block("MIGRATION_MISMATCH")
    if not fixture_valid(proposed, rows, migration if major else None):
        return block("FIXTURE_FAILED", "FAIL")
    return CiResult("PASS", "MIGRATION_VERIFIED" if major else "COMPATIBLE_CHANGE", "PASS", changes)
