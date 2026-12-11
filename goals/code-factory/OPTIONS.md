# Options: reuse before build

Licences below are from general knowledge unless a row says otherwise. Nothing here was installed: package installs are switched off in the build workspace.

| Feature | What exists | Licence | Decision | Reason |
|---|---|---|---|---|
| Config format | JSON, TOML, YAML | Standard library for JSON | use | The infra profile is already JSON, and it needs no dependency |
| Schema checks | jsonschema, Pydantic, own checker | MIT for both libraries | build | The schema is a dozen keys. Move to Pydantic when the agent framework arrives |
| Scaffolding and migrations | Copier | MIT | use | Later, at T2, when a product has files to migrate |
| Change records | Git commits, own JSON record | Not applicable | build | A commit cannot carry the shadow result and the decision |
| Agent framework | Pydantic AI | MIT | use | Later, when the whole-year case needs more than one prompt |
| Accounting calculations | Not researched | Not applicable | build | Small and deterministic. Existing libraries were not looked for |

## Benchmark

- A hosted app builder was not tried. This is internal tooling with no screen, so the throwaway benchmark does not apply.
- The gap it must fill: no hosted builder keeps eval cases outside the reach of the thing being changed.
