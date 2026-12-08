"""Arithmetic equivalence is not proof of acoustic accuracy or a spoken price mode."""

import pytest

from homex_nlp.contracts import ExtractionRequest, ExtractionResult
from homex_nlp.engine import RulesEngine


def extract(text, currency="BOB"):
    return RulesEngine().extract(
        ExtractionRequest(request_id="single-item-price", text=text, currency_context=currency)
    )


@pytest.mark.parametrize("quantity", ["Una", "1", "Cantidad de una unidad, una"])
@pytest.mark.parametrize("currency", ["BOB", "USD"])
def test_single_valid_amount_uses_context_with_inferred_not_explicit_origin(quantity, currency):
    text = f"{quantity} mesa de melamina, precio 1500"
    result = extract(text, currency)
    assert result.item_proposal.quantity == 1
    price = result.item_proposal.price
    assert price is not None
    assert price.mode == "PRECIO_UNITARIO"
    assert price.origin == "INFERRED_SINGLE_ITEM_EQUIVALENCE"
    assert price.stated_amount == price.unit_price_input == price.line_total == "1500.00"
    assert price.currency == currency
    evidence = [c for c in result.candidates if c.candidate_id in price.evidence_ids]
    assert len(evidence) == 1
    assert evidence[0].decision == "ACCEPTED"
    assert text[evidence[0].start : evidence[0].end] == evidence[0].text == "1500"
    assert not any(c.label == "PRECIO_AMBIGUO" for c in result.candidates)
    assert ExtractionResult.model_validate_json(result.model_dump_json()) == result


@pytest.mark.parametrize(
    "text",
    [
        "Dos mesas de melamina, precio 1500 bolivianos",
        "Mesa con un cajón, precio 1500 bolivianos",
        "Una mesa con dos cajones de 500 bolivianos",
        "Una mesa, precio 1500 bolivianos con descuento del 10 por ciento",
        "Una mesa, precio 1500 bolivianos con descuento 50",
        "Una mesa, precio 1500 bolivianos o precio 1800 bolivianos",
        "Una mesa, precio desde 1500 bolivianos",
        "Una mesa, precio 1500 bolivianos en cuotas",
    ],
)
def test_uncertain_commercial_conditions_do_not_resolve_by_quantity_one(text):
    assert extract(text).item_proposal.price is None


def test_matching_currency_needs_no_currency_confirmation_and_mismatch_stays_blocked():
    matching = extract("Una mesa, precio 1500 bolivianos")
    assert matching.item_proposal.price.currency == "BOB"
    assert not any(w.code == "UNSUPPORTED_CURRENCY" for w in matching.warnings)
    mismatch = extract("Una mesa, precio 1500 dólares")
    assert mismatch.item_proposal.price is None
    assert any(w.code == "UNSUPPORTED_CURRENCY" for w in mismatch.warnings)


def test_degraded_acoustic_marker_still_requires_price_review_for_quantity_one():
    result = extract("Una mesa presionitario 8.50 bolivianos")
    assert result.item_proposal.price is None
    assert any(w.code == "INVALID_PRICE" for w in result.warnings)


def test_explicit_unit_price_keeps_its_existing_origin():
    price = extract("Una mesa, precio unitario 1500 bolivianos").item_proposal.price
    assert price.origin == "EXPLICIT_UNIT"
    assert price.unit_price_input == "1500.00"


def test_noncommercial_height_range_does_not_create_a_price_condition():
    price = extract(
        "Una mesa ajustable hasta 90 cm de alto, precio 1500 bolivianos"
    ).item_proposal.price
    assert price.origin == "INFERRED_SINGLE_ITEM_EQUIVALENCE"


def test_unambiguous_correction_leaves_one_active_amount_without_losing_rejected_evidence():
    result = extract("Una mesa de madera de mil bolivianos, perdón, de novecientos bolivianos")
    assert result.item_proposal.price.origin == "INFERRED_SINGLE_ITEM_EQUIVALENCE"
    assert result.item_proposal.price.stated_amount == "900.00"
    assert any(c.text == "mil" and c.decision == "REJECTED" for c in result.candidates)
    assert any(c.text == "novecientos" and c.decision == "ACCEPTED" for c in result.candidates)


def test_serialized_inferred_origin_cannot_be_used_for_quantity_greater_than_one():
    raw = extract("Una mesa, precio 1500 bolivianos").model_dump(mode="json")
    raw["item_proposal"]["quantity"] = 2
    raw["item_proposal"]["price"]["line_total"] = "3000.00"
    with pytest.raises(ValueError, match="commercial quantity one"):
        ExtractionResult.model_validate(raw)
