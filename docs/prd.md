# Mini PRD | Inbound lead qualification

## Problem and users

A small technology-services team receives enquiries on Instagram and its website. Reading each message, copying it into a spreadsheet, and choosing the next step delays follow-up. Sales coordinators need a queue that surfaces promising leads and shows why an automated action ran. Prospects need relevant questions, a clear handover path, and a way to stop contact.

## MVP scope

- Capture both source formats and preserve source and activity history. Resolve one CRM record per matched email, phone, or Instagram sender. Show identity conflicts to the sales queue.
- Extract a requested service, budget, delivery window, approver, company, location, and available contact information. Leave unknown fields empty.
- Offer two consultation slots to eligible Hot leads. Confirm a selected free slot in the simulation or the configured Google Calendar, where confirmation requires an actual Meet link. Give Warm leads a personalized response or two clarification questions. Park Cold leads.
- Route complaints, legal concerns, abusive messages, requests for a person, ambiguous decisions, and exhausted delivery attempts to review. Opt-out immediately suppresses automated communication. A named coordinator accepts ownership from the queue.
- Make score reasons, confidence, status, and review ownership visible in the local dashboard. Keep activity and routing outcomes available in the CLI, and copy simulated replies to the outbox.

## Human workflow

The coordinator reviews the priority queue, opens a lead record, checks the evidence and route reason, and accepts ownership. The CRM marks the handover accepted and records the action. The owner uses the approved contact process if contact is permitted. The MVP records acceptance and simulated actions. It leaves live communication, reconnecting identities after a conflict, and closing the sales opportunity to the coordinator.

## Pilot success measures

| Metric | Measurement | Proposed pilot target |
| --- | --- | --- |
| Speed to first action | Intake to first provider-accepted reply or assignment to review | p95 under 60 seconds during business hours |
| Hot-lead recall | Hot predictions divided by human-labelled Hot leads | At least 90% on a held-out labelled sample |
| Hot-lead coverage | Human-labelled Hot leads booked, offered a meeting, or routed for review | At least 95% |
| Handover acceptance | Accepted handovers divided by created handovers | At least 90% within one business day |
| Duplicate side effects | Repeated deliveries that create another outbound message | Zero during pilot |
| Opt-out enforcement | Delivered automated messages after recorded opt-out | Zero during pilot |

## Risks and rollout

False Hot routing wastes sales capacity. Start with a sandbox replay, then review pilot recommendations before enabling booking. Track Hot recall separately from precision. Keep a high-priority queue for strong commercial signals with uncertain qualification.

Cross-channel match errors can combine unrelated people. Require verified identity evidence before a live merge. Audit consent, add a contact correction and deletion procedure, restrict permissions, and define retention before real intake.

Models, the calendar, and delivery providers can fail independently. Monitor queue age and oldest pending actions, and assign an owner to check dead letters and partial bookings. Run the Google Calendar smoke test against a dedicated calendar before using it in a pilot. Evaluate ambiguous wording and new languages on human-labelled examples before expanding coverage.
