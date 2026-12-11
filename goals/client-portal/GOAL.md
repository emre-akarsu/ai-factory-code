---
name: client-portal
stage: T0
parent: ai-accountant-e2e
pass_threshold: 1.00
budget_usd: 0
---

# Goal: the client's side

Asked for by the owner on 11 December 2026: an app for the accountancy's customers that works on web and phone, after researching competitors.

## Objective

A practice's client can send documents, answer the practice's questions and approve the finished accounts from a phone or a computer, and sees nothing that is not theirs.

## Done means

- The practice invites a client to one company with a one-use link (or the code inside it), emailed if an address is given and email is on, and can remove that access later.
- An invited client sees who invited them and for which company before signing up, then a welcome with the practice's own note and four first steps that tick themselves.
- The client sees what is waiting for them, answers in words or with a document, and sees what happened to each file.
- A check on the documents becomes a question to the client in one tap.
- The client can approve the accounts once the practice has signed off, and the approval goes out of date if a figure changes.
- Clients are emailed when asked, and reminded at most five times.
- The practice's own screens are designed for a desktop browser first; the client's screens for a phone first. Each still works at the other size. Checked by `scripts/test_workflow_ui.py` (practice at desktop size in `--full`, `--security`, `--business`, `--client`; client on a phone in `--client`; practice at phone width in the short default run) and by `scripts/demo_practice.py`.

## Constraints

- Open source only. No outside messaging, app store or e-signature service.
- A client reaches nothing but their own company, enforced by the server.

- The client fills in a short company-details form, reads the practice's engagement letter and accepts it by typing their name; the exact text, the name and the time are recorded, and a changed letter asks again.
- The practice keeps an onboarding record per client: details, letter, identity check (recorded, not performed), HMRC authorisation and clearance, shown as a count on the client list.

- The practice has one Work screen: every task across its clients, sorted by date and marked by urgency, with who has it; reminders go out by themselves and the practice is told when they run out or a client answers.

## Kill criterion

Proposed, owner to confirm: if fewer than half of the pilot practices' clients sign in within two weeks of being invited, the portal is the wrong channel and capture by email is built instead.

## Out of scope

See teardown.md, "Left out, and why".
