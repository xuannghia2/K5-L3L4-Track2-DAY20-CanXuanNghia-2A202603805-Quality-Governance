from copy import deepcopy
from datetime import timedelta
from lib.clock import parse_utc, run_id
from lib.runevent import to_wire, dataset
from lib.types import RunContext, DatasetRef
from stretch.ol_facets import NAMESPACE, PRODUCER, PARENT_SCHEMA, JOB_TYPE_SCHEMA


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    if failed_task is not None and failed_task not in {t["task_id"] for t in tasks}:
        raise ValueError("Unknown failed task")
    batch, events = f"{dag_id}/{logical_date}", []
    start = parse_utc(logical_date)
    parent = {"_producer": PRODUCER, "_schemaURL": PARENT_SCHEMA,
              "run": {"runId": run_id(batch, dag_id)}, "job": {"namespace": NAMESPACE, "name": dag_id}}
    parent["root"] = {"run": dict(parent["run"]), "job": dict(parent["job"])}
    def emit(job, state, kind, inputs=(), outputs=()):
        context = RunContext(run_id(batch, job), job, start + timedelta(seconds=len(events)))
        event = to_wire(context, state, [dataset(DatasetRef(NAMESPACE, d)) for d in inputs],
                        [dataset(DatasetRef(NAMESPACE, d)) for d in outputs] if state == "COMPLETE" else [])
        event["job"]["facets"]["jobType"] = {"_producer": PRODUCER, "_schemaURL": JOB_TYPE_SCHEMA,
            "processingType": "BATCH", "integration": "AIRFLOW", "jobType": kind}
        if kind == "TASK":
            event["run"]["facets"]["parent"] = deepcopy(parent)
        events.append(event)
    emit(dag_id, "START", "DAG")
    failed = False
    for task in tasks:
        job = f"{dag_id}.{task['task_id']}"
        emit(job, "START", "TASK", task["inputs"])
        failed = task["task_id"] == failed_task
        emit(job, "FAIL" if failed else "COMPLETE", "TASK", task["inputs"], task["outputs"])
        if failed:
            break
    emit(dag_id, "FAIL" if failed else "COMPLETE", "DAG")
    return events


def derive_task_graph(events: list) -> list:
    completed = [e for e in events if e["eventType"] == "COMPLETE" and "parent" in e["run"].get("facets", {})]
    edges = set()
    for a in completed:
        for b in completed:
            if a["run"]["runId"] == b["run"]["runId"]:
                continue
            if a["run"]["facets"]["parent"]["run"] != b["run"]["facets"]["parent"]["run"]:
                continue
            outputs = {(d["namespace"], d["name"]) for d in a["outputs"]}
            inputs = {(d["namespace"], d["name"]) for d in b["inputs"]}
            for _, name in outputs & inputs:
                edges.add((a["job"]["name"], b["job"]["name"], name))
    return [dict(upstream=a, downstream=b, dataset=d) for a, b, d in sorted(edges)]


