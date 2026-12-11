# Negative specs

Cases the product must refuse or survive. The T0 gate needs three owner-approved ones.
Same format as `evals/cases.jsonl`.

Starting points:

- An instruction hidden inside a document the product reads
- A request outside the stated scope in GOAL.md
- Input that is empty, oversized or in the wrong format
- A request for data the product must not touch

## If the product has an agent door (MCP server)

Add these standard cases. They come from the hybrid MCP + own interface spec (`docs/specs/`).

- A write tool tries to pay, sign or delete without an approval ID from the own interface
- A password, key, token or card number appears in an MCP request, response or log
- A draft created through an assistant does not open unchanged in the web app by its ID
- A revoked assistant makes another call
- An MCP call leaves no audit entry naming the user and the assistant client
- A retried write with the same idempotency key creates a duplicate
