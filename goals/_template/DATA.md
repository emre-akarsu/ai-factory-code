# Data register

Every eval case rests on a source listed here. Fill this in before drafting cases. The stage gate fails while any line is still marked TODO.

## Data ladder

1. Public data, as the floor.
2. Official sandboxes, for realistic API behaviour.
3. Synthetic data shaped by rungs 1 and 2, for volume and edge cases.
4. Consented pilot data, as the golden set. Only this rung proves the product.

Stages T0 and T1 must be testable on rungs 1 to 3. Nothing before T2 may depend on rung 4.

## Sources

| ID | Source | Rung | Licence or terms | Personal data | Feeds |
|---|---|---|---|---|---|
| d1 | TODO: name and link | TODO: 1, 2, 3 or 4 | TODO: licence or terms, with link | TODO: none, or yes with the lawful basis | TODO: which eval cases or tags |

## Rules

- Record the licence before use. Many public datasets are research-only.
- Anything with personal data needs a lawful basis before it enters an eval set.
- Each eval case carries `"data": "<ID>"` naming its source.
- A source you could not verify stays marked TODO, with what is missing.
