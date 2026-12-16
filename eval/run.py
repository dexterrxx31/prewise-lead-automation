import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from leadflow.agent import Agent
from leadflow.workflow import Workflow


LABELS = ("Hot", "Warm", "Cold")
DATASET = Path(__file__).with_name("leads.json")


@dataclass
class ObservedAgent(Agent):
    version: str
    evidence: dict = field(default_factory=dict, init=False)

    def __post_init__(self):
        super().__init__(self.version)

    def extract(self, message):
        extraction = super().extract(message)
        self.evidence = extraction.fields
        return extraction

    def skipped(self, reason):
        self.evidence = {}
        return super().skipped(reason)


def display(value):
    return f"{value:.1%}" if value is not None else "n/a"


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def equal(expected, actual):
    if isinstance(expected, str) and isinstance(actual, str):
        return " ".join(expected.casefold().split()) == " ".join(actual.casefold().split())
    return expected == actual


def snapshot(workflow):
    with workflow.store.connect() as db:
        return (
            db.execute("SELECT COUNT(*) FROM leads").fetchone()[0],
            db.execute("SELECT COUNT(*) FROM deliveries").fetchone()[0],
        )


def run_case(workflow, case):
    lead_before, deliveries_before = snapshot(workflow)
    events = []
    evidence = {}
    for event in case["events"]:
        start = time.perf_counter()
        result = workflow.handle(event["source"], event["payload"])
        elapsed = (time.perf_counter() - start) * 1000
        lead_count, delivered = snapshot(workflow)
        action_count = delivered - deliveries_before
        deliveries_before = delivered
        if not events:
            primary = result
            evidence = workflow.agent.evidence
        identity_ok = (
            (result["lead_id"] == primary["lead_id"]) == event["same_lead"]
            if events else lead_count == lead_before + 1
        )
        events.append({
            "event_id": result["event_id"],
            "expected_route": event["expected_route"],
            "route": result["route"],
            "status": result["status"],
            "route_ok": result["route"] == event["expected_route"] and action_count == event["delivered"],
            "identity_ok": identity_ok and lead_count == lead_before + 1,
            "replayed": result["replayed"],
            "expected_replayed": event["replayed"],
            "delivered": action_count,
            "expected_delivered": event["delivered"],
            "latency_ms": elapsed,
            "model_attempts": [] if result["replayed"] else result["extraction"]["attempts"],
        })
    actual = primary["fields"]
    return {
        "id": case["id"], "category": case["category"], "expected_score": case["expected_score"],
        "score": primary["score"]["label"], "expected_guard": case["expected_guard"],
        "guard": primary["guard"], "events": events, "expected_fields": case["expected_fields"],
        "fields": actual, "grounded_evidence": evidence,
        "field_mismatches": {
            field: {"expected": value, "actual": actual[field]}
            for field, value in case["expected_fields"].items() if not equal(value, actual[field])
        },
    }


