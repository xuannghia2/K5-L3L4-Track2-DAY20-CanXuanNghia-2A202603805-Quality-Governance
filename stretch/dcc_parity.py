import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.harness import ci_matrix
from lib.io import read_jsonl, read_yaml, write_json
from lib.paths import CONTRACTS, FIXTURES, RESULTS, ROOT, SCHEMAS


def run(out):
    """Nhận thư mục đích cho JUnit và JSON parity.
    Trả danh sách kết quả DCC và core theo ca, đồng thời ghi out/dcc_parity.json dạng
    {"cases": [{"case", "core", "breaking_exit", "ci_exit", ...}], "explanation": "..."}.
    Báo lỗi rõ nếu thiếu CLI. Ghi kết quả CLI kể cả khi phát hiện breaking.
    Ghi 3 ca đối chiếu cho 1 minor và 2 major.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s38–s44.
    """
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    binary = os.environ.get("LAB_DCC_BIN") or shutil.which("datacontract")
    if binary:
        command = [binary]
    else:
        uv = os.environ.get("LAB_UV_BIN") or shutil.which("uv")
        if not uv:
            raise RuntimeError("Install uv or set LAB_DCC_BIN to datacontract-cli 1.2.12")
        command = [uv, "tool", "run", "--python", "3.12", "--from", "datacontract-cli[duckdb]==1.2.12", "datacontract"]
    core = ci_matrix(out / "core")
    records = []
    with TemporaryDirectory(prefix="dcc-", dir=out) as temporary:
        temporary = Path(temporary)
        # Write with a backwards-compatible DuckDB storage version for the separate DCC adapter.
        database = temporary / "orders.duckdb"
        with duckdb.connect(str(database), config={"storage_compatibility_version": "v1.4.0"}) as con:
            con.execute("CREATE TABLE orders (order_id VARCHAR PRIMARY KEY, customer_id VARCHAR NOT NULL, order_status VARCHAR NOT NULL, amount_vnd INTEGER NOT NULL, currency VARCHAR NOT NULL)")
            rows = read_jsonl(FIXTURES / "cp3/orders_v2.jsonl")
            con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)",
                            [[r[k] for k in ("order_id", "customer_id", "order_status", "amount_vnd", "currency")] for r in rows])
        for name, result in core.items():
            candidate = FIXTURES / "cp3" / ("minor_rename.odcs.yaml" if name == "minor_rename" else "major.odcs.yaml")
            document = read_yaml(candidate)
            document["servers"] = [{"server": "lab", "type": "duckdb", "database": str(database)}]
            adapter = temporary / (name + ".odcs.yaml")
            adapter.write_text(yaml.safe_dump(document, allow_unicode=True, sort_keys=False), encoding="utf-8")
            commands = {
                "breaking": command + ["breaking", str(CONTRACTS / "orders.odcs.yaml"), str(candidate)],
                "ci": command + ["ci", str(adapter), "--server", "lab", "--json-schema", str(SCHEMAS / "odcs-3.2.0.json"),
                                   "--output-format", "junit", "--output", str(out / (name + ".xml"))],
            }
            exits = {}
            for phase, args in commands.items():
                process = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                                         encoding="utf-8", errors="replace", timeout=180,
                                         env=dict(os.environ) | {"PYTHONUTF8": "1", "NO_COLOR": "1"})
                (out / (name + "." + phase + ".log")).write_text(process.stdout + process.stderr, encoding="utf-8")
                exits[phase] = process.returncode
                if process.returncode not in (0, 1):
                    raise RuntimeError(f"DCC {phase} execution error for {name}: exit {process.returncode}")
            from xml.etree import ElementTree
            junit = out / (name + ".xml")
            if not junit.is_file():
                raise RuntimeError(f"DCC did not emit JUnit for {name}")
            xml = ElementTree.parse(junit)
            count = len(list(xml.iter("testcase")))
            if not count:
                raise RuntimeError("DCC JUnit has no tests")
            records.append({"case": name, "core": result.decision, "core_reason": result.reason,
                            "breaking_exit": exits["breaking"], "ci_exit": exits["ci"],
                            "junit": junit.name, "junit_tests": count})
    write_json(out / "dcc_parity.json", {"cases": records, "tool": "datacontract-cli 1.2.12",
        "explanation": "DCC breaking detects removed status/added order_status regardless of major version. DCC ci validates candidate schema and rows in an independent compatible DuckDB file; it does not enforce the trusted consumer approval registry, candidate digest or migration policy. Therefore all three candidates can pass DCC ci while core intentionally BLOCKs the first two."})
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy so chéo datacontract-cli")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch")
    run(parser.parse_args().out)
