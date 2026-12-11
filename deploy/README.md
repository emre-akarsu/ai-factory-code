# Putting the accountant product on a server

Nothing in this folder has been run. The product itself, including its own HTTPS mode, is tested by `scripts/test_all.py`; the container files are not.

## Two ways to serve HTTPS

1. **Behind a proxy (this folder).** `DOMAIN=app.example.com docker compose -f deploy/compose.yaml up -d`. Caddy gets the certificate; the app runs with `--secure-cookies`.
2. **By itself.** `python3 apps/accountant/server.py --host 0.0.0.0 --port 443 --cert fullchain.pem --key privkey.pem`. Tested with a test certificate. You renew the certificate.

The built-in web server is Python's standard one. It is fine for a pilot with a handful of practices. Replace it before real load.

## Before the first real practice

- [ ] Set `shell.email.backend` to `smtp` in `products/ai-accountant/product.json`, with your mail server's host and port, and give `SMTP_USER` and `SMTP_PASSWORD` in the environment. Until then nobody can reset a password by email; the operator can issue a code with `scripts/admin.py reset-code`.
- [ ] Back up every night: `python3 scripts/admin.py --db /data/app.db backup --out /backups/app-$(date +%F).db`, and copy the file off the machine. Try a restore.
- [ ] The database holds client documents and authenticator keys unencrypted. Encrypt the disk.
- [ ] PDFs and photos are read by poppler and tesseract with a time limit but no sandbox. Run the container without extra privileges and keep both packages patched.
- [ ] Have someone who did not write `lib/shell/` review it, or replace sign-in with a maintained open-source identity server.
- [ ] Legal: see `docs/legal/`. Drafts only.

## Plans and payment

Nothing takes payment. A practice starts on the trial plan (3 clients). When they have paid you by whatever route you choose, run `scripts/admin.py set-plan --practice "Name" --plan practice`.
