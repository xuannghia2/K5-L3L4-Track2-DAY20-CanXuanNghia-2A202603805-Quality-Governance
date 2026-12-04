import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.io import canonical, read_jsonl, write_json
from lib.paths import RESULTS
from lib.runevent import NAMESPACE, validate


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
    codes = []
    for event in records:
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
    with urlopen(f"{base}/lineage?nodeId=" + quote(f"dataset:{NAMESPACE}:silver.orders", safe=""), timeout=30) as response:
        graph = json.load(response)
    write_json(out, {"http_codes": codes, "jobs": jobs, "verified_runs": verified, "lineage": graph})
    return codes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phát lại RunEvent vào Marquez")
    parser.add_argument("--events", type=Path, default=RESULTS / "lineage/full/events.jsonl")
    port = int(os.environ.get("LAB_PORT_BASE", 29200)) + 1
    parser.add_argument("--url", default=f"http://127.0.0.1:{port}/api/v1/lineage")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/marquez_jobs.json")
    args = parser.parse_args()
    replay(args.events, args.url, args.out)
