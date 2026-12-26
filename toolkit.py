"""No-network engineering workflow reference demo using deterministic fixtures."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import inspect
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, TextIO

from payment_service import after, before

FIXTURE = Path(__file__).parent / "logs.jsonl"
KNOWN_CODE = "payment.retry_unknown"
KNOWN_SERVICE = "synthetic-payment"
CONTRACT = {
    "confirmed": "record_success",
    "rejected": "record_failure",
    "unknown": "reconcile_original_reference",
    "timeout": "reconcile_original_reference",
    "pending": "reconcile_original_reference",
}


@dataclass(frozen=True)
class Event:
    event_id: str
    service: str
    level: str
    code: str


def collect(lines: Iterable[str]) -> list[Event]:
    """Read only bounded structured fields; never interpret message content."""
    unique: dict[str, Event] = {}
    for line in lines:
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except (ValueError, TypeError) as exc:
            raise ValueError("Invalid log JSON") from exc
        if not isinstance(raw, dict):
            raise ValueError("Log object required")
        keys = ("event_id", "service", "level", "code")
        if any(not isinstance(raw.get(k), str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", raw[k]) for k in keys):
            raise ValueError("Invalid structured log field")
        event = Event(*(raw[k] for k in keys))
        if event.level not in {"INFO", "WARN", "ERROR"}:
            raise ValueError("Invalid log level")
        if event.event_id in unique and unique[event.event_id] != event:
            raise ValueError("Conflicting duplicate event identifier")
        unique[event.event_id] = event
    return list(unique.values())


def summarize(events: list[Event]) -> dict:
    known = [e.event_id for e in events if e.service == KNOWN_SERVICE and e.code == KNOWN_CODE and e.level == "ERROR"]
    unknown_errors = [e.event_id for e in events if e.level == "ERROR" and e.event_id not in known]
    return {"events": len(events), "known_incident_ids": known, "unknown_error_ids": unknown_errors}


def checks(fn: Callable[[str], str]) -> list[dict]:
    results = []
    for status, expected in CONTRACT.items():
        actual = fn(status)
        results.append({"input": status, "expected": expected, "actual": actual, "passed": actual == expected})
    return results


def fixture_source(fn: Callable) -> str:
    return inspect.getsource(fn).replace(f"def {fn.__name__}(", "def decide(")


def draft(summary: dict) -> dict | None:
    if not summary["known_incident_ids"] or summary["unknown_error_ids"]:
        return None
    patch = "".join(difflib.unified_diff(
        fixture_source(before).splitlines(keepends=True),
        fixture_source(after).splitlines(keepends=True),
        fromfile="payment-decision.py (baseline)",
        tofile="payment-decision.py (candidate)",
    ))
    return {"incident": KNOWN_CODE, "event_ids": summary["known_incident_ids"],
            "change": "Unknown status must reconcile the original reference, not blindly retry.",
            "patch": patch}


def digest(proposal: dict) -> str:
    encoded = json.dumps(proposal, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def review(proposal: dict, summary: dict) -> dict:
    """Independent deterministic review, not a second AI agent."""
    baseline, candidate = checks(before), checks(after)
    allowed_patch = "".join(difflib.unified_diff(
        fixture_source(before).splitlines(keepends=True),
        fixture_source(after).splitlines(keepends=True),
        fromfile="payment-decision.py (baseline)",
        tofile="payment-decision.py (candidate)",
    ))
    expected_keys = {"incident", "event_ids", "change", "patch"}
    exact_proposal = (
        set(proposal) == expected_keys
        and proposal["incident"] == KNOWN_CODE
        and proposal["event_ids"] == summary["known_incident_ids"]
        and bool(summary["known_incident_ids"])
        and not summary["unknown_error_ids"]
        and proposal["change"] == "Unknown status must reconcile the original reference, not blindly retry."
        and proposal["patch"] == allowed_patch
    )
    expected_failures = {"unknown", "timeout", "pending"}
    reproduced = {row["input"] for row in baseline if not row["passed"]} == expected_failures
    candidate_passed = all(row["passed"] for row in candidate)
    accepted = exact_proposal and reproduced and candidate_passed
    return {"accepted": accepted, "exact_allowed_proposal": exact_proposal,
            "baseline_reproduced": reproduced, "candidate_passed": candidate_passed,
            "baseline_checks": baseline, "candidate_checks": candidate}


def pipeline(lines: Iterable[str], approval: str | None = None) -> dict:
    events = collect(lines)
    summary = summarize(events)
    report: dict = {"mode": "synthetic_demo", "summary": summary, "audit": ["collected", "diagnosed"]}
    proposal = draft(summary)
    if proposal is None:
        report["status"] = "investigate" if summary["unknown_error_ids"] else "no_supported_incident"
        return report
    report["proposal"] = proposal
    report["audit"].append("drafted")
    result = review(proposal, summary)
    report["review"] = result
    report["audit"].extend(["tested", "reviewed"])
    report["proposal_digest"] = digest(proposal)
    if not result["accepted"]:
        report["status"] = "rejected"
    elif approval is None:
        report["status"] = "awaiting_human_approval"
    elif approval != report["proposal_digest"]:
        report["status"] = "approval_mismatch"
    else:
        report["status"] = "approved_demo_record_only"
        report["audit"].append("human_approval_recorded")
    return report


TOOL = {"name": "incident_summary", "description": "Summarize bundled fictional incident events only.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}}


def rpc(request: object) -> dict | None:
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    rid = request.get("id")
    method = request.get("method")
    if method == "notifications/initialized" and "id" not in request:
        return None

    def response(value: object) -> dict:
        return {"jsonrpc": "2.0", "id": rid, "result": value}

    def error(code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}

    if method == "initialize":
        params = request.get("params", {})
        if not isinstance(params, dict):
            return error(-32602, "Invalid params")
        return response({"protocolVersion": "2025-03-26", "capabilities": {"tools": {}},
                         "serverInfo": {"name": "synthetic-incident-demo", "version": "0.1.0"}})
    if method == "tools/list":
        return response({"tools": [TOOL]})
    if method == "tools/call":
        p = request.get("params", {})
        if not isinstance(p, dict) or p.get("name") != TOOL["name"] or p.get("arguments", {}) != {}:
            return error(-32602, "Unknown or disallowed tool arguments")
        summary = summarize(collect(FIXTURE.read_text(encoding="utf-8").splitlines()))
        return response({"content": [{"type": "text", "text": json.dumps(summary, sort_keys=True)}],
                         "isError": False})
    return error(-32601, "Method not found")


def serve(inp: TextIO, out: TextIO) -> None:
    for line in inp:
        try:
            response = rpc(json.loads(line))
        except (ValueError, TypeError):
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if response is not None:
            out.write(json.dumps(response) + "\n")
            out.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo")
    demo.add_argument("--approve", help="Exact SHA-256 digest of reviewed proposal")
    sub.add_parser("mock-tool")
    args = parser.parse_args()
    if args.command == "mock-tool":
        serve(sys.stdin, sys.stdout)
        return 0
    report = pipeline(FIXTURE.read_text(encoding="utf-8").splitlines(), args.approve)
    print(json.dumps(report, indent=2))
    return 1 if report["status"] in {"rejected", "approval_mismatch"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
