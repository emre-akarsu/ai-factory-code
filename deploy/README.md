# Putting the accountant product on a server

Nothing in this folder has been run. The product itself, including its own HTTPS mode, is tested by `scripts/test_all.py`; the container files are not.

## Two ways to serve HTTPS

1. **Behind a proxy (this folder).** `DOMAIN=app.example.com docker compose -f deploy/compose.yaml up -d`. Caddy gets the certificate; the app runs with `--secure-cookies`.
2. **By itself.** `python3 apps/accountant/server.py --host 0.0.0.0 --port 443 --cert fullchain.pem --key privkey.pem`. Tested with a test certificate. You renew the certificate.

The built-in web server is Python's standard one. It is fine for a pilot with a handful of practices. Replace it before real load.

## Modal (a demo that sleeps when idle)

`deploy/modal_app.py` has **not been run on Modal**. `scripts/test_modal_file.py` runs its logic against a stand-in for the modal package: the real server starts, the database is copied to a folder standing in for the volume, and a second start picks the copy up. A wrong Modal parameter name would still pass that test.

```
pip install modal            # on your machine, signed in to your own Modal account
modal deploy deploy/modal_app.py
```

- Modal is a hosting company, not open source. Nothing in the product needs it; this one file is the only place it appears.
- The live database is on the container's disk and is copied to a Modal volume every 30 seconds while it changes, and when the container stops. A container that dies without warning loses up to 30 seconds. Use it for invented data only.
- One container at most. Stop the app (`modal app stop year-end-pack-demo`) before deploying a new version, or two containers can overwrite each other's copy.
- Set `YEP_MODAL_REGION=uk` when deploying to keep containers in the UK. Modal's region page lists `uk` and says a pinned region costs more; it does not say where volume data is kept.
- Behind Modal, or behind the proxy in `compose.yaml`, the server sees the proxy's address for every visitor. The per-address limits (requests per minute, five contact-form messages per fifteen minutes) are then shared by all visitors. Sign-in lockout is per email address and is not affected.
- Email is off, so no password reset by email. The first idle visit takes a few seconds while a container starts.

## Before the first real practice

- [ ] Set `shell.email.backend` to `smtp` in `products/ai-accountant/product.json`, with your mail server's host and port, and give `SMTP_USER` and `SMTP_PASSWORD` in the environment. Until then nobody can reset a password by email; the operator can issue a code with `scripts/admin.py reset-code`.
- [ ] Back up every night: `python3 scripts/admin.py --db /data/app.db backup --out /backups/app-$(date +%F).db`, and copy the file off the machine. Try a restore.
- [ ] The database holds client documents and authenticator keys unencrypted. Encrypt the disk.
- [ ] PDFs and photos are read by poppler and tesseract with a time limit but no sandbox. Run the container without extra privileges and keep both packages patched.
- [ ] Have someone who did not write `lib/shell/` review it, or replace sign-in with a maintained open-source identity server.
- [ ] Legal: see `docs/legal/`. Drafts only.

## What is where

- `/` is the public website: home, pricing, help, legal drafts, contact form. `/app` is the product.
- Prices on the pricing page come from `site.prices` in `products/ai-accountant/product.json`. Until you set them the page says "Price to be set".
- Set `site.support_email` to have new support requests emailed to you as well as listed on the operator's screen.

## The operator

One or more accounts can be made operators, by command only: `python3 scripts/admin.py --db /data/app.db make-operator --email you@example.com`. The operator's screen opens only with two-step sign-in on. It shows practices as counts, plan requests, support requests and errors the app reported. It cannot open a practice's documents or figures.

## Plans and payment

Nothing takes payment. A practice starts on a 30-day trial (3 clients). When the trial ends it can read and export but not add. The owner asks to change plan on the Account screen; you arrange payment however you choose, then approve the request on the operator's screen (or run `scripts/admin.py set-plan`).

## Every day

Run `python3 scripts/admin.py --db /data/app.db daily --backups /backups` from a scheduler. It emails clients about requests still open, takes a dated backup and keeps the newest fourteen. Copy the backups off the machine.
