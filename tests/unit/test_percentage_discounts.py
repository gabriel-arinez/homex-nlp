"""Percentage evidence must not become a physical dimension or an invented amount."""

import pytest
from test_final_magnitudes import extract


def test_ctrl05_exact_diagnostic_has_rate_evidence_not_a_dimension_or_invented_base():
    text = (
        "Un estante de melamina de 180 cm de alto, precio 2000 bolivianos "
        "con descuento del 10 por ciento."
    )
    result = extract(text)
    rate = next(c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL")
    assert text[rate.start : rate.end] == rate.text
    assert rate.normalized_value["percentage"] == "10"
    assert rate.normalized_value["base"] is None
    assert rate.decision == "UNRESOLVED"
    assert not any(c.label == "DIMENSION" for c in result.candidates)
    assert not any(w.code == "MISSING_AXIS" for w in result.warnings)


@pytest.mark.parametrize(
    "expression,rate",
    [
        ("10 por ciento", "10"),
        ("diez por ciento", "10"),
        ("10%", "10"),
        ("10,5 %", "10.5"),
        ("diez, por ciento", "10"),
        ("10.500%", "10.500"),
        ("diez coma cinco por ciento", "10.5"),
        ("cero coma cero cinco por ciento", "0.05"),
    ],
)
def test_percentage_without_established_base_retains_literal_and_requires_commercial_review(
    expression, rate
):
    text = f"Un estante de 180 cm de alto, precio 2000 bolivianos con descuento del {expression}."
    result = extract(text)
    percentages = [c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL"]
    assert len(percentages) == 1
    c = percentages[0]
    assert c.normalized_value["percentage"] == rate
    assert c.normalized_value["base"] is None
    assert c.decision == "UNRESOLVED"
    assert c.text in result.item_proposal.observations
    assert not any(w.code == "MISSING_AXIS" for w in result.warnings)
    assert not any(c.label == "DESCUENTO" for c in result.candidates)
    assert any(w.path == "/item_proposal/price/discount" for w in result.warnings)


@pytest.mark.parametrize(
    "quantity,base,expected",
    [
        ("Un", "", "0.11"),
        ("Dos", " sobre el precio unitario", "0.22"),
        ("Dos", " sobre el total de línea", "0.21"),
    ],
)
def test_only_established_base_converts_using_existing_decimal_rounding(quantity, base, expected):
    text = f"{quantity} escritorios, precio unitario 1.05 bolivianos con descuento del 10 por ciento{base}."
    result = extract(text)
    percentage = next(c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL")
    assert percentage.decision == "ACCEPTED"
    assert percentage.normalized_value["monetary_amount"] == expected
    money = [c for c in result.candidates if c.label == "DESCUENTO"]
    assert len(money) == 1 and money[0].normalized_value == expected
    assert not any(w.code == "MISSING_AXIS" for w in result.warnings)


@pytest.mark.parametrize(
    "expression", ["-10 por ciento", "150 por ciento", "diez coma cinco punto dos por ciento"]
)
def test_invalid_or_unsupported_rate_is_preserved_not_partially_recovered(expression):
    result = extract(f"Un escritorio, precio unitario 1000 bolivianos, descuento {expression}.")
    percentages = [c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL"]
    assert len(percentages) == 1 and expression in percentages[0].text
    assert percentages[0].decision == "UNRESOLVED"
    assert not any(c.label == "DESCUENTO" for c in result.candidates)
    assert not any(w.code == "MISSING_AXIS" for w in result.warnings)


def test_multiple_percentages_are_not_silently_added_or_composed():
    result = extract(
        "Un escritorio, precio unitario 1000 bolivianos, descuento 10% y descuento 5%."
    )
    percentages = [c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL"]
    assert len(percentages) == 2 and all(c.decision == "UNRESOLVED" for c in percentages)
    assert not any(c.label == "DESCUENTO" for c in result.candidates)


@pytest.mark.parametrize("connector", ["o", "y", ", y", ","])
def test_shared_discount_prefix_does_not_turn_alternatives_into_an_applied_discount(connector):
    result = extract(
        f"Un escritorio, precio unitario 1000 bolivianos con descuento 10% {connector} 20%."
    )
    percentages = [c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL"]
    assert len(percentages) == 2 and all(c.decision == "UNRESOLVED" for c in percentages)
    assert [c.normalized_value["percentage"] for c in percentages] == ["10", "20"]
    assert not any(c.label == "DESCUENTO" for c in result.candidates)


def test_conditional_percentage_is_not_applied_as_an_unconditional_discount():
    result = extract(
        "Un escritorio, precio unitario 1000 bolivianos con descuento 10% si paga al contado."
    )
    percentage = next(c for c in result.candidates if c.label == "DESCUENTO_PORCENTUAL")
    assert percentage.decision == "UNRESOLVED"
    assert percentage.normalized_value["monetary_amount"] is None
    assert not any(c.label == "DESCUENTO" for c in result.candidates)


def test_real_dimension_chain_and_monetary_discount_keep_existing_meaning():
    result = extract(
        "Un escritorio de 10 por 100 cm, precio unitario 1000 bolivianos, descuento 50"
    )
    assert not any(c.label == "DESCUENTO_PORCENTUAL" for c in result.candidates)
    assert any(c.label == "DIMENSION" for c in result.candidates)
    assert any(c.label == "DESCUENTO" and c.normalized_value == "50.00" for c in result.candidates)
