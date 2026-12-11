# Options: reuse before build

Licences below are from general knowledge unless a row says otherwise. Nothing was installed: package installs are switched off in the build workspace, which is why the first slice is standard library only.

| Feature | What exists | Licence | Decision | Reason |
|---|---|---|---|---|
| Sign-in and sessions | Authlib, Django auth, Ory Kratos, Keycloak | BSD, BSD, Apache 2.0, Apache 2.0 | build now, revisit | Nothing could be installed. Move to a maintained library or Ory Kratos before real users: sign-in is where home-made code is most often wrong |
| Password hashing | scrypt in the standard library, argon2-cffi | PSF, MIT | use | scrypt is in the standard library |
| Web server | Standard library http.server, Starlette, FastAPI | PSF, BSD, MIT | build now, replace | Fine for a spike and local tests. Not a production server: replace with the infra repo's runtime or an ASGI server |
| Database | SQLite, PostgreSQL | Public domain, PostgreSQL licence | use | SQLite for one node. PostgreSQL when there is more than one |
| Audit trail | Own hash-chained table | Not applicable | build | Thirty lines, and it must sit in the same transaction store |
| Payments | Stripe, GoCardless, Paddle | Proprietary services | defer | No open-source route to card payments. Owner decision, outside the no-vendor rule or an exception to it |
| Email | Own SMTP, any provider | Varies | defer | Needs a sending domain and a provider |

## Benchmark

Not run. The comparison to make before real users is this shell against Ory Kratos or Keycloak on the negative cases in this folder.
