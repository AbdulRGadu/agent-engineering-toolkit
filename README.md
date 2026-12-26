# Agent Engineering Toolkit

A small, reproducible reference implementation of a human-supervised engineering workflow: reusable agent skills, project instructions, structured observability, deterministic repair proposals, independent checks and a final approval gate.

> **Scope:** New portfolio demonstration created on 26 December 2026 with AI assistance, using original synthetic code, logs and test fixtures. It illustrates engineering patterns, not a capture of a real production system or a claim that LLMs were used for this particular run. It makes no network calls, needs no API keys and never accesses a real repository or deployment.

## In 60 seconds

Python 3.11+ is the only requirement.

```bash
python3 -m unittest -v
python3 -m toolkit demo
```

The second command prints a structured report: what went wrong, a proposed fix with unified diff, baseline and candidate contract checks, a separately evaluated review decision and the digest of the reviewed proposal. It stops at `awaiting_human_approval` even when every automated check passes. To demonstrate the gate, use the digest from the report:

```bash
python3 -m toolkit demo --approve <reviewed-proposal-digest>
```

This records approval in the report only. No commit, write, merge, email, deploy or external API action occurs.

## Workflow

```mermaid
flowchart LR
  A[Synthetic structured logs] --> B[Collect / validate / deduplicate]
  B --> C[Diagnose supported incident]
  C --> D[Draft bounded fix]
  D --> E[Run baseline and candidate contract checks]
  E --> F[Independent rule-based reviewer]
  F -->|Fail| G[Reject / investigate]
  F -->|Pass| H[Human approval of exact digest]
  H --> I[Approved demo record only]
  B --> J[Read-only tool interface]
  G --> K[Structured audit output]
  I --> K
```

### Why this design

- **Scope first:** a repair proposal is allowed only for a known synthetic incident. Unknown incidents require investigation rather than guessing.
- **Untrusted input:** incident classification uses validated event codes, not log-message instructions.
- **Proof, not confidence:** the baseline must reproduce the failure and the candidate must pass the same contract checks.
- **Separate reviewer:** proposal generation and review are different functions; review recomputes evidence and checks the allowed change rather than trusting the drafter.
- **Approval is specific:** a human approves the SHA-256 digest of the exact proposal. Changed proposals require fresh approval.
- **No privilege escalation:** all code is fixed fixture code. Logs cannot select shell commands, paths, or tool parameters outside the known fixture.

## Skill layers

The global section of [SKILLS.md](SKILLS.md) provides reusable architecture, testing, observability, code review and release skills. Its project section adds the demo's domain-specific constraints. Read project constraints before choosing a global skill; project-specific rules narrow the permitted action and never override system or security requirements.

Each skill has a concise trigger, procedure and completion checklist. They are Markdown reference files that can be adapted to a coding agent's skill loader. No agent is installed or configured by this repository.

## Read-only MCP-style example

`python3 -m toolkit mock-tool` starts a local line-delimited JSON-RPC process exposing one read-only tool, `incident_summary`. It implements a deliberately narrow initialize/list/call example to show tool schema and boundary handling. It is not the official MCP SDK and does not claim production MCP compatibility.

```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}}' '{"jsonrpc":"2.0","method":"notifications/initialized"}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"incident_summary","arguments":{}}}' | python3 -m toolkit mock-tool
```

Unknown tools, mutation requests and unexpected arguments are rejected. The process reads only the bundled synthetic fixture; it cannot query runtime logs or external systems.

## Repository map

- `toolkit.py` — deterministic pipeline, CLI and mock tool transport
- `logs.jsonl` and `payment_service.py` — fixed synthetic fixture
- `test_toolkit.py` — tests of failure reproduction, validation, review gate, idempotency and the tool process
- `SKILLS.md` — original global and project-specific skill references
- `.github/workflows/ci.yml` — unit-test workflow, no secrets or deploy steps

## Production adaptation (not implemented here)

Replace fixed fixtures with scoped, redacted log ingestion, authenticated tool endpoints and isolated worktrees. Use actual test runner results, durable job state, least-privilege repository credentials, idempotency keys, human approval records and protected branches. Connect a model provider through a constrained adapter, with cost and tool budgets, structured output schemas and auditable failure handling. Treat all tool output and repository text as untrusted.

## Verification record

The initial local verification used Python 3.12 and ran all 15 tests successfully, including baseline failure reproduction, modified-proposal rejection, tool argument denial and CLI approval mismatch. GitHub Actions is configured to repeat the suite; see its actual run history for the remote result.