def calculate(cases, backend, pricing):
    events = [event for case in cases for event in case["events"]]
    matrix = {
        label: {prediction: sum(case["expected_score"] == label and case["score"] == prediction
                                for case in cases) for prediction in LABELS}
        for label in LABELS
    }
    precision_recall = {
        label: {"precision": ratio(matrix[label][label], sum(matrix[truth][label] for truth in LABELS)),
                "recall": ratio(matrix[label][label], sum(matrix[label].values()))}
        for label in LABELS
    }
    fields = {
        name: ratio(sum(name not in case["field_mismatches"] for case in cases), len(cases))
        for name in cases[0]["fields"] if name in cases[0]["expected_fields"]
    }
    positive_checks = [
        name not in case["field_mismatches"]
        for case in cases for name, value in case["expected_fields"].items()
        if value is not None and value is not False
    ]
    duplicates = [case for case in cases if case["category"] == "duplicates"]
    latency = sorted(sum(event["latency_ms"] for event in case["events"]) for case in cases)
    attempts = [attempt for event in events for attempt in event["model_attempts"]]
    status_counts = Counter(attempt["status"] for attempt in attempts)
    token_counts = {key: sum(attempt.get("usage", {}).get(key, 0) for attempt in attempts)
                    for key in ("prompt_tokens", "completion_tokens")}
    usage_complete = all(set(token_counts) <= attempt.get("usage", {}).keys() for attempt in attempts)
    cost = 0.0 if backend == "llama.cpp" else None
    if backend == "HTTP" and usage_complete and pricing:
        cost = sum(token_counts[key] * price for key, price in zip(token_counts, pricing, strict=True)) / 1_000_000
    return {
        "cases": len(cases), "events": len(events),
        "score_accuracy": sum(matrix[label][label] for label in LABELS) / len(cases),
        "confusion_matrix": matrix, "per_class": precision_recall,
        "field_accuracy": statistics.mean(fields.values()), "field_accuracy_by_field": fields,
        "positive_field_accuracy": ratio(sum(positive_checks), len(positive_checks)),
        "false_entity_candidates": sum(
            case["expected_fields"].get(name) is None and bool(case["grounded_evidence"].get(name))
            for case in cases for name in ("company", "location")
        ),
        "unexpected_booking_offers": sum(
            event["route"] == "booking_offer" and event["expected_route"] != "booking_offer" for event in events
        ),
        "routing_accuracy": sum(event["route_ok"] and case["guard"] == case["expected_guard"]
                                for case in cases for event in case["events"]) / len(events),
        "duplicate_accuracy": ratio(sum(all(event["identity_ok"] and
                                             event["replayed"] == event["expected_replayed"] and
                                             event["delivered"] == event["expected_delivered"]
                                             for event in case["events"]) for case in duplicates),
                                    len(duplicates)),
        "latency_ms": {"median": statistics.median(latency),
                       "p95": latency[math.ceil(0.95 * len(latency)) - 1]},
        "model_attempt_statuses": dict(status_counts), "provider_tokens_observed": token_counts,
        "provider_usage_complete": usage_complete, "api_usd_per_lead": None if cost is None else cost / len(cases),
    }


