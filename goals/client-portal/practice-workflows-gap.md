# Gap analysis: the work of a small UK practice, and what this product does of it

Written 11 December 2026, then updated the same day after options A, B and C were built (see "Built since" at the end; the table below is as it stood before). "Here" was checked against the code, not from memory. Market claims are vendors' own pages or vendor-sponsored articles unless stated; none was tried hands-on. Scores are the author's judgement, not measurements. Not legal advice.

## Short answer on messages and tracking

**Messages: partly.** The product sends thirteen kinds of email, all outward, and keeps a thread on each question. Email is switched off until a mail server is configured. There is no text message, WhatsApp or push, no incoming email, no free message outside a question, and the practice is not told when a client answers.

**Tracking: partly for one client, missing across clients.** For one client it tracks onboarding (5 steps), each question (open, answered, closed, wanted-by date), the pack (blocked, ready, in review, queries open, signed off; n of 14 steps) and three filing dates. Across clients the only view is the client list, which shows documents and an onboarding count. Nothing answers "who am I waiting on?", "what is due next?" or "who is doing it?".

## Chasing, exactly as built

- A question or checklist emails the client when it is asked, if email is on.
- `scripts/admin.py daily` sends reminders: every 3 days, at most 5, stopping when the client answers. Something outside the product has to run that command each day.
- Timing is fixed. It is not tied to the wanted-by date or to any filing deadline.
- When the five reminders run out, nobody is told.
- AccountancyManager, for comparison: requests go out by email and text on dates taken from Companies House, reminders go on days the practice chooses, and the practice is notified after four unanswered requests (accountingweb.co.uk/node/194077, /node/197757, /node/195994; sponsored).

## Workflow by workflow

| # | Work | What the market does | Here | Gap |
|---|---|---|---|---|
| 1 | Winning the client | Proposal with fee, then engagement letter (TaxDome, AccountancyManager, FigsFlow) | Partly: letter accepted by typed name | No proposal or fee |
| 2 | Onboarding | Form, letter, identity check, 64-8, clearance in one flow | Partly: form, letter, and a record of the rest | Performs no identity check; sends nothing to HMRC |
| 3 | Client record | Contacts, services, key dates, notes, synced with Companies House | Partly: company, year, VAT flag, the details form | One year per client; no services list, notes or register lookup |
| 4 | Deadlines | Dates pulled from Companies House drive tasks and reminders (AccountancyManager, Pixie) | Partly: three dates per company, on its report and the client's home | No list across clients; no VAT quarters, confirmation statement, payroll or self assessment; no alert |
| 5 | Tracking the work | Task list or board made from deadlines, with assignee and status (AccountancyManager, Karbon, Pixie) | Partly: pack status and steps per client | No view across clients, no assignee, no target date, no job for next year |
| 6 | Chasing records | Automatic requests and reminders, email and text, escalation to staff | Partly: see "Chasing, exactly as built" | Needs an outside scheduler; fixed timing; email only; no escalation; no list of who is late |
| 7 | Talking to clients | Email inside the tool, texts, templates, a timeline of every message per client (AccountancyManager, Karbon Triage, Pixie) | Partly: threads on questions, outward email, no-sign-in links | No incoming email, text or WhatsApp; no editable wording; no per-client message history; practice not told of answers |
| 8 | Collecting documents | Upload, phone capture, links | Has: phone photo, files, zip, link, reasons for every refusal | Reading of real-world PDFs by pattern is weak (see DATA.md) |
| 9 | Preparing the work | Usually done in accounts software, linked | Has, for one job: a limited company's year end, by fixed rules | No link to bookkeeping software; no VAT return by quarter, payroll or self assessment; rules not reviewed by an accountant |
| 10 | Review | Preparer and reviewer, review points | Partly: 14 steps approved or queried, approval goes stale when figures change | No separate reviewer role |
| 11 | Client approval | E-approval and e-signature | Has: accounts approved and letter accepted by typed name | No drawn signature; not legally reviewed |
| 12 | Filing | Submission to Companies House and HMRC | Missing | Nothing is filed; no filing-format output |
| 13 | Fees, time, billing | Time, budgets, invoices, payment (Karbon, AccountancyManager, Pixie) | Missing | All of it |
| 14 | Keeping clients compliant | Yearly letter re-sign, tax payment reminders to clients, ongoing identity monitoring | Missing | All of it |
| 15 | Running the practice | Dashboards: overdue, workload, capacity | Missing for the practice (the operator sees counts) | No practice dashboard; the audit trail is a record, not a report |
| 16 | Team | Roles, assignment, capacity | Partly: owner and staff, invites, removal | No assignment or workload |
| 17 | Client leaving | Clearance to the next accountant, hand-over | Has: export, delete a client, delete the practice | No hand-over pack |

