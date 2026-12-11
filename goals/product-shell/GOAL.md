---
name: product-shell
stage: T0
parent: constitution
pass_threshold: 1.00
budget_usd: 0
---

# Goal: product shell

Every product the factory builds needs the same things before anyone can be asked to pay for it: accounts, sign-in, organisations with roles, safe uploads, an audit trail and limits. Asked for by the owner on 11 December 2026: "if factory doesnt have features like identity login and all first add them. Then build into system."

## Objective

A product switches on a tested shell in its config and gets sign-in, organisations, roles, invites, uploads, audit, request limits, export and deletion, and plan limits, without writing them again.

## User

The owner, for each product. The first product on it is the AI accountant, used by a small accountancy practice.

## Done means

- A person can create a practice account, sign in, sign out, and invite a colleague with a one-use code.
- Everything a practice stores is invisible to every other practice.
- Changes need a token only the app holds, so another website cannot act for a signed-in user.
- Uploads are checked for type, size and unsafe content before anything reads them.
- Every sign-in, upload, decision, download and deletion is written to a record that shows if it has been altered.
- An owner can download everything the practice holds and delete it all.
- Where email is switched on, a new address must be confirmed by a mailed code, and a forgotten password can be reset by one.
- A person can add a second sign-in step from an authenticator app, with one-use recovery codes.
- The server can speak HTTPS itself, given a certificate.
- A public website sits beside the product: home, pricing from the config, help, legal drafts marked as drafts, and a contact form.
- A new practice gets a getting-started list that ticks itself, a trial that ends by becoming read-only, and a way to ask for a paid plan.
- Anyone signed in can ask for support and see the reply. An operator, made by command and signed in with two steps, answers support and plan requests and sees practices only as counts.
- A plan sets how many clients and documents a practice may hold.
- The shell is switched on in the product config, and the config checker refuses a shell that is half on.

## Constraints

- Open source only, and for this slice the Python standard library only.
- No outside service: no hosted sign-in, no email provider, no payment provider.
- Passwords are stored only as salted scrypt hashes. Session tokens are stored only as hashes.
- The build loop may not change the shell. It is a solid key.

## Kill criterion

Proposed, owner to confirm: if the second product needs changes to more than a quarter of the shell's code to use it, the shell is the wrong shape and is redesigned.

## Out of scope

- Single sign-on and passkeys. Two-step sign-in with an authenticator app is in.
- Taking payments. Plans are limits only; an operator approves a practice's request after arranging payment some other way.
- Running a mail server. The shell sends through whichever SMTP server the config names.
- Hosting, certificates from a public authority, backups on a schedule and monitoring. `deploy/` has untested starting files.
- A security review by someone who did not write it.
