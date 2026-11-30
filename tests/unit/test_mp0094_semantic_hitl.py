"""Regression tests for MP-0094 and generalized thickness/geometry/color semantics."""

from homex_nlp.contracts import ExtractionRequest
from homex_nlp.engine import RulesEngine

MP_0094 = (
    "Diez escritorios en ele, de un metro sesenta por un metro sesenta de largo, "
    "sesenta centímetros de profundidad y dos metros de alto. Melamina de quince milímetros, "
    "mesón engrosado a treinta y tapacantos de PVC. Bandeja para teclado con rieles telescópicos, "
    "porta CPU móvil, estante de cuatro puertas y espacios para documentos. "
    "Cajonería móvil con dos cajones papeleros y uno archivador, rieles telescópicos, "
    "jaladores metálicos y chapa de seguridad. Color a elección. "
    "Precio unitario de cuatro mil seiscientos bolivianos."
)


def _extract(text: str):
    return RulesEngine().extract(
        ExtractionRequest(request_id="test-mp0094", text=text, currency_context="BOB")
    )


def test_mp0094_full_semantic_extraction():
    res = _extract(MP_0094)
    item = res.item_proposal
    assert item is not None
    assert item.name == "escritorios en L"
    assert item.quantity == 10
    assert item.price is not None
    assert item.price.unit_price_input == "4600.00"
    assert item.price.line_total == "46000.00"
    assert item.observations == "Color a elección"

    dims = {(d.axis, d.value, d.unit) for d in item.dimensions}
    assert ("lado_1", "160", "cm") in dims
    assert ("lado_2", "160", "cm") in dims
    assert ("profundidad", "60", "cm") in dims
    assert ("alto", "2", "m") in dims

    comp_names = [c.name for c in item.components]
    assert "mesón" in comp_names
    assert "estante" in comp_names
    assert "Cajonería móvil" in comp_names
    assert "puertas" not in comp_names
    assert "papeleros" not in comp_names

    # 15 mm general material thickness is ACCEPTED; 30 mm mesón is inferred UNRESOLVED
    general_15 = next(t for t in item.thicknesses if t.value == "15")
    assert general_15.component_ref is None
    c_15 = next(c for c in res.candidates if c.candidate_id in general_15.evidence_ids)
    assert c_15.decision == "ACCEPTED"

    meson_30 = next(t for t in item.thicknesses if t.value == "30")
    assert meson_30.component_ref is not None
    assert meson_30.original_text == "treinta"
    c_30 = next(c for c in res.candidates if c.candidate_id in meson_30.evidence_ids)
    assert c_30.decision == "UNRESOLVED"

    # Color a elección is ACCEPTED (valid commercial condition)
    c_color = next(c for c in res.candidates if c.label == "SELECCION_COLOR")
    assert c_color.decision == "ACCEPTED"

    # Symmetric L-shape geometry is ACCEPTED without redundant axis/orientation warning
    c_geo = next(c for c in res.candidates if c.label == "GEOMETRIA")
    assert c_geo.decision == "ACCEPTED"
    assert not any(w.code == "MISSING_AXIS" for w in res.warnings)
    assert sum(1 for w in res.warnings if w.code == "MISSING_UNIT") == 1


def test_thickness_semantic_variants():
    # Tablero de melamina de 15 mm -> associated to tablero
    r_tablero = _extract("Un escritorio con tablero de melamina de 15 mm.")
    t_tab = r_tablero.item_proposal.thicknesses[0]
    assert t_tab.component_ref is not None
    assert t_tab.value == "15"

    # Melamina de 15 y 18 mm -> both preserved, both UNRESOLVED for distribution
    r_multi = _extract("Un escritorio de melamina de 15 y 18 mm.")
    assert [t.value for t in r_multi.item_proposal.thicknesses] == ["15", "18"]
    assert all(
        any(
            c.decision == "UNRESOLVED"
            for c in r_multi.candidates
            if c.candidate_id in t.evidence_ids
        )
        for t in r_multi.item_proposal.thicknesses
    )

    # Espesor sin contexto -> UNRESOLVED
    r_bare = _extract("Un escritorio con espesor de 18 mm.")
    t_bare = r_bare.item_proposal.thicknesses[0]
    assert t_bare.component_ref is None
    assert any(
        c.decision == "UNRESOLVED"
        for c in r_bare.candidates
        if c.candidate_id in t_bare.evidence_ids
    )