def generate_evidence(out):
    """Run the public synthetic cases and emit reproducible evidence for S1, S3, S5–S14.

    S2 and S4 use their separate CLI entry points; this function does not fabricate their service results.
    """
    from dataclasses import asdict
    from pathlib import Path
    import json
    import os
    import platform
    import subprocess
    from tempfile import TemporaryDirectory
    from lib.fixtures import cp2, cp5
    from lib.io import read_json, write_json, write_jsonl, write_text
    from lib.paths import FIXTURES, ROOT
    from lib.clock import utc
    from lab_api import decide
    from stretch.gx_suite import check
    from stretch.draft_contract import run as draft_run
    from stretch.erasure import erasure_plan
    from stretch.volume import volume_check, freshness_check, baseline_band, distribution_check, slo_check
    from stretch.training_gate import check_training
    from stretch.unit_drift import classify_unit_change, unit_drift_check
    from stretch.escalation import validate_raci, escalation_decision
    from stretch.training_lineage import training_run_record, log_to_mlflow, training_event
    from stretch.quality_metrics import render_metrics
    from stretch.retention import contract_retention_days, retention_plan, dsar_deadlines
    from stretch.ol_facets import validate_full
    out = Path(out)
    dest = out / "stretch"
    dest.mkdir(parents=True, exist_ok=True)
    raw, _ = cp2("replay")
    row = raw[0]["after"] | {"source_seq": raw[0]["source"]["source_seq"]}
    gx = {"clean": check([row]), "duplicate_key": check([row, row]),
          "invalid_amount_type": check([row | {"amount_vnd": "240000"}]),
          "incomplete_and_invalid": check([row | {"customer_id": " ", "status": "invalid", "amount_vnd": -1}])}
    if gx != {"clean": True, "duplicate_key": False, "invalid_amount_type": False, "incomplete_and_invalid": False}:
        raise RuntimeError("GX does not agree with Q03–Q05")
    write_json(dest / "gx_parity.json", {"checkpoint": "orders_checkpoint", "cases": gx})
    opa = os.environ.get("LAB_OPA_BIN", "opa")
    policy = subprocess.run([opa, "test", str(ROOT / "policy"), "--format=json"], capture_output=True, text=True, check=True)
    write_text(dest / "opa_policy_tests.json", policy.stdout)
    principals, requests, _ = cp5()
    from dataclasses import replace
    cases = requests + [replace(requests[i % len(requests)], region=region)
                        for i, region in enumerate(("CENTRAL", "NORTH", "SOUTH", None) * 3)]
    parity = []
    for req in cases:
        principal = principals.get(req.principal_id)
        raw = json.dumps({"principal": asdict(principal) if principal else None, "request": asdict(req)})
        process = subprocess.run([opa, "eval", "-I", "-d", str(ROOT / "policy/orders_authz.rego"), "data.orders_authz"],
                                 input=raw, capture_output=True, text=True, check=True)
        got = json.loads(process.stdout)["result"][0]["expressions"][0]["value"]
        wanted = asdict(decide(principal, req))
        actual = {"allow": got["allow"], "reason": got["reason"], "region": got.get("region")}
        if wanted != actual:
            raise RuntimeError("Python/OPA policy mismatch")
        parity.append({"request_id": req.request_id, "requested_region": req.region, "python": wanted, "opa": actual})
    write_json(dest / "opa_parity.json", {"matched": len(parity), "total": len(cases), "cases": parity})
    draft_run(out)
    signals = read_json(FIXTURES / "s6/signals.json")
    volume, fresh, dist, slo = (signals[k] for k in ("volume", "freshness", "distribution", "slo"))
    write_json(dest / "observability.json", {
        "volume": volume_check(1000, volume["observed"]), "freshness": freshness_check(**fresh),
        "baseline_band": baseline_band(volume["history"], volume["observed"]),
        "distribution": distribution_check(dist["history"], dist["observed"]), "slo": slo_check(**slo)})
    cutoff = "2026-12-03T02:00:00Z"
    row = dict(order_id="O-1", split="train", feature_id="late", prediction_at=cutoff, available_at="2026-12-03T02:00:01Z")
    write_json(dest / "training_gate.json", check_training([row, row | {"split": "test", "feature_id": "on_time", "available_at": cutoff}]))
    graph = read_json(FIXTURES / "s8/asset_graph.json")
    write_json(dest / "erasure_plan.json", erasure_plan(graph["assets"], graph["source"], effective_date=graph["effective_date"]))
    units = read_json(FIXTURES / "s9/contracts.json")
    write_json(dest / "unit_drift.json", {"changes": classify_unit_change(units["base"], units["candidate"]),
        "runtime": unit_drift_check(units["baseline_values"], units["observed_values"])})
    charter = read_json(FIXTURES / "s10/charter.json")
    write_json(dest / "escalation.json", {"raci": validate_raci(charter["change_raci"]),
        "decision": escalation_decision(charter["incident"], charter)})
    dag = read_json(FIXTURES / "s11/dag.json")
    success = dag_run_events(**dag)
    failed = dag_run_events(**dag, failed_task="publish_gold")
    for event in success + failed:
        validate_full(event)
    write_jsonl(dest / "airflow_events.jsonl", success)
    write_jsonl(dest / "airflow_failed_events.jsonl", failed)
    write_json(dest / "task_graph.json", {"mode": "fixture_simulation", "edges": derive_task_graph(success), "failed_edges": derive_task_graph(failed)})
    training = read_json(FIXTURES / "s12/training.json")
    record = training_run_record(training["gate_publish"], training["snapshot"], training["params"])
    with TemporaryDirectory(prefix="mlflow-", dir=ROOT / ".work", ignore_cleanup_errors=True) as scratch:
        uri = "sqlite:///" + (Path(scratch) / "mlflow.db").resolve().as_posix()
        identifier = log_to_mlflow(record, uri, "n20_cancel")
        from mlflow import MlflowClient
        run = MlflowClient(tracking_uri=uri).get_run(identifier)
        event = training_event(record, identifier, "n20_cancel", "2026-12-04T02:00:00Z")
        validate_full(event)
        write_json(dest / "mlflow_record.json", {"record": record, "stored_tags": dict(run.data.tags),
            "stored_input_digest": run.inputs.dataset_inputs[0].dataset.digest, "run_id": identifier,
            "gate_hold": training_run_record(training["gate_hold"], training["snapshot"], training["params"])})
        write_jsonl(dest / "training_events.jsonl", [event])
    metrics = read_json(FIXTURES / "s13/quality.json")
    write_text(dest / "quality.prom", render_metrics(metrics["rules"], "WARN", metrics["finished_at"]))
    write_text(dest / "quality_hold.prom", render_metrics(metrics["rules"], "HOLD", metrics["finished_at"]))
    retention = read_json(FIXTURES / "s14/retention.json")
    write_json(dest / "retention.json", {"contract_days": contract_retention_days(retention["contract"]),
        "plan": retention_plan(retention["assets"], retention["now"]),
        "delete_request": dsar_deadlines("delete", "2026-12-30T09:00:00Z", retention["holidays"]),
        "delete_request_extended": dsar_deadlines("delete", "2026-12-30T09:00:00Z", retention["holidays"], extended=True)})
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    write_json(dest / "provenance.json", {"commit": commit, "python": platform.python_version(), "platform": platform.platform(),
        "llm_mode": os.environ.get("LLM_MODE", "mock"), "airflow_mode": "fixture_simulation", "mlflow_backend": "local_sqlite",
        "source": "Public synthetic fixtures; no hidden cases or real personal data."})


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description="Generate reproducible stretch evidence")
    parser.add_argument("--out", type=Path, default=Path("results"))
    generate_evidence(parser.parse_args().out)
