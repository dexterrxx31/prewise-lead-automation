# Leadflow

Leadflow qualifies enquiries for a technology-services business. It accepts Instagram-style messages and website forms, deduplicates contacts in SQLite, and gives each lead a Hot, Warm, or Cold score. It can ask for missing details, book a consultation, log a follow-up, park a lead, or open a human review. The default booking and delivery modes are simulated. An opt-in Google Calendar mode creates a real Google Meet event.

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
python3 -m leadflow dashboard
```

Open `artifacts/dashboard.html` to view lead totals and a searchable review queue. The export runs locally, lists records with open high-priority reviews first, and omits contact details and message text. Re-run the command to refresh the snapshot.

## Evaluation

```sh
python3 -m eval.run --out artifacts/eval
python3 -m eval.run --dataset eval/challenge.json --out artifacts/challenge
```

The harness runs both prompt variants against fresh SQLite databases. It produces a Markdown report and JSON with per-case predictions, matches, actions, model attempts, and timings. The separate challenge set covers past estimates, requests for a person, opt-outs, and cross-channel repetitions.

## Design and assumptions

- Python owns scoring, state transitions, and approved messages so these decisions can be tested without model calls. The model proposes bounded evidence. SQLite provides transactions and unique constraints without a cloud account.
- Replay files simulate trusted channel adapters. A normalized email, international phone, or Instagram sender ID can link events. Cross-channel deduplication requires shared evidence. Conflicting identities go to review without merging either record.
- Hot requires at least 75 points with service fit, committed budget, and a near-term deadline. Read the requested service independently of the buyer's industry. Require an affirmative budget statement so historical estimates and price questions cannot promote a lead. Those three signals reach the threshold even when the approver is unclear. Confidence below 0.70 goes to human review and keeps permission to send separate from the sales score. See the [scoring rubric](docs/scoring.md).
- Local delivery uses an outbox and a SQLite sink so the walkthrough works without channel credentials. A Hot lead receives two UTC slots, selects `SLOT 1` or `SLOT 2`, and gets a logged confirmation if the slot is still free. Use [Google Meet setup](docs/google-meet.md) for an actual calendar reservation and link.
- Three automated messages per lead allow a clarification, booking offer, and confirmation while limiting repeated outreach. A single turn of up to two questions limits friction. New evidence triggers rescoring. A repeat with no new evidence leaves the original clarification and expiry in place. The 48-hour expiry sweep parks unanswered leads, and a later enquiry can reopen them.
- Model retry and repair are bounded to three attempts. The worker retries transient SQLite failures three times and persists unresolved intake in a local recovery directory. The next ingest restores queued events in arrival order before dispatch, so deferred opt-outs take effect before any pending message leaves the outbox. The delivery worker retries simulated failures three times, then opens a human review. The operator can also run `recover` and `expire` on demand or from a scheduler.
- Use synthetic data. Contact details stay in the CRM. Audit history correlates each input, model attempt, decision, and delivery by source and event ID. Excerpts mask known identifiers and common contact formats. Sensitive, injection, and opt-out text is withheld. A known opt-out also skips inference on later enquiries. Production use requires trusted ingress, reviewed redaction, access controls, and retention.
- English, Spanish, and Hinglish examples exercise extraction and routing. Follow-up templates remain in English. The dashboard and multilingual fixtures run without a paid service.

## Deliverables

| Item | Location |
| --- | --- |
| Components, workflow, and failure paths | [Architecture and workflow](docs/workflow.md) |
| Versioned prompts and schema | [Prompt pack](prompts/README.md) |
| Signals, weights, and confidence | [Scoring rubric](docs/scoring.md) |
| Measured results and failure analysis | [Evaluation report](docs/evaluation.md), [comparison tables](eval/results.md), [raw results](eval/results.json) |
| Users, scope, and success measures | [Mini PRD](docs/prd.md) |
| Tradeoffs and next steps | [Reflection](docs/reflection.md) |
| Demo video and replay guide | [3:36 walkthrough](artifacts/prewise-leadflow-demo.mp4), [demo guide](docs/DEMO.md) |
| Opt-in Google Meet integration | [Setup and operational limits](docs/google-meet.md) |

## AI assistance

Codex assisted with writing the workflow, prompts, synthetic fixtures, tests, documentation, and demo capture. The measurements come from running the local model and the full workflow against the checked-in fixtures.
