"""Color choice is a literal commercial condition, not an unknown pigment."""

import pytest

from homex_nlp.contracts import ExtractionRequest
from homex_nlp.engine import RulesEngine


def extract(text):
    result = RulesEngine().extract(
        ExtractionRequest(request_id="color-choice-context", text=text, currency_context="BOB")
    )
    assert result.text_original == text
    assert all(c.text == text[c.start : c.end] for c in result.candidates)
    assert result.item_proposal is not None
    return result


@pytest.mark.parametrize("product", ["Una mesa", "Tres escritorios", "Dos estantes"])
@pytest.mark.parametrize(
    "literal",
    ["color a elección", "colores a elección", "color elección", "colores: a elección"],
)
def test_standalone_choice_preserves_literal_without_contradictory_unknown(product, literal):
    result = extract(f"{product}. {literal},")
    choice = next(c for c in result.candidates if c.label == "SELECCION_COLOR")
    assert choice.text == literal
    assert choice.decision == "ACCEPTED"
    assert not any(c.label == "COLOR_NO_RESUELTO" for c in result.candidates)
    assert result.item_proposal.primary_color is None
    assert result.item_proposal.secondary_color is None


@pytest.mark.parametrize("connector", [", ", " y ", "; ", " "])
@pytest.mark.parametrize(
    "following, label, literal",
    [
        ("garantía de dos años", "ESPECIFICACION", "garantía de dos años"),
        ("incluye instalación", "ESPECIFICACION", "incluye instalación"),
        ("instalación incluida", "ESPECIFICACION", "instalación incluida"),
        ("precio unitario 2100 bolivianos", "PRECIO", None),
    ],
)
def test_choice_stops_before_independent_information(connector, following, label, literal):
    result = extract(f"Un escritorio. Color a elección{connector}{following}.")
    assert any(c.label == "SELECCION_COLOR" and c.decision == "ACCEPTED" for c in result.candidates)
    assert not any(c.label == "COLOR_NO_RESUELTO" for c in result.candidates)
    if literal:
        assert any(c.label == label and c.text == literal for c in result.candidates)
        assert literal in result.item_proposal.observations
    else:
        assert result.item_proposal.price.unit_price_input == "2100.00"
    assert result.item_proposal.primary_color is None


@pytest.mark.parametrize(
    "phrase", ["no color a elección", "sin color a elección", "color no a elección"]
)
def test_negated_choice_is_not_accepted(phrase):
    result = extract(f"Una mesa. {phrase}.")
    assert not any(
        c.label == "SELECCION_COLOR" and c.decision == "ACCEPTED" for c in result.candidates
    )
    assert result.item_proposal.primary_color is None


@pytest.mark.parametrize(
    "phrase",
    ["quizás color a elección", "color a elección por confirmar", "color a elección con negro"],
)
def test_uncertain_or_conflicting_choice_remains_reviewable(phrase):
    result = extract(f"Dos estantes. {phrase}.")
    assert not any(
        c.label == "SELECCION_COLOR" and c.decision == "ACCEPTED" for c in result.candidates
    )
    assert any(c.decision == "UNRESOLVED" for c in result.candidates if "COLOR" in c.label)
    assert result.item_proposal.primary_color is None


def test_unknown_generic_color_does_not_become_a_specific_color():
    result = extract("Una mesa. Color maderable con negro.")
    assert result.item_proposal.primary_color is None
    assert any(c.label == "COLOR_NO_RESUELTO" for c in result.candidates)


def test_explicit_color_keeps_accepted_literal_and_evidence():
    result = extract("Una mesa. Color negro.")
    color = next(c for c in result.candidates if c.label == "COLOR")
    assert color.decision == "ACCEPTED" and color.text == "negro"
    assert result.item_proposal.primary_color.value == "negro"
    assert color.candidate_id in result.item_proposal.primary_color.evidence_ids


def test_later_unresolved_color_is_not_suppressed_by_an_earlier_choice():
    result = extract("Una mesa. Color a elección; color qhantati.")
    assert any(c.label == "SELECCION_COLOR" and c.decision == "ACCEPTED" for c in result.candidates)
    assert any(c.label == "COLOR_NO_RESUELTO" and c.text == "qhantati" for c in result.candidates)


@pytest.mark.parametrize("service", ["garantía", "instalación", "entrega", "traslado"])
def test_independently_excluded_service_does_not_negate_choice(service):
    text = f"Un escritorio, color a elección sin {service}, precio 1500 bolivianos"
    result = extract(text)
    choice = next(c for c in result.candidates if c.label == "SELECCION_COLOR")
    assert choice.decision == "ACCEPTED" and choice.text == "color a elección"
    assert not any(c.label == "COLOR_NO_RESUELTO" for c in result.candidates)
    assert f"sin {service}" in result.text_original[choice.end :]
    assert result.item_proposal.price is not None
    assert result.item_proposal.primary_color is None


@pytest.mark.parametrize("punctuation", [".", ";", ":", ","])
def test_field_punctuation_does_not_erase_choice(punctuation):
    result = extract(f"Un escritorio, colores{punctuation} A elección, precio 1500 bolivianos")
    choice = next(c for c in result.candidates if c.label == "SELECCION_COLOR")
    assert choice.text == f"colores{punctuation} A elección"
    assert choice.decision == "ACCEPTED"
    assert not any(c.label == "COLOR_NO_RESUELTO" for c in result.candidates)
    assert result.item_proposal.price is not None
    assert result.item_proposal.primary_color is None


def test_malformed_negation_does_not_accept_color_choice():
    result = extract("Una mesa. Color a elección sin no garantía.")
    assert not any(
        c.label == "SELECCION_COLOR" and c.decision == "ACCEPTED" for c in result.candidates
    )
    assert result.item_proposal.primary_color is None
