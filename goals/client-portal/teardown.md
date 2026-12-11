# Teardown of what was built, and what was left

### Requests with a due date and reminders (seen in: Karbon, Glasscubes, Content Snare, OpenSpace)
**UI**: practice: a form (what, details, wanted by) and a list with status. Client: one card per request, answer box, attach, send.
**Behaviour**: open -> answered -> closed; reopen allowed. Email on creation. Reminder every 3 days, 5 at most, none after an answer (Karbon stops after the fifth; Glasscubes stops on reply).
**Backend**: `requests`, `request_documents`; `scripts/admin.py send-reminders` run daily.
**Best in class**: Karbon, for reminder schedules a practice can set per request.
**Requirement seeds**: The system SHALL email the client when a request is made [Behaviour]. The system SHALL stop reminders once the client answers [Behaviour]. The system SHALL show the client only their own company's requests [Backend].

### Upload and photo capture (seen in: all seven)
**UI**: "Take a photo" and "Choose files"; a list of what was sent with a plain status and the reason if it could not be used.
**Behaviour**: every file is checked before it is read; a PDF or photo is held for the practice to confirm.
**Best in class**: TaxDome's scanner and Apron's WhatsApp route.
**Requirement seeds**: The system SHALL tell the client in plain words what happened to each file [UI]. The system SHALL NOT put a client's scanned document into the books without a person at the practice confirming it [Behaviour].

### Approval of accounts (seen in: OpenSpace, TaxDome, Glasscubes)
**UI**: headline figures, a tick box, typed name, Approve.
**Behaviour**: only after the practice has approved every step; recorded with name, time and a fingerprint of the figures; if the figures change the approval shows as out of date.
**Best in class**: IRIS OpenSpace, whose e-approval and e-signature are built for UK filings.
**Requirement seeds**: The system SHALL refuse approval until the pack is signed off [Behaviour]. The system SHALL mark an approval out of date when any figure changes [Backend].

### Check to question in one tap (gap)
**UI**: "Ask the client about this" on each check fills the request form with the transaction and a plain question.
**Requirement seeds**: The system SHALL carry the transaction's description, date and amount into the question [Behaviour].

### Added on the second pass
- Ready-made checklists: `catalog/request_templates.json`, sent in one go.
- A thread on each request: the practice replies, which reopens it and restarts reminders.
- A link that needs no sign-in: opens one request, lets the holder answer and attach, shows no figures, lasts seven days, dies when the request is closed. Anyone holding the link can use it; the practice is told so when it makes one.
- Home-screen install: a manifest and an offline worker. The worker caches the page only; data always comes from the server.
- The practice's colour: refused unless white text on it has contrast of 5.5 or more.
- PDFs that carry their own data (Factur-X, ZUGFeRD) are read exactly and treated like any structured invoice.

### Left out, and why
- Email and WhatsApp capture: needs an inbound mail domain or a messaging provider. Both are outside services.
- App-store apps and push notifications: need developer accounts and a push service.
- Recurring requests, a practice logo, payments: not built.
