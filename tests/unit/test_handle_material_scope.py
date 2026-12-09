"""Handle material belongs to accessory evidence, not the adjacent door."""

import pytest

from homex_nlp.contracts import ExtractionRequest
from homex_nlp.engine import RulesEngine


def extract(text):
    result = RulesEngine().extract(
        ExtractionRequest(request_id="handle-scope", text=text, currency_context="BOB")
    )
    assert result.item_proposal is not None
    assert all(c.text == text[c.start : c.end] for c in result.candidates)
    return result


@pytest.mark.parametrize(
    "handle",
    ["jalador metálico", "jaladores metálicos", "tirador de aluminio", "tiradores de aluminio"],
)
@pytest.mark.parametrize("door_material", ["madera", "melamina"])
def test_handle_number_does_not_change_material_ownership(handle, door_material):
    result = extract(f"Un gabinete de melamina con puerta de {door_material} y {handle}.")
    item = result.item_proposal
    door = next(p for p in item.components if p.name == "puerta")
    accessory = next(a for a in item.accessories if a.name == handle)
    material = next(
        c
        for c in result.candidates
        if c.text in ["metálico", "metálicos", "aluminio"] and c.label.startswith("MATERIAL")
    )
    assert material.label == "MATERIAL_ACCESORIO"
    assert material.component_ref is None
    assert material.candidate_id in accessory.evidence_ids
    assert accessory.component_ref == door.component_id
    assert any(
        c.label == "MATERIAL" and c.text == door_material and c.component_ref == door.component_id
        for c in result.candidates
    )
    assert any(
        c.label == "MATERIAL" and c.text == "melamina" and c.component_ref is None
        for c in result.candidates
    )
    assert not any(
        c.label == "MATERIAL"
        and c.text in ["metálico", "metálicos", "aluminio"]
        and c.component_ref == door.component_id
        for c in result.candidates
    )


def test_genuine_door_metal_is_not_reclassified_as_handle_material():
    result = extract("Un gabinete de melamina con puerta metálica y jalador de madera.")
    door = next(p for p in result.item_proposal.components if p.name == "puerta")
    assert any(
        c.label == "MATERIAL" and c.text == "metálica" and c.component_ref == door.component_id
        for c in result.candidates
    )
    accessory = next(a for a in result.item_proposal.accessories if a.name == "jalador de madera")
    assert any(
        c.label == "MATERIAL_ACCESORIO"
        and c.text == "madera"
        and c.candidate_id in accessory.evidence_ids
        for c in result.candidates
    )


def test_two_door_materials_are_not_hidden_as_accessory_materials():
    result = extract("Un gabinete de melamina con puerta de madera y aluminio.")
    door = next(p for p in result.item_proposal.components if p.name == "puerta")
    assert not result.item_proposal.accessories
    assert {
        c.text
        for c in result.candidates
        if c.label == "MATERIAL" and c.component_ref == door.component_id
    } == {"madera", "aluminio"}


def test_explicit_handle_quantity_and_negation_keep_existing_controls():
    positive = extract("Una mesa con dos jaladores metálicos.")
    assert positive.item_proposal.accessories[0].quantity == 2
    negative = extract("Una mesa sin jalador metálico.")
    assert not negative.item_proposal.accessories


def test_handle_material_evidence_link_is_unique():
    result = extract("Un gabinete. Jalador metálico.")
    accessory = next(
        a for a in result.item_proposal.accessories if a.name.casefold() == "jalador metálico"
    )
    material = next(c for c in result.candidates if c.label == "MATERIAL_ACCESORIO")
    assert accessory.evidence_ids.count(material.candidate_id) == 1
    assert len(accessory.evidence_ids) == len(set(accessory.evidence_ids))
