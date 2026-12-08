# Keep percentage discounts out of dimensions

Candidate package0.1.37 extends the quantity-one candidate0.1.36. It is not a
published release or completion of the integral voice/HITL project.

## Percentage evidence and calculation

- `DESCUENTO_PORCENTUAL` retains original text/offsets, the percentage value,
  calculation base and any derived monetary discount. Digits, number words,
  decimal comma/dot, spoken decimal markers and shared percentage enumerations
  use the existing scalar reader with explicit percentage-domain composition.
  A percentage decimal is not parsed using monetary thousands grouping.
- Percentage spans cannot create dimension-chain evidence or `MISSING_AXIS`.
  Real multiplication/length chains retain their existing interpretation.
- Invalid percentages and unresolved calculation bases remain reviewable with
  literal observations. No price range, guessed base, clamping or acoustic
  confidence threshold is introduced.
- A single explicit unit price for commercial quantity one supplies an
  unambiguous base. Otherwise an explicit `sobre el precio unitario` or
  `sobre el total de línea` identifies the requested basis. Intervening owners,
  multiple discounts, alternatives and conditional applicability prevent silent
  conversion. A known total is required; no total is guessed from a reference.
- Derived monetary `DESCUENTO` uses existing Decimal/money ROUND_HALF_UP rules.
  An explicit per-unit base rounds each unit discount before multiplying by
  quantity; an explicit line-total base rounds once. With unit1.05, quantity2
  and10%, these are0.22 and0.21 respectively, not interchangeable values.
- The percentage candidate retains the base kind, amount, original price
  evidence IDs and explicit base-phrase offsets. Shared enumerations retain the
  governing discount evidence. Messages are explanatory, not behavior selectors.

## Single remaining amount after a clear correction

Quantity-one equivalence now also accepts a uniquely active amount after the
existing correction parser rejects superseded amounts. For example, `mil
bolivianos, perdón, de novecientos bolivianos` retains the rejected1000 evidence
and the accepted900 amount with inferred, never explicitly spoken, unit origin.
Every transition must be an established correction. Conflicts, alternatives and
unqualified repetitions are not silently resolved by this extension.

## Verification and limits

```sh
PYTHONPATH=src python -m pytest tests/unit/test_percentage_discounts.py tests/unit/test_single_item_price_equivalence.py -q
```

The diagnostic CTRL-05 percentage is no longer a dimension. Its ambiguous price
and unspecified discount basis are still commercial decisions, not facts to
invent. Literal rate evidence remains available for the later typed HITL flow.
This slice does not finish general segmentation, all monetary-discount/currency
forms, persisted HITL decisions, catalog review, or acoustic validation.

MP-0087 remains an acoustic risk example: whole-audio, segment and contextual
segment ASR agree on13200 while the reading script says3200. Agreement is not
spoken truth. No percentage or arithmetic rule replaces that amount with the
script value. Verified listening is still required to classify the discrepancy.
