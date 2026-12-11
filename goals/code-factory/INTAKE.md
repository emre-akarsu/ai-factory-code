# Goal intake: code factory

Answered on 11 December 2026 from the owner's messages in chat. Lines marked "proposed" are the builder's and wait for the owner.

## The ladder

- **One step:** validate one product's config file.
- **One workflow:** one product's config generates its infra profile, and every later change is a small record that is tested, approved, applied and can be undone.
- **A whole role:** everything the build side of the factory does: discovery, templates, build loop, assurance and optimizer.

## Questions

1. **What should be true for the user when this works?** The owner changes a product's stage, agent pattern, model route, skills or tools by approving one small config change with its test result attached, and can undo it.
2. **How big is the goal?** One workflow.
3. **Who pays, and who uses it?** The owner uses it. Nobody pays: it is internal tooling.
4. **Who is accountable when it is wrong?** The owner.
5. **How far may it act?** Acts within limits on low-risk keys when the shadow test is not worse. Acts with the owner's approval on stage, pattern and model route.
6. **What must it never do?** Change eval cases, thresholds, budgets or the goal a product points at. Turn guardrails off. Apply a change with no shadow result. Import a model vendor or the infra repo's deploy vendor.
7. **Which licences or registrations are in play?** None. Dependencies must be OSI-licensed; this slice uses the Python standard library only.
8. **What personal or client data does it touch?** None. Synthetic cases only.
9. **What does the buyer use today, and what do they pay?** The owner edits files by hand through chat. No money cost.
10. **What evidence of demand exists?** The owner's own request on 11 December 2026. None from outside.
11. **How many hours a week, and what budget?** Built in one session. Budget nil: no model is called.
12. **What result would end this goal?** Proposed: if more than half of the first ten real changes to the accountant still need a code edit, the config has the wrong shape and is redesigned.

## When to ask again

Run the ladder again when the red team or the owner says the use case looks too thin, or when a kill criterion is in doubt.
