# Google Meet booking

The default walkthrough uses simulated UTC slots, an SQLite booking, and a simulated confirmation. Google Calendar mode checks actual availability and creates a calendar event with a Google Meet link. Leadflow still records the outbound message locally.

## Run against a test calendar

1. Enable the Calendar API in a Google Cloud project. Use a dedicated calendar owned by the OAuth user and check that it supports Google Meet.
2. Obtain an OAuth access token with `https://www.googleapis.com/auth/calendar.events.owned` and `https://www.googleapis.com/auth/calendar.events.freebusy`. Use your existing OAuth client or Google's documented client tooling. Keep the token in a local secret store or the environment and renew it when it expires.
3. Set `LEADFLOW_GOOGLE_CALENDAR_ID` to the calendar ID from its Google Calendar settings. Inject the token as `LEADFLOW_GOOGLE_ACCESS_TOKEN`. Both variables are required for live mode. Use a fresh `LEADFLOW_DB` and the same calendar for the original offer and reply.
4. Replay `samples/hot-instagram.json` and `samples/hot-reply-instagram.json` as shown in the README. Check that the Calendar web UI contains a private consultation event. The CLI should report a `booking_confirmation` with a `meet_url`. The CRM booking state should be `confirmed`. Replay the same reply and check that the calendar still contains one event.

The API expects authorized access for writes. Google's Standard Tier has published usage limits and no API charges under those limits. [Calendar API authorization](https://developers.google.com/workspace/calendar/api/auth) and [quota and billing tiers](https://developers.google.com/workspace/calendar/api/guides/quotas)

## Booking rules

- Look for two 30-minute slots at 10:00 or 14:00 UTC over the next 14 days. Fetch busy intervals before offering slots and recheck the selected slot before creating the event. A slot that has since become busy goes to sales review.
- Insert a private event with an ID derived from the internal lead ID and request Meet conference data. Use the same event ID on retry and verify the existing event's owner marker and exact times before confirming it. Wait briefly for a provider-returned Meet link. Missing conference data, expired credentials, unavailable slots, and insufficient availability route to review. When a provider ID is known, the audit records it so an operator can inspect a partial booking.
- Use a calendar dedicated to this workflow. SQLite serializes local writers, while manual or external calendar changes can still race with an availability check. Google Calendar receives the slot, a generic title, and the internal lead ID. The event has no attendees, and the confirmation containing the Meet link stays in the simulated delivery log.
- The test suite covers API payloads, busy slots, retries, existing-event reconciliation, and missing Meet links through a fake HTTP transport. The live-account smoke test requires an authorized operator and a test calendar.

[Availability API](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query) and [event creation with conference data](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert)