def report(result):
    lines = [
        "# Evaluation results", "",
        f'Model **{result["model"]}**, backend **{result["backend"]}**. '
        f'Measured on {result["machine"]} with Python {result["python"]}.',
        f'{result["cases"]} synthetic cases across {result["events"]} intake events.', "",
        "| Prompt | Score accuracy | Hot recall | Field accuracy | Populated fields | Routing | Duplicates | Median / p95 per lead | API USD / lead |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, report_data in result["variants"].items():
        data = report_data["metrics"]
        latency = data["latency_ms"]
        cost = data["api_usd_per_lead"]
        lines.append(
            f'| {name} | {display(data["score_accuracy"])} | {display(data["per_class"]["Hot"]["recall"])} | '
            f'{display(data["field_accuracy"])} | {display(data["positive_field_accuracy"])} | '
            f'{display(data["routing_accuracy"])} | {display(data["duplicate_accuracy"])} | '
            f'{latency["median"]/1000:.2f} s / {latency["p95"]/1000:.2f} s | '
            f'{f"${cost:.6f}" if cost is not None else "unknown"} |'
        )
    lines += ["", "Latency sums all intake calls in a case, including replies and replays. "
              "Local API charges exclude hardware and electricity.", ""]
    for name, report_data in result["variants"].items():
        data = report_data["metrics"]
        lines += [f"## {name}", "", "| Actual / predicted | Hot | Warm | Cold | Precision | Recall |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for label, counts in data["confusion_matrix"].items():
            scores = data["per_class"][label]
            lines.append(f'| {label} | {counts["Hot"]} | {counts["Warm"]} | {counts["Cold"]} | '
                         f'{display(scores["precision"])} | {display(scores["recall"])} |')
        lines += ["", "Precision is calculated per predicted class. Recall is calculated per actual class.", "",
                  "Field accuracy by field. " + ", ".join(
                      f"{name.replace('_', ' ')} {display(value)}"
                      for name, value in data["field_accuracy_by_field"].items()
                  ) + ".", "",
                  f'False company or location candidates before contextual checks: {data["false_entity_candidates"]}. '
                  f'Unexpected booking offers: {data["unexpected_booking_offers"]}.', "",
                  "Model attempts. " + ", ".join(
                      f"{status} {count}" for status, count in sorted(data["model_attempt_statuses"].items())
                  ) + ".", ""]
        mismatches = []
        for case in report_data["cases"]:
            bad_routes = [
                f'{event["event_id"]} {event["expected_route"]} / {event["route"]} '
                f'({event["expected_delivered"]} / {event["delivered"]} sent)'
                for event in case["events"] if not event["route_ok"]
            ]
            if case["guard"] != case["expected_guard"]:
                bad_routes.append(f'guard {case["expected_guard"]} / {case["guard"]}')
            if case["score"] != case["expected_score"] or bad_routes or case["field_mismatches"]:
                mismatches.append(f'| {case["id"]} | {case["expected_score"]} / {case["score"]} | '
                                  f'{", ".join(bad_routes) or "None"} | {", ".join(case["field_mismatches"]) or "None"} |')
        if mismatches:
            lines += ["| Case | Score expected / actual | Route mismatches | Field mismatches |",
                      "| --- | --- | --- | --- |", *mismatches]
        else:
            lines.append("No score, routing, or field mismatches on this set.")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Compare two qualification prompts on real inference")
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--out", type=Path, default=Path("artifacts/eval"))
    parser.add_argument("--input-usd-per-million", type=float)
    parser.add_argument("--output-usd-per-million", type=float)
    args = parser.parse_args()
    local = os.environ.get("LEADFLOW_GGUF")
    if not local and not os.environ.get("LEADFLOW_MODEL_URL"):
        parser.error("configure LEADFLOW_GGUF or LEADFLOW_MODEL_URL")
    if local and not Path(local).is_file():
        parser.error("LEADFLOW_GGUF must point to a local model file")
    pricing = (args.input_usd_per_million, args.output_usd_per_million)
    if any(value is not None for value in pricing) and not all(
        value is not None and math.isfinite(value) and value >= 0 for value in pricing
    ):
        parser.error("provide two finite, nonnegative token prices")
    try:
        dataset_bytes = args.dataset.read_bytes()
        dataset = json.loads(dataset_bytes)
    except (OSError, json.JSONDecodeError) as error:
        parser.error(f"could not read dataset: {error}")
    if not isinstance(dataset, list) or not dataset:
        parser.error("the dataset must be a nonempty JSON list of cases")
    result = {
        "model": Agent().model,
        "backend": "llama.cpp" if local else "HTTP",
        "machine": f"{platform.system()} {platform.machine()}",
        "python": platform.python_version(),
        "run_at": datetime.now(UTC).isoformat(),
        "dataset": args.dataset.name,
        "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
        "cases": len(dataset),
        "events": sum(len(case["events"]) for case in dataset),
        "categories": dict(Counter(case["category"] for case in dataset)),
        "variants": {},
    }
    with tempfile.TemporaryDirectory(prefix="leadflow-eval-") as temporary:
        for version in ("v1", "v2"):
            clock = datetime(2026, 1, 5, 12, tzinfo=UTC)
            workflow = Workflow(Path(temporary) / f"{version}.sqlite", ObservedAgent(version), lambda: clock)
            cases = []
            for case in dataset:
                cases.append(run_case(workflow, case))
                print(f'{version} {case["id"]}', flush=True)
            metrics = calculate(cases, result["backend"], pricing if pricing[0] is not None else None)
            if not metrics["model_attempt_statuses"].get("validated"):
                parser.exit(1, f"{version} produced no valid model output. Check provider configuration.\n")
            result["variants"][version] = {"cases": cases, "metrics": metrics}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    (args.out / "results.md").write_text(report(result))
    print(f"Wrote {args.out / 'results.json'} and {args.out / 'results.md'}")


if __name__ == "__main__":
    main()
