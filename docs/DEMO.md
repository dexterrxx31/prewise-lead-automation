# Demo guide

The walkthrough shows real CLI calls against a disposable SQLite database with local Gemma inference. All payloads, sends, and meeting reservations are synthetic. The captioned video uses browser frames captured during those calls.

| Approx. time | What appears |
| --- | --- |
| 0:00 | Capture, qualify, store, score, and act |
| 0:21 | Hot Instagram lead, score reasons, and two Google Meet slots |
| 0:49 | Same sender replies `SLOT 1` and gets a logged confirmation |
| 1:15 | Warm website lead and two clarification questions |
| 1:42 | Reply joins the same lead and triggers a personalized follow-up |
| 2:07 | Cold Instagram enquiry is parked without a message |
| 2:29 | Website prompt injection is blocked and routed to human review |
| 2:57 | CRM status and ownership for all four leads |
| 3:18 | Local dashboard for the same four leads |

Use the [README replay commands](../README.md#replay-the-walkthrough) to run the same sequence. For the live interview, open a lead with `python3 -m leadflow crm LEAD_ID`, then show the decision history or replay a sample webhook. The first decision and action remain linked to the original event key.

## 30-minute walkthrough

| Minutes | What to show |
| --- | --- |
| 0 to 5 | Explain the intake problem and why model evidence, scoring policy, and delivery are separate. Open the [workflow diagram](workflow.md). |
| 5 to 13 | Replay the Hot booking and Warm clarification. Show the Cold route, the adversarial handover, and the review queue. |
| 13 to 20 | Replay a webhook and inspect one lead's event history. Explain the recovery order using an opt-out that SQLite could only spool during an outage. |
| 20 to 27 | Compare v1 and v2 and discuss the four unexpected booking offers in the [challenge baseline](evaluation.md#challenge-set). Show what changed and which claims the synthetic data supports. |
| 27 to 30 | Explain simulated delivery, the optional Google Calendar test setup, and how an independently labelled pilot would establish calibration and live readiness. |
