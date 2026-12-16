# Leadflow

Leadflow qualifies inbound enquiries for a small technology-services business. It accepts Instagram-style messages and website form submissions, deduplicates contacts in SQLite, and gives each lead a Hot, Warm, or Cold score. The workflow can ask for missing details, simulate a Google Meet booking, send a simulated follow-up, park a lead, or open a human review.

## Run locally

Use Python 3.11+ on macOS or Linux. The workflow has no pip dependencies. Install llama.cpp and download the Gemma 3 270M instruction-tuned Q8_0 GGUF, or point to a compatible endpoint that supports structured output. The checked-in evaluation used llama.cpp with the Gemma 3 270M Q8_0 weights from Ollama. [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) · [Downloadable GGUF](https://huggingface.co/ggml-org/gemma-3-270m-it-GGUF/blob/main/gemma-3-270m-it-Q8_0.gguf) · [Ollama model](https://ollama.com/library/gemma3%3A270m)

```sh
export LEADFLOW_GGUF=/absolute/path/to/gemma-3-270m-it-Q8_0.gguf
export LEADFLOW_MODEL=gemma3-270m
python3 -m unittest discover -s tests -v
```

If you already have `ollama pull gemma3:270m` in the default Ollama model store, find the cached GGUF without downloading a second copy.

```sh
export LEADFLOW_GGUF="$(python3 - <<'PY'
import json
from pathlib import Path

models = Path.home() / ".ollama" / "models"
manifest = models / "manifests" / "registry.ollama.ai" / "library" / "gemma3" / "270m"
layers = json.loads(manifest.read_text())["layers"]
layer = next(layer for layer in layers if layer["mediaType"] == "application/vnd.ollama.image.model")
print(models / "blobs" / layer["digest"].replace(":", "-", 1))
PY
)"
```

For a compatible HTTP model, unset `LEADFLOW_GGUF` and set `LEADFLOW_MODEL_URL` to the base URL, including the API version prefix if applicable. Set `LEADFLOW_MODEL` to the provider's model identifier and `LEADFLOW_MODEL_KEY` in the environment if required. `LEADFLOW_MODEL_TIMEOUT` controls the 25-second per-attempt default. Missing provider configuration preserves rule-based scoring and routes the lead to review.

## Replay the walkthrough

Each command uses the demo DB created by `mktemp`. To replay from scratch, create another demo DB.

```sh
export LEADFLOW_DB="$(mktemp -d)/demo.sqlite"
python3 -m leadflow ingest instagram samples/hot-instagram.json
python3 -m leadflow ingest instagram samples/hot-reply-instagram.json
python3 -m leadflow ingest website samples/warm-website.json
python3 -m leadflow ingest website samples/warm-reply-website.json
python3 -m leadflow ingest instagram samples/cold-instagram.json
python3 -m leadflow ingest website samples/adversarial-website.json
python3 -m leadflow crm
```

Inspect an individual lead with `python3 -m leadflow crm LEAD_ID`. Accept an open handover with `python3 -m leadflow accept LEAD_ID OWNER`. Run `python3 -m leadflow expire` to park unanswered clarification requests after 48 hours. Run `python3 -m leadflow recover` to retry persisted work after a failure. Reusing a source plus event ID with the same normalized payload returns the original decision without queuing another message. A different payload using that key is rejected.

```sh
python3 -m eval.run --out artifacts/eval
```

The harness runs both prompt variants against fresh SQLite databases. It produces a Markdown report and JSON with per-case predictions, matches, actions, model attempts, and timings.

## Design and assumptions

- Python exposes each decision in inspectable code. The model proposes bounded evidence; the policy owns the score, state transitions, and approved messages. SQLite provides transactions and unique constraints without a cloud account.
- Replay files simulate trusted channel adapters. A normalized email, international phone, or Instagram sender ID can link events. Cross-channel deduplication requires shared evidence. Conflicting identities go to review without merging either record.
- Local delivery uses an outbox and a SQLite sink. A Hot lead receives two UTC slots from test inventory, selects one by replying `SLOT 1` or `SLOT 2`, and receives a logged confirmation if the slot is still free. The reservation creates a simulated Google Meet CRM record. Production delivery would require channel adapters and verified calendar availability.
- A lead gets at most three automated messages over its lifetime. A Warm lead may get up to two questions in one message. After a reply, accumulated evidence is rescored. After 48 hours without a reply, a sweep parks the lead at its conservative score. A later enquiry can reopen it.
- Model retry and repair are bounded to three attempts. The worker retries transient SQLite failures three times and persists unresolved intake in a local recovery directory. The delivery worker retries simulated failures three times, then opens a human review. The operator runs `recover` and `expire` from a scheduler in a deployed setup.
- Intake requires trusted sender metadata in a real integration. Use synthetic data here. Contact data lives in the CRM, audit entries use digests and redacted fields, and outbound messages contain approved wording and allowlisted service names. The local DB and retry files are private by default. Production use would require authentication, retention, access controls, and verified cross-channel identifiers.

## Deliverables

| Item | Location |
| --- | --- |
| Components, workflow, and failure paths | [Architecture and workflow](docs/workflow.md) |
| Versioned prompts and schema | [Prompt pack](prompts/README.md) |
| Signals, weights, and confidence | [Scoring rubric](docs/scoring.md) |
| Measured results and failure analysis | [Evaluation report](docs/evaluation.md), [comparison tables](eval/results.md), [raw results](eval/results.json) |
| Users, scope, and success measures | [Mini PRD](docs/prd.md) |
| Tradeoffs and next steps | [Reflection](docs/reflection.md) |
| Demo video and replay guide | [3:39 walkthrough](artifacts/prewise-leadflow-demo.mp4), [demo guide](docs/DEMO.md) |

## AI assistance

Codex assisted with writing the workflow, prompts, synthetic fixtures, tests, documentation, and demo capture. The measurements come from running the local model and the full workflow against the checked-in fixtures.
