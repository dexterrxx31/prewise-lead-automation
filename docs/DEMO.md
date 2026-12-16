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
