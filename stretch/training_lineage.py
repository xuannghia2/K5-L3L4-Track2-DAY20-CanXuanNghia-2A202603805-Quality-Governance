import json
from lib.clock import parse_utc, run_id
from lib.runevent import to_wire, dataset
from lib.types import RunContext, DatasetRef
from stretch.ol_facets import NAMESPACE, PRODUCER, MLFLOW_SCHEMA

TRAIN_JOB = "train_cancel_model"


def training_run_record(gate: dict, snapshot: dict, params: dict) -> dict:
    if gate["decision"] != "PUBLISH":
        return {"allowed": False, "reason": "GATE_" + gate["decision"], "tags": {}}
    tags = {"lineage.dataset_name": snapshot["name"], "lineage.dataset_version": snapshot["version"],
            "lineage.dataset_sha256": snapshot["sha256"], "lineage.gate_decision": gate["decision"],
            "lineage.candidate_id": gate["candidate_id"]}
    return {"allowed": True, "reason": None, "tags": {k: str(v) for k, v in tags.items()},
            "dataset": {"name": snapshot["name"], "digest": snapshot["sha256"][:16], "context": "training", "rows": snapshot["rows"]},
            "params": dict(params)}


def training_event(record: dict, mlflow_run_id: str, experiment: str, event_time: str) -> dict:
    if not record["allowed"]:
        raise ValueError("Training is blocked by the publication gate")
    tags = record["tags"]
    version = tags["lineage.dataset_version"]
    event = to_wire(RunContext(run_id(version, TRAIN_JOB), TRAIN_JOB, parse_utc(event_time)), "COMPLETE",
                    [dataset(DatasetRef(NAMESPACE, tags["lineage.dataset_name"], version))], [])
    event["run"]["facets"]["mlflow"] = {"_producer": PRODUCER, "_schemaURL": MLFLOW_SCHEMA,
        "runId": mlflow_run_id, "experiment": experiment, "datasetDigest": record["dataset"]["digest"]}
    return event


def log_to_mlflow(record: dict, tracking_uri: str, experiment: str) -> str:
    if not record["allowed"]:
        raise ValueError("Training is blocked by the publication gate")
    from mlflow import MlflowClient
    from mlflow.entities import Dataset, DatasetInput, InputTag, Param
    client = MlflowClient(tracking_uri=tracking_uri)
    exp = client.get_experiment_by_name(experiment)
    experiment_id = exp.experiment_id if exp else client.create_experiment(experiment)
    run = client.create_run(experiment_id, tags=record["tags"])
    identifier = run.info.run_id
    try:
        client.log_batch(identifier, params=[Param(k, str(v)) for k, v in record["params"].items()])
        data = record["dataset"]
        source = json.dumps({"name": data["name"], "version": record["tags"]["lineage.dataset_version"]})
        dataset_input = DatasetInput(Dataset(data["name"], data["digest"], "code", source),
                                     tags=[InputTag("mlflow.data.context", data["context"])])
        client.log_inputs(identifier, [dataset_input])
        client.set_terminated(identifier, "FINISHED")
    except Exception:
        client.set_terminated(identifier, "FAILED")
        raise
    return identifier
