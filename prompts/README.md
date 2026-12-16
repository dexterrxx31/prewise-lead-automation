# Qualification prompt pack

| File | Role |
| --- | --- |
| [v1](v1/extract.txt) | Baseline. Direct extraction instructions and an untrusted-input boundary. |
| [v2](v2/extract.txt) | Default. Examples distinguish a budget from a price question and a launch deadline from a reply deadline. |
| [Repair](repair.txt) | Appended to the same prompt after a malformed response or failed request. |
| [Schema](schema.json) | Six required keys. Each value is a bounded string or null. Extra keys are rejected. |

The agent sends the message as a JSON value with email and phone patterns masked. The local model uses schema-constrained decoding. The application validates the returned object again and drops quotes that do not occur in the input. Structured source metadata supplies contact details and takes precedence for company and location when present.

The model returns evidence only. The application validates monetary and temporal signals and owns scoring, identity, lifecycle state, and outbound templates. Activity history records the bounded redacted intake excerpt, validated structured output with redacted identifying values, hashes, model and prompt versions, attempts, score, and action. Malformed output is represented by its validation error and fingerprint when available. The prompt versions share a schema so the benchmark compares the effect of instruction changes.
