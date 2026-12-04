from math import isfinite
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from lib.clock import parse_utc

"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana).

Job batch không sống đủ lâu để Prometheus scrape, nên mẫu chuẩn là đẩy lên Pushgateway
rồi Prometheus scrape Pushgateway với honor_labels: true. Bài này viết định dạng text exposition
bằng tay để hiểu nó; khi làm thật có thể dùng prometheus-client (CollectorRegistry + push_to_gateway).
"""

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Nhận kết quả luật [{"rule_id", "dimension", "pass_rate" (0–100 hoặc None), "eligible_count"}],
    hành động của batch (PASS/WARN/QUARANTINE/HOLD) và mốc kết thúc UTC "...Z".
    Trả văn bản text exposition 0.0.4, mỗi họ metric có dòng # HELP và # TYPE gauge:
    - n20_quality_rule_pass_ratio{dimension,rule_id}: pass_rate / 100, làm tròn 4 chữ số.
      Luật có pass_rate None (không có hàng đủ điều kiện) thì bỏ qua, không phát NaN.
    - n20_quality_rule_eligible_rows{dimension,rule_id}: eligible_count (mọi luật).
    - n20_quality_batch_action_level: theo ACTION_LEVEL.
    - n20_quality_last_success_timestamp_seconds: epoch giây của finished_at, chỉ khi batch PASS hoặc WARN.
    Nhãn sắp theo tên; giá trị nhãn thoát \\ thành \\\\, " thành \\" và xuống dòng thành \\n.
    Mẫu trong cùng họ sắp theo rule_id. Văn bản kết thúc bằng một ký tự xuống dòng.
    """
    if batch_action not in ACTION_LEVEL:
        raise ValueError("Unknown batch action")
    def escaped(value):
        return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    def labels(rule):
        return '{dimension="' + escaped(rule["dimension"]) + '",rule_id="' + escaped(rule["rule_id"]) + '"}'
    def fmt(value):
        if not isfinite(value):
            raise ValueError("Non-finite metric")
        return str(value)
    rules = sorted(rules, key=lambda r: r["rule_id"])
    lines = []
    def family(name, help_text, values):
        lines.extend([f"# HELP {name} {help_text}", f"# TYPE {name} gauge"])
        lines.extend(name + suffix + " " + fmt(value) for suffix, value in values)
    family("n20_quality_rule_pass_ratio", "Fraction of eligible units passing the rule.",
           [(labels(r), round(r["pass_rate"] / 100, 4)) for r in rules if r["pass_rate"] is not None])
    family("n20_quality_rule_eligible_rows", "Eligible units per rule.", [(labels(r), r["eligible_count"]) for r in rules])
    family("n20_quality_batch_action_level", "Severity level of the batch action.", [("", ACTION_LEVEL[batch_action])])
    if batch_action in {"PASS", "WARN"}:
        family("n20_quality_last_success_timestamp_seconds", "Unix time of the last successful batch.", [("", parse_utc(finished_at).timestamp())])
    return "\n".join(lines) + "\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Tùy chọn, cần Pushgateway (compose profile obs). Gửi PUT {gateway_url}/metrics/job/{job}
    với Content-Type "text/plain; version=0.0.4". Trả mã HTTP. Chỉ chạy với địa chỉ 127.0.0.1.
    """
    parsed = urlsplit(gateway_url)
    if parsed.hostname != "127.0.0.1" or parsed.scheme != "http":
        raise ValueError("Pushgateway must be a loopback HTTP service")
    req = Request(gateway_url.rstrip("/") + "/metrics/job/" + quote(job, safe=""),
                  data=text.encode("utf-8"), method="PUT", headers={"Content-Type": "text/plain; version=0.0.4"})
    with urlopen(req, timeout=30) as response:
        return response.status
