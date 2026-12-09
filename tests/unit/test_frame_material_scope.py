"""A named frame must not make glass doors inherit its aluminum material."""

import pytest

from homex_nlp.contracts import ExtractionRequest
from homex_nlp.engine import RulesEngine


def extract(text):
    result = RulesEngine().extract(
        ExtractionRequest(request_id="frame-owner", text=text, currency_context="BOB")
    )
    assert result.item_proposal is not None
    assert all(c.text == text[c.start : c.end] for c in result.candidates)
    return result


@pytest.mark.parametrize("door,frame", [("puerta", "marco"), ("puertas", "marcos")])
@pytest.mark.parametrize("connector", [" y ", " con ", ", "])
def test_literal_frame_and_door_keep_separate_materials(door, frame, connector):
    result = extract(f"Un gabinete de melamina con {door} de vidrio{connector}{frame} de aluminio.")
    parts = {c.name: c.component_id for c in result.item_proposal.components}
    assert door in parts and frame in parts
    assert any(
        c.label == "MATERIAL" and c.text == "vidrio" and c.component_ref == parts[door]
        for c in result.candidates
    )
    assert any(
        c.label == "MATERIAL" and c.text == "aluminio" and c.component_ref == parts[frame]
        for c in result.candidates
    )
    assert not any(
        c.label == "MATERIAL" and c.text == "aluminio" and c.component_ref == parts[door]
        for c in result.candidates
    )
    assert any(
        c.label == "MATERIAL" and c.text == "melamina" and c.component_ref is None
        for c in result.candidates
    )
    assert result.item_proposal.quantity == 1


def test_explicit_nested_frame_does_not_steal_door_handle():
    result = extract(
        "Un gabinete de melamina con puerta de vidrio con un marco de aluminio y jalador metálico."
    )
    door = next(c for c in result.item_proposal.components if c.name == "puerta")
    frame = next(c for c in result.item_proposal.components if c.name == "marco")
    handle = next(a for a in result.item_proposal.accessories if a.name == "jalador metálico")
    assert handle.component_ref == door.component_id
    assert handle.component_ref != frame.component_id
    assert any(
        c.label == "MATERIAL_ACCESORIO"
        and c.text == "metálico"
        and c.candidate_id in handle.evidence_ids
        for c in result.candidates
    )


def test_direct_frame_accessory_link_is_not_overridden_by_parent():
    result = extract(
        "Un gabinete con puerta de vidrio con marco de aluminio con dos rieles telescópicos."
    )
    frame = next(c for c in result.item_proposal.components if c.name == "marco")
    rails = next(a for a in result.item_proposal.accessories if "rieles" in a.name)
    assert rails.component_ref == frame.component_id
    assert rails.quantity == 2


def test_excluded_frame_does_not_make_its_material_accepted():
    result = extract("Un gabinete con puerta de vidrio sin marco de aluminio.")
    assert not any(c.name == "marco" for c in result.item_proposal.components)
    assert not any(
        c.label == "MATERIAL" and c.text == "aluminio" and c.decision == "ACCEPTED"
        for c in result.candidates
    )


def test_actual_two_materials_on_one_door_are_not_reassigned_to_fictional_frame():
    result = extract("Un gabinete con puerta de vidrio y aluminio.")
    door = next(c for c in result.item_proposal.components if c.name == "puerta")
    assert not any(c.name == "marco" for c in result.item_proposal.components)
    assert {
        c.text
        for c in result.candidates
        if c.label == "MATERIAL" and c.component_ref == door.component_id
    } == {"vidrio", "aluminio"}


@pytest.mark.parametrize("phrase", ["marca Marco", "según marco de referencia"])
def test_nonphysical_frame_mentions_do_not_create_components(phrase):
    result = extract(f"Un gabinete {phrase}.")
    assert not any(c.name.casefold() == "marco" for c in result.item_proposal.components)


def test_comma_before_positive_nested_link_does_not_lose_door_handle():
    result = extract(
        "Un gabinete con puerta de vidrio, con un marco de aluminio y jalador metálico."
    )
    door = next(c for c in result.item_proposal.components if c.name == "puerta")
    handle = next(a for a in result.item_proposal.accessories if a.name == "jalador metálico")
    assert handle.component_ref == door.component_id


def test_frame_without_positive_attachment_does_not_capture_later_accessory():
    result = extract("Un gabinete con puerta de vidrio y marco de aluminio y ruedas.")
    frame = next(c for c in result.item_proposal.components if c.name == "marco")
    wheels = next(a for a in result.item_proposal.accessories if a.name == "ruedas")
    assert wheels.component_ref is None
    assert wheels.component_ref != frame.component_id


@pytest.mark.parametrize(
    "clause", ["En el marco de una promoción", "Según el marco legal del contrato"]
)
def test_conceptual_frame_clause_does_not_invent_a_physical_part(clause):
    result = extract(f"Un gabinete. {clause}, precio unitario 1500 bolivianos.")
    assert not any(c.name.casefold() == "marco" for c in result.item_proposal.components)
    assert result.item_proposal.price.unit_price_input == "1500.00"


@pytest.mark.parametrize("count", ["un", "dos"])
def test_bare_frame_with_positive_physical_product_attachment_is_preserved(count):
    result = extract(f"Un gabinete con {count} marco{'s' if count == 'dos' else ''}.")
    assert any(c.name.startswith("marco") for c in result.item_proposal.components)
    assert result.item_proposal.quantity == 1


def test_frame_with_contiguous_physical_measurement_remains_recognized():
    result = extract("Un gabinete con marco de cincuenta centímetros de ancho.")
    frame = next(c for c in result.item_proposal.components if c.name == "marco")
    assert any(
        d.component_ref == frame.component_id and d.value_mm == "500"
        for d in result.item_proposal.dimensions
    )
