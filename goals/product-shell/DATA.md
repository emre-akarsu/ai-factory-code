# Data register: product shell

## Data ladder

1. Public data, as the floor.
2. Official sandboxes, for realistic API behaviour.
3. Synthetic data shaped by rungs 1 and 2, for volume and edge cases.
4. Consented pilot data, as the golden set. Only this rung proves the product.

## Sources

| ID | Source | Rung | Licence or terms | Personal data | Feeds |
|---|---|---|---|---|---|
| d1 | Invented people, practices and passwords written for these cases, on example.com addresses | 3 | Own | None: no real person | Every case |
| d2 | The invented company's year of documents from scripts/make_company.py | 3 | Own | None | Cases that load the sample company |
| d3 | Hostile inputs written for these cases: unsafe XML, zip files with climbing paths, wrong file types | 3 | Own | None | Negative cases |

## Rules

- Record the licence before use.
- Each eval case carries `"data": "<ID>"` naming its source.
- No real email address, password or client document goes into a case.
