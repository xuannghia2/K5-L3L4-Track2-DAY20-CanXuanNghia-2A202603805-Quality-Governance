import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # Only allowlisted business fields; omit identifiers, names, phone and free text.
    samples = [{key: raw.get("after", {}).get(key) for key in ("status", "amount_vnd", "currency")}
               for raw in read_jsonl(DATA / "integration/order_events.jsonl")[:50] if isinstance(raw, dict)]
    messages = [{"role": "system", "content": "Draft an ODCS 3.2.0 orders contract as YAML. Return schema[0].properties, logicalType, required, primaryKey and classification. Do not include personal values."},
                {"role": "user", "content": "Infer a draft only from these synthetic, filtered receipt samples: " + canonical(samples)}]
    reply = draft(messages, out)
    write_text(out / "stretch/draft.odcs.yaml", reply)
    text = reply.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[-1].strip() == "```":
            text = "\n".join(lines[1:-1])
    try:
        from jsonschema import Draft202012Validator
        from lib.io import read_json
        from lib.paths import SCHEMAS
        document = yaml.safe_load(text)
        Draft202012Validator(read_json(SCHEMAS / "odcs-subset-3.2.0.json")).validate(document)
        issues = review(document, load_contract(CONTRACTS / "orders.odcs.yaml"),
                        load_contract(CONTRACTS / "customers.odcs.yaml"))
    except (yaml.YAMLError, ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
        issues = ["INVALID_DRAFT"]
    except Exception as error:
        from jsonschema import ValidationError
        if not isinstance(error, ValidationError):
            raise
        issues = ["INVALID_DRAFT"]
    write_json(out / "stretch/draft_review.json", {"issues": issues, "sample_count": len(samples),
                                                "sample_fields": ["status", "amount_vnd", "currency"]})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
