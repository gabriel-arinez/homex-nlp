# Keep color choice separate from unknown colors

A standalone color-choice condition now produces literal `SELECCION_COLOR` evidence
without a contradictory `COLOR_NO_RESUELTO` candidate. No concrete color is inferred.

## Review path

1. Check `enrich_knowledge()` in `furniture_knowledge.py`: choice recognition and
   unresolved-color recognition share a clause, rather than making independent decisions.
2. Run `tests/unit/test_color_choice_context.py` for singular/plural forms, punctuation,
   following warranty/installation/price fields, uncertainty, negation and explicit colors.
3. Confirm that candidate text remains the original slice at its original offsets.

## Scope and safeguards

- The choice span ends at the choice token; punctuation and valid connectors before
  recognized subsequent fields do not become unknown pigment descriptions.
- Only a recognized choice enables the narrower service-field boundary. Other unknown
  color descriptions keep their existing review behavior.
- Field punctuation may separate the color cue from its choice value. Independently
  excluded services (for example `sin instalación`) form a choice boundary; their
  negation does not modify the preceding choice. This does not introduce a new
  service-condition acceptance policy.
- Explicit local negation uses the existing negation helper. Local uncertainty or an
  additional unknown/concrete color description prevents automatic acceptance of choice.
- Later independent unknown-color clauses remain reviewable. Ordinary explicit known
  colors keep their accepted evidence and projection.
- Warranty, installation and price evidence remain available to their existing parsers;
  this change does not weaken their validation or remove their pending reviews.

This is a bounded S7 correction, not generalized segmentation (S6), a complete color
combination grammar, or a normalization of all observation phrasing. Packaging and
consumer synchronization are separate release steps.
