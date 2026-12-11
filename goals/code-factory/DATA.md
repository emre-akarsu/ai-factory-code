# Data register: code factory

## Data ladder

1. Public data, as the floor.
2. Official sandboxes, for realistic API behaviour.
3. Synthetic data shaped by rungs 1 and 2, for volume and edge cases.
4. Consented pilot data, as the golden set. Only this rung proves the product.

## Sources

| ID | Source | Rung | Licence or terms | Personal data | Feeds |
|---|---|---|---|---|---|
| d1 | The AI accountant's approved eval cases and company facts in this repo | 3 | Own | None | The tools baseline case |
| d2 | Feature switches of the infra repo, read from `factory/engine.py` on branch `feat/component-benchmark-dashboard` at commit efda2d0 | 1 | The owner's own public repository; no licence file was checked | None | Profile generation cases |
| d3 | Synthetic product configs and change records written for these cases | 3 | Own | None | Validation and change cases |

## Rules

- Record the licence before use.
- Each eval case carries `"data": "<ID>"` naming its source.
- d2 goes stale when the infra repo adds or renames a switch. Re-read it then.
