# Resolve equivalent single-item prices without claiming an explicit spoken mode

Candidate package: **0.1.36**. Rules: `prf04-rules-context-6-single-item`.
This is an incremental candidate, not the completed integral HOMEX evolution or a
published/deployed release. The previous release manifest is retained separately.

## Behavior

A recognized commercial quantity of one and exactly one positive valid amount
can supply the unit/line arithmetic equivalence when there are no recognized
discounts, alternatives or conditional commercial terms. Missing currency uses
the validated request currency context; mismatches retain the existing refusal.
The amount is never rescaled, converted, or replaced using a reference script.

The `UnitPrice` contract keeps `mode: PRECIO_UNITARIO` as the usable commercial
representation, but records `origin: INFERRED_SINGLE_ITEM_EQUIVALENCE`, never
`EXPLICIT_UNIT`. Its amount, original text span and evidence IDs are retained.
The item validator refuses this inferred origin for any quantity other than one.
Previously explicit unit/total modes preserve their existing origins and decimal
arithmetic. Consumers must use the matching candidate package/schema; older strict
validators do not recognize the additional origin enum member.

| Input | Expected result |
| --- | --- |
| `Una mesa, precio 1500 bolivianos` | `1500.00`, inferred origin, no mode-only price candidate |
| `Dos mesas, precio 1500 bolivianos` | Ambiguous mode retained for human review |
| `Una mesa, precio 1500 bolivianos con descuento del 10 por ciento` | No equivalence inference; percentage handling is a separate pending unit |
| `Una mesa con dos cajones de 500 bolivianos` | Amount ownership remains uncertain; no root-price inference |
| `Una mesa presionitario 8.50 bolivianos` | Existing acoustic scale review remains; no inferred price |
| `Una mesa, precio 1500 dólares` with BOB context | Currency mismatch retained; no automatic conversion |

## Limits and checks

Arithmetic equivalence is **not** evidence of acoustic correctness. It cannot
detect the MP-0087 script/transcription discrepancy on its own. Existing degraded
marker safeguards run first and are not bypassed. No commercial price ranges,
probability thresholds, reference-price replacements or model changes are added.

After component/accessory consolidation, an amount in an unresolved component
scope without a new price clause stays reviewable. This guard preserves the
literal amount rather than assigning it to a parent arbitrarily. Broader clause
segmentation, percentage discounts, historical evaluation and HITL changes remain
separate unfinished tasks in the integral feature document.

```sh
PYTHONPATH=src python -m pytest tests/unit/test_single_item_price_equivalence.py -q
PYTHONPATH=src python tools/export_schemas.py --check
```

Regression expectations changed only where the requested quantity-one rule
intentionally replaces the old mode-only review. Quantity greater than one,
conflicts, invalid amounts, foreign currency, explicit modes, brand numerals and
uncertain component ownership remain checked. The schema snapshots include the
new origin; deterministic wheel identity is recorded in `catalog-release.json`.
