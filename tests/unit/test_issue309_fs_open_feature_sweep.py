"""Issue #309 — FsOpenFeature is in-scope on the 035 fidelity floor and its
fields compare through the generic field-plane rules (metadata reader path)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT / "debug", _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug.fullsweep import coverage as C  # noqa: E402
from debug.fullsweep import compare  # noqa: E402
from debug.fullsweep import fieldplane as FP  # noqa: E402

FLOOR_JSON = _ROOT / "specs" / "035-fullsweep-fidelity" / "contracts" / C.COVERAGE_FLOOR_NAME
GUID = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
MS_OWNER = "LangProject.MsFeatureSystemOA.FeaturesOC"


def _ws_mapping():
    return compare.build_writing_system_mapping(["en"], ["en"])


def _compare(field, src, tgt, *, field_type):
    return FP.compare_field(
        "FsOpenFeature", field, src, tgt,
        ws_mapping=_ws_mapping(),
        source_ws_keys=frozenset({"en"}),
        target_ws_keys=frozenset({"en"}),
        target_ws_tags=("en",),
        field_type=field_type,
    )


def test_fs_open_feature_on_coverage_floor_in_scope_only():
    floor = C.load_coverage_floor()
    assert "FsOpenFeature" in floor.in_scope_classes
    assert "FsOpenFeature" not in floor.excluded_present_unmeasured


def test_fs_open_feature_maps_to_inflection_features_only():
    cmap = C.load_class_category_map()
    assert cmap.categories_for("FsOpenFeature") == ("inflection_features",)


@pytest.mark.parametrize("field,field_type,src,tgt,equal", [
    ("Name", "MultiString", {"en": "Open"}, {"en": "Open"}, True),
    ("Name", "MultiString", {"en": "Open"}, {"en": "Other"}, False),
    ("Abbreviation", "MultiString", {"en": "OF"}, {"en": "OF"}, True),
    ("WritingSystem", "Unicode", "en", "en", True),
    ("WritingSystem", "Unicode", "en", "fr", False),
    ("WsSelector", "Integer", -3, -3, True),
    ("WsSelector", "Integer", -3, -4, False),
    ("CatalogSourceId", "Integer", 0, 0, True),
])
def test_fs_open_feature_field_comparisons(field, field_type, src, tgt, equal):
    result = _compare(field, src, tgt, field_type=field_type)
    assert result.performed
    if equal:
        assert result.verdict == compare.EQUAL
    else:
        assert result.verdict == FP.DISTORTED


def test_fs_open_feature_owner_placement_in_features_oc():
    src = {"owner": MS_OWNER, "field": "FeaturesOC"}
    tgt = {"owner": MS_OWNER, "field": "FeaturesOC"}
    result = FP.compare_field(
        "FsOpenFeature", "OwnerPlacement", src, tgt,
        ws_mapping=_ws_mapping(),
        field_type=FP.DERIVED_PLACEMENT_TYPE,
    )
    assert result.verdict == compare.EQUAL


def test_inactive_ws_alternative_counts_as_loss():
    """#305: stored-but-inactive writing-system text must not be ignored."""
    src = {"en": "Open", "fr": "Ouvert"}
    tgt = {"en": "Open"}
    result = _compare("Name", src, tgt, field_type="MultiString")
    assert result.verdict == FP.DISTORTED


def test_corpus_still_lists_only_two_open_feature_instances():
    corpus = json.loads(
        (FLOOR_JSON.parent / "class-presence-corpus.json").read_text(encoding="utf-8"))
    assert corpus["corpus"]["instances"].get("FsOpenFeature") == 2