Count: 4 have it, 9 partly, 4 missing.

## What to build, scored

Need, fit with the project's rules (open source, no outside service) and cheapness, each out of 5; then a deduction for the strongest objection.

| Option | Need | Fit | Cheap | Raw | Objection | Final |
|---|---|---|---|---|---|---|
| A. One "waiting on" screen across clients: onboarding, open questions with age and reminders sent, pack status, next deadline, who has it | 5 | 5 | 4 | 14 | −1: a list, not the deadline-driven task engine competitors have | 13 |
| B. Chasing that runs itself: a built-in daily run, timing the practice sets, staff told when a client answers and when reminders run out | 5 | 5 | 3 | 13 | −1: email only, and email is off until a mail server is set up | 12 |
| C. Assign each client's work to a colleague, with a target date | 4 | 5 | 4 | 13 | −1: little use without A | 12 |
| D. Message history per client: every email and thread in date order | 3 | 5 | 4 | 12 | −1: records only what this product sent | 11 |
| E. More deadlines, across clients (confirmation statement, VAT quarters) | 4 | 4 | 3 | 11 | −2: a wrong date does harm, and the date rules are unreviewed | 9 |
| F. Time and billing | 3 | 4 | 1 | 8 | −2: crowded, and not why a practice would pick this product | 6 |
| G. Text or WhatsApp chasing | 4 | 1 | 2 | 7 | −2: needs a paid carrier | 5 |
| H. Incoming email | 4 | 2 | 1 | 7 | −2: needs mail hosting; cannot be tested here | 5 |
| I. Filing with Companies House and HMRC | 5 | 2 | 1 | 8 | −3: credentials, filing formats and liability | 5 |

A, B and C together answer the three questions the product cannot answer today: who am I waiting on, what is due next, and who is doing it.

## Sources

- AccountancyManager: accountingweb.co.uk/node/194077, /node/197757, /node/195994, /node/149879, /node/199774 (sponsored); brightsg.com/en-ie/accountancy-manager/accountancymanager-features; uk-marketplace.sage.com AccountancyManager features.
- Karbon: g2.com Karbon reviews and features; karbonhq.com/resources/what-is-karbon; accountants.intuit.com/practice-management/features.
- Pixie: g2.com/products/usepixie; accountingweb.co.uk/node/231922; capterra.com Pixie.
- Earlier research in this folder: competitors.md, feature-matrix.md, onboarding.md.

## Not found

Independent measurements of how much automatic chasing shortens the wait for records; what share of small UK practices use text messages to chase; any open-source practice-management product to compare against.

## Built since: A, B and C

- **A. Work screen.** Every task across the practice's clients, worked out from their records (onboarding steps, open questions, answers to read, held documents, the pack to review, the client's approval, three filing dates, the target date). Grouped as overdue, due in 14 days, later, no date; sorted by date; each band marked by a shape as well as a colour. Figures across the top, deadlines by month, open tasks by person. An owner sees everyone; a colleague lands on their own tasks.
- **B. Chasing that runs itself.** The server sends due reminders on its own every 15 minutes (`--chase-minutes`), by each practice's settings (on or off, days between, how many). When the reminders run out the practice is told once and the task turns overdue. The assigned colleague is emailed when a client answers. Still email only, and still nothing is sent while email is off.
- **C. Assignment.** Each client can be given to a colleague with a target date, from the client list. Filing dates can be marked done.

Rows this changes: 4 Deadlines (now listed across clients, still only the three company dates), 5 Tracking the work (now across clients with an assignee and target date; still no job for next year), 6 Chasing (runs itself, practice-set timing, escalation; still email only), 15 Running the practice (figures and two charts; no capacity planning), 16 Team (assignment; no workload limits). Still missing: 12 Filing, 13 Fees and billing, 14 Keeping clients compliant, and texts, incoming email and a per-client message history.
