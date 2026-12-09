"""Mandatory script matrix: independent literal oracle, never acoustic truth."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
MATRIX = ROOT / "data/evaluation/integral-matrix22-v1.json"
SPEC = importlib.util.spec_from_file_location(
    "matrix_annotations", ROOT / "tools/annotate_real_voice.py"
)
annotations = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(annotations)


def matrix():
    return json.loads(MATRIX.read_text(encoding="utf-8"))


def test_all_22_original_script_cases_remain_separate_from_acoustic_truth():
    reference = matrix()
    assert reference["verification_scope"] == "LITERAL_SCALARS_ONLY"
    assert reference["speech_verified"] is False
    assert [r["case_id"] for r in reference["cases"]] == [f"MP-{i:04d}" for i in range(80, 102)]
    assert all(
        r["relations_status"] == "PENDING_STRUCTURED_VERIFICATION" for r in reference["cases"]
    )


@pytest.mark.parametrize("index", range(22))
def test_manual_scalar_reference_agrees_with_literal_script_not_engine(index):
    row = matrix()["cases"][index]
    text = row["script"]
    assert hashlib.sha256(text.encode()).hexdigest() == row["script_text_sha256"]
    assert row["reference_source_kind"] == "PRE_RECORDING_SCRIPT"
    for evidence in row["evidence"].values():
        assert text[evidence["start"] : evidence["end"]] == evidence["raw"]
    assert annotations.number(row["evidence"]["quantity"]["raw"]) == row["expected_quantity"]
    fields = annotations.annotate(text, "script", "")
    prices = [f for f in fields if f["field"] == "price" and f["value"] is not None]
    assert len(prices) == 1
    assert prices[0]["value"] == float(row["expected_stated_amount"])
    assert prices[0]["modality"] == row["expected_literal_modality"]
    assert prices[0]["currency"] == "BOB"
    assert prices[0]["acoustic_status"] == "PENDING_HUMAN_LISTENING"


def test_source_distribution_keeps_the_fixture_required_by_shipped_tests():
    import tomllib

    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    included = config["tool"]["hatch"]["build"]["targets"]["sdist"]["include"]
    assert "/data/evaluation/integral-matrix22-v1.json" in included
