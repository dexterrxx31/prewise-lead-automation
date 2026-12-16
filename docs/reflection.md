# Reflection

The useful division of responsibility is evidence extraction in the model and decisions in code. The LLM supplies verbatim candidates for ambiguous prose. Scoring, contact suppression, calendar selection, and message text remain easy to test. For a local prototype the inbox, audit, and outbox can share SQLite transactions. That makes replay and failure recovery observable without operating a separate queue.

The small local model incurred zero API charges in the benchmark. The timing includes model startup, which is repeated for each local CLI call. The measured medians and tails are in the [comparison](../eval/results.md). A persistent worker is the first performance improvement I would measure. The CPU-only Phi-3 probe was slower on this machine, including timeouts, so the full comparison used Gemma on both prompts.

The synthetic set is small and exposes only the phrasing its authors anticipated. Exact contact deduplication depends on senders sharing an email or phone. Confidence values are fixed routing rules and require calibration. Booking and delivery use simulated provider state, so the tests establish application behavior under replay and faults. A production pilot would need channel verification, calendar access, provider idempotency, authenticated review access, and a retention policy.

I would run the workflow in review-only mode on a consented, labelled sample before sending automatically. I would track false Hot offers, Hot enquiries that reached sales, and evidence corrections. Those outcomes would inform thresholds and which languages need dedicated validation.
