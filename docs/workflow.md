# Leadflow architecture and workflow

Leadflow is a single-machine Python application. It accepts synthetic Instagram and website events through a CLI, uses an LLM to extract evidence, and stores the CRM, audit history, bookings, and delivery records in SQLite. Python controls scoring, routing, and outbound templates.

## Components

| Component | Responsibility |
| --- | --- |
| [CLI](../leadflow/__main__.py) and [intake](../leadflow/intake.py) | Read a JSON file or stdin and normalize both source formats to an `Event`. Also support CRM inspection, review acceptance, recovery, and expiry. |
| [Qualification agent](../leadflow/agent.py) and [prompt pack](../prompts/README.md) | Ask local llama.cpp or a compatible HTTP model for six bounded text fields. Validate the response and retain evidence that can be matched to the input. |
| [Policy](../leadflow/policy.py) | Detect opt-outs and risky text, normalize evidence into commercial signals, score the lead, and choose clarification questions. |
| [Workflow](../leadflow/workflow.py) | Resolve identities, apply the policy, create review or booking records, and dispatch simulated outbound messages. |
| [Google Calendar adapter](../leadflow/calendar.py) | In opt-in mode, look up free slots, create a private calendar event with Meet conference data, and reconcile retries by provider event ID. |
| [SQLite store](../leadflow/store.py) | Enforce unique event, identity, action, and booking keys. Record transitions and preserve failed intake events on disk when SQLite writes fail. |
| [Dashboard](../leadflow/dashboard.py) | Export a searchable local snapshot with lead counts, status, score, and review ownership from SQLite. |
| [Evaluation harness](../eval/run.py) | Run both prompt versions through the same workflow on separate, fresh databases and compare results against synthetic labels. |

## Event flow

```mermaid
flowchart TD
    IG["Instagram-style payload"] --> N["Validate and normalize"]
    WEB["Website-style payload"] --> N
    N --> I["Persist inbox event by source and event ID"]
    I -->|Same key and changed payload| BAD["Reject event"]
    I -->|Processed replay| PREV["Reuse recorded decision and action"]
    I -->|Pending event| G{"Risk flag or exact slot reply?"}
    G -->|Yes, bypass model| CRM["Resolve identity and apply guarded workflow"]
    G -->|No| Q["Extract six evidence fields"]
    Q --> V{"Schema validation and grounding"}
    V -->|Valid| CRM
    V -->|Retryable error| Q
    V -->|Attempts exhausted or model unavailable| F["Rule-based evidence with confidence cap"]
    F --> CRM
    CRM --> R{"Apply state and routing rules"}
    R -->|Opt-out| OPT["Persist suppression"]
    R -->|Sensitive, injection, conflict, or low confidence| REVIEW["Open or update sales review"]
    R -->|Clear Cold lead| PARK["Park lead"]
    R -->|Warm with missing essentials| ASK["Queue clarification"]
    R -->|No new evidence during clarification| WAIT["Keep the current clarification open"]
    R -->|Warm ready for follow-up| FOLLOW["Queue approved follow-up"]
    R -->|Hot| AVAIL{"Two available UTC slots?"}
    AVAIL -->|Yes| OFFER["Queue slot offer"]
    AVAIL -->|No or calendar error| REVIEW
    R -->|Booking reply| SLOT{"Selected slot still available?"}
    SLOT -->|Yes| BOOK["Reserve slot and create Meet link in live mode"]
    SLOT -->|No| REVIEW
    ASK --> O["Persist outbox action with CRM changes"]
    FOLLOW --> O
    OFFER --> O
    BOOK -->|Confirmed| O
    BOOK -->|Calendar error or missing link| REVIEW
    O --> D["Recheck lead state and dispatch"]
    D -->|Success| S["Record simulated delivery and update status"]
    D -->|Opted out or under review| HOLD["Suppress queued action"]
    D -->|Delivery attempts exhausted| REVIEW
    S -->|Clarification or booking reply| N
    S -->|Unanswered clarification expires| PARK
    I -. SQLite write failure .-> DISK["Retain event in local recovery queue"]
    CRM -. SQLite write failure .-> DISK
    D -. SQLite write failure .-> DISK
    DISK -->|Next ingest or recover| I
```

Normal intake goes through `new -> qualifying -> scored` before routing. The state machine in `store.py` defines allowed transitions, including opting out from any state. Guarded inputs still receive a CRM and audit record. Slot replies reuse the existing qualifying evidence.

| Route | Behavior |
| --- | --- |
| Hot | Offer two UTC slots using simulated inventory or Google Calendar availability. Resolve `SLOT 1` or `SLOT 2` against the latest sent offer. In live mode, recheck the selected slot and wait for a provider-returned Meet URL before queuing confirmation. The workflow hands expired slots, occupied slots, and calendar failures to sales. |
| Warm | Ask up to two missing-detail questions in one message or send a service-specific follow-up. A timely reply with new evidence triggers rescoring. A repeat leaves the original clarification and expiry in place. The `expire` command parks unanswered clarifications after 48 hours. |
| Cold | Park clear out-of-scope enquiries. Low-confidence leads go to review before the normal score-based route. |
| Human review | Suppress pending sends and assign `sales_queue` if the lead has no owner. The `accept` command records the reviewer and acceptance timestamp. |
| Opt-out | Suppress pending sends and retain the opt-out state on the lead. Where identifiers point to conflicting records, suppress each matched lead. |

Automation requires confidence of at least 0.70 and is capped at three pending or sent messages per lead. See the [scoring rubric](scoring.md) for signal weights and review priorities.

## Persistence and retries

- **Replay and identity.** The inbox key is `(source, event_id)`. A digest distinguishes an identical replay from a conflicting reuse of the key. Contact identity uses exact normalized email, international phone, or Instagram sender ID. One matched lead is reused. Multiple matches trigger review without merging existing records.
- **Transaction boundaries.** Capture commits the inbox entry before inference. Qualification commits CRM changes, audit, the result, and any outbox action together. Delivery records are keyed by action ID, and simulated delivery and its state update commit together. A file lock serializes writers using the same database on one machine.
- **Recovery.** Inference and transient CRM writes retry up to three total attempts. An exhausted model call records an error and reduces score confidence. If SQLite processing still fails and the filesystem is writable, the worker spools the normalized event. Both `ingest` and `recover` restore the spool before processing and dispatch, so a deferred opt-out can suppress queued actions. The first accepted body wins a conflicting event ID, and the conflict is logged as a recovery error. The third delivery failure opens review.
- **Audit and data.** The inbox clears the input body after processing. Pending events and recovery files can contain the synthetic message and contact data. Email and international phone are masked before inference. The audit keeps a bounded redacted excerpt and structured output alongside fingerprints, validation outcomes, versions, decisions, and delivery events. The CLI correlates those entries by source and event ID. Known opt-outs skip inference, and the audit withholds guarded content.
- **Calendar recovery.** The default books simulated slots. The optional provider checks actual availability and uses a deterministic event ID so a CRM retry can reconcile an existing Google Calendar event. A provider failure or an unconfirmed conference link creates a sales review. See [Google Meet setup](google-meet.md).
- **Deployment boundaries.** The outbox records delivery locally. Actual messaging needs verified sender metadata and provider-side delivery idempotency. Exact contact matching requires a shared identifier, and the file lock is scoped to one host.

Update this reference when component responsibilities, state transitions, persistence, or recovery change. Record the decision, reason, and verification outcome in the local `INVESTIGATION.md`.
