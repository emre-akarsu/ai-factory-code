# Hybrid MCP + own interface spec

**Source of truth:** https://claude.ai/artifact/E5wbEapZhYQxmAZs666stG (revision 10 read on 10 December 2026)

This file is a pointer and a summary. The full spec lives in the doc above and is not copied here, so the two cannot drift apart. How it fits the factory is in `docs/blueprint.md` under "Product interface: two doors, one core".

![architecture · two doors, one core](../diagrams/two-doors-one-core.png)

## Summary

Every product ships two thin front doors on one shared core.

- **Agent door:** an MCP server for AI assistants. It may read, draft and take small reversible actions within limits.
- **Human door:** the product's own web app, with a thin native shell later. People approve, pay and manage there.
- **Core:** all business rules, limits, data and the audit log. Neither door holds rules of its own.

## What the spec contains

- Segregation of duties between the two doors (11 duties)
- Four hand-off patterns: shared objects by ID, URL hand-off for sensitive steps, approval inbox, deep links
- Security requirements SEC-1 to SEC-10
- Platform decision: web first, thin native shell later (scored 53 of 70 after red-team adjustment)
- Reference example: the buyer-side RFQ agent, with its MCP tools
- Rollout in three phases, acceptance criteria and open questions

## Acceptance criteria (copied because the factory uses them as standard cases)

- No write tool executes a payment, signature or deletion without an approval ID from the own interface.
- No password, key, token or card number appears in any MCP request, response or log.
- A draft created through an assistant opens unchanged in the web app by its ID, and the reverse.
- Revoking an assistant in the web app blocks its next call.
- Every MCP call has an audit entry naming the user and the assistant client.
- A retried write with the same idempotency key creates no duplicate.
- All business rules live in the core; the MCP server and UI contain no rule code.

## Staging in the factory

| Stage | Doors in use |
|---|---|
| T1 Spike | Neither |
| T2 Tracer bullet | Core and human door: web app, approval inbox, audit log |
| On a trigger | Agent door, read and draft tools only |
| T3 Product | Assistant widgets, limits and revocation screens, then the native shell |

The spec's own rollout builds the MCP server in its first phase. The factory puts it one step later unless assistants are the product's main channel. That choice is the owner's.
