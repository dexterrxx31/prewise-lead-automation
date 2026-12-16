# Scoring rubric

The score measures how ready a lead is for a technology-services consultation. The confidence value measures whether the available evidence supports automated routing. Both are stored with the signals used.

| Signal | Points | Evidence |
| --- | ---: | --- |
| Service fit | 30 | Identified website, CRM, automation, chatbot, dashboard, or app project |
| Stated budget | 20 | Affirmative budget or allocated amount with currency. Earlier estimates, hypothetical amounts, and price questions do not count |
| Near-term deadline | 25 | Urgency or a recognizable project deadline within roughly a month |
| Later deadline | 10 | Stated delivery window beyond the near term. Mutually exclusive with near-term points |
| Decision maker | 15 | Expressed approval authority or named approver role |
| Contact | 10 | Validated email, international phone, or Instagram sender ID |

| Label | Rule | Normal route |
| --- | --- | --- |
| Hot | At least 75 points with service fit, stated budget, and a near deadline | Offer a consultation and reserve the selected slot |
| Warm | Service fit or genuine interest below the Hot gate | Clarify missing need, timing, or budget, or send a service-specific follow-up |
| Cold | Explicitly out of scope, or insufficient evidence of interest | Park clear out-of-scope cases. Send ambiguous cases to review |

Service fit and urgency account for 55 of 100 points. The requested project determines service fit. A plumbing business that wants a website can qualify. A stated, committed budget indicates commercial intent. A known approver raises confidence, while making approval evidence optional preserves recall when a credible project arrives through someone else. Sales evaluates whether the amount fits the requested work.

Hot confidence is 0.93 with an approver and 0.87 without one. Warm confidence is 0.84 for a known service and 0.68 for interest alone. Clear out-of-scope cases start at 0.96. Sparse Cold cases start at 0.45. Missing contact, a failed model run, or a guard flag caps a new decision at 0.55. Confidence below 0.70 goes to review. A budget plus a near deadline makes low-confidence review high priority. Confidence values are policy heuristics and need calibration against human outcomes.

Opt-out suppresses messages across known linked identities. Detected sensitive content or injection goes directly to review even when the numeric score supports automation. The message cap also takes precedence over the score.
