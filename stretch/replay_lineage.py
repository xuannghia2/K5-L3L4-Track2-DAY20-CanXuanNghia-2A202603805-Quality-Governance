import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.io import canonical, read_jsonl, write_json, write_jsonl
from lib.paths import RESULTS
from lib.runevent import NAMESPACE, PRODUCER, validate


def replay(events, url, out):
    """Nhận đường dẫn JSONL, địa chỉ API và tệp JSON kết quả.
    Trả danh sách mã HTTP đã nhận (theo thứ tự event) và ghi kèm danh sách job vào tệp out.
    Xác thực schema mỗi event trước khi gửi. Phân biệt lỗi HTTP với mã 200 hoặc 201.
    Ca full gửi 8 event. Run A nhận 8 mã HTTP 201.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch7 s75–s82.
    """
    records = read_jsonl(events)
    for event in records:
        validate(event)
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Invalid Marquez endpoint")
    # Marquez persists column lineage only when fields also occur in a schema facet.
    # Enrich transport copies; the original CP4 evidence remains unchanged.
    from collections import defaultdict
    from copy import deepcopy
    fields = defaultdict(set)
    for event in records:
        for output in event["outputs"]:
            for field, details in output.get("facets", {}).get("columnLineage", {}).get("fields", {}).items():
                fields[(output["namespace"], output["name"])].add(field)
                for source in details["inputFields"]:
                    fields[(source["namespace"], source["name"])].add(source["field"])
    transport = deepcopy(records)
    for event in transport:
        for dataset in event["inputs"] + event["outputs"]:
            names = fields[(dataset["namespace"], dataset["name"])]
            if names:
                dataset.setdefault("facets", {})["schema"] = {
                    "_producer": PRODUCER,
                    "_schemaURL": "https://openlineage.io/spec/facets/1-2-0/SchemaDatasetFacet.json",
                    "fields": [{"name": name, "type": "STRING"} for name in sorted(names)]}
        validate(event)
    codes = []
    for event in transport:
        req = Request(url, data=canonical(event).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(req, timeout=30) as response:
            if response.status not in (200, 201):
                raise RuntimeError(f"Marquez rejected the event: HTTP {response.status}")
            codes.append(response.status)
    base = f"{parsed.scheme}://{parsed.netloc}/api/v1"
    namespace = quote(NAMESPACE, safe="")
    with urlopen(f"{base}/namespaces/{namespace}/jobs", timeout=30) as response:
        jobs = json.load(response)
    verified = []
    for name in sorted({event["job"]["name"] for event in records}):
        expected = {e["run"]["runId"] for e in records if e["job"]["name"] == name}
        with urlopen(f"{base}/namespaces/{namespace}/jobs/{quote(name, safe='')}/runs", timeout=30) as response:
            runs = json.load(response)
        actual = {r["id"] for r in runs.get("runs", [])}
        if not expected <= actual:
            raise RuntimeError("Marquez run IDs do not match submitted events")
        verified.append({"job": name, "run_ids": sorted(expected)})
    # Read persisted dependencies through the job API. Marquez 0.51.1's
    # NodeId parser cannot represent this URN, and its runlineage query has
    # an upstream SQL mapping defect. Job details expose the same directed
    # dataset -> job -> dataset relationships without either graph endpoint.
    graphs, observed_edges, expected_edges = {}, set(), set()
    for item in verified:
        name = item["job"]
        with urlopen(f"{base}/namespaces/{namespace}/jobs/{quote(name, safe='')}", timeout=30) as response:
            detail = json.load(response)
        graphs[name] = detail
        terminal = next(e for e in records if e["job"]["name"] == name and e["eventType"] == "COMPLETE")
        for side in ("inputs", "outputs"):
            expected = {(d["namespace"], d["name"]) for d in terminal[side]}
            observed = {(d["namespace"], d["name"]) for d in detail[side]}
            if expected != observed:
                raise RuntimeError(f"Persisted {side} differ from the declared graph for {name}")
            for ns, dataset_name in expected:
                edge = (f"dataset:{ns}:{dataset_name}", f"job:{NAMESPACE}:{name}")
                expected_edges.add(edge if side == "inputs" else edge[::-1])
            for ns, dataset_name in observed:
                edge = (f"dataset:{ns}:{dataset_name}", f"job:{NAMESPACE}:{name}")
                observed_edges.add(edge if side == "inputs" else edge[::-1])
    write_jsonl(Path(out).with_name("marquez_replayed_events.jsonl"), transport)
    write_json(out, {"http_codes": codes, "jobs": jobs, "verified_runs": verified,
                    "lineage": {"endpoint": "namespaces/{namespace}/jobs/{job}", "graphs": graphs,
                                "expected_edges": sorted(expected_edges), "observed_edges": sorted(observed_edges),
                                "matched": observed_edges == expected_edges},
                    "transport_note": "Schema facets added from declared column edges; original CP4 events unchanged. Directed graph compared against persisted job inputs/outputs; avoids Marquez 0.51.1 URN NodeId parsing and upstream SQL defects."})
    return codes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phát lại RunEvent vào Marquez")
    parser.add_argument("--events", type=Path, default=RESULTS / "lineage/full/events.jsonl")
    port = int(os.environ.get("LAB_PORT_BASE", 29200)) + 1
    parser.add_argument("--url", default=f"http://127.0.0.1:{port}/api/v1/lineage")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/marquez_jobs.json")
    args = parser.parse_args()
    replay(args.events, args.url, args.out)
