"""Issue #311 phase 2 -- StStyle census promotion.

StStyle is in_scope on the 035 coverage floor, admitted to the natural-key
identity roster by exact Name (plain Unicode, no writing system), keyed in
the sweep identity remap, and compared by the name-keyed definition
comparator in Lib/styles.py. REQUIRED_CLASS_COUNT moves with the floor.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT / "debug", _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug.fullsweep import coverage as C  # noqa: E402
from debug.fullsweep import identity as I  # noqa: E402
from gramtrans.Lib import census  # noqa: E402
from gramtrans.Lib.styles import compare_styles_by_name  # noqa: E402


def test_ststyle_on_coverage_floor_in_scope_only():
    floor = C.load_coverage_floor()
    assert "StStyle" in floor.in_scope_classes
    assert "StStyle" not in floor.excluded_present_unmeasured
    assert len(floor.in_scope_classes) == 82  # + CmBaseAnnotation (#312)
    assert census.REQUIRED_CLASS_COUNT == 82


def test_ststyle_has_no_category_and_says_why():
    cmap = C.load_class_category_map()
    assert cmap.categories_for("StStyle") == ()
    assert cmap.unmapped_reason_for("StStyle") == "post-pass-no-category"
    rows = cmap.entries_for("StStyle")
    assert len(rows) == 1
    assert rows[0].inventory_tables == (1,)


def test_ststyle_admitted_to_natural_key_roster_by_name():
    roster = I.NaturalKeyRoster.load()
    assert roster.admits("StStyle")
    entry = roster.entry("StStyle")
    assert "Name" in entry.natural_key
    assert entry.key_unique_by_construction is True
    # census definition agrees with the roster (verify_roster_sources
    # raises on any disagreement between the two documents and the code).
    census.verify_roster_sources()
    definition = census.NATURAL_KEY_DEFINITIONS["StStyle"]
    assert definition.ws_scope == census.WS_SCOPE_PLAIN
    style = SimpleNamespace(Name="MyCustomGloss")
    assert census.natural_key_of(style, definition, None) == "MyCustomGloss"
    assert census.natural_key_of(
        SimpleNamespace(Name=""), definition, None) is None


def test_identity_remap_matches_styles_by_name_not_guid():
    roster = I.NaturalKeyRoster.load()
    source = I.RemapSide(
        values={"StStyle": {
            "src-normal": {"Name": "Normal"},
            "src-gloss": {"Name": "MyCustomGloss"},
            "src-missing": {"Name": "OnlyOnSource"},
        }},
        owner_index={},
    )
    target = I.RemapSide(
        values={"StStyle": {
            "tgt-normal": {"Name": "Normal"},
            "tgt-gloss": {"Name": "MyCustomGloss"},
        }},
        owner_index={},
    )
    record = I.build_identity_remap_record(roster, source, target)
    assert record.target_for("StStyle", "src-normal") == "tgt-normal"
    assert record.target_for("StStyle", "src-gloss") == "tgt-gloss"
    assert record.target_for("StStyle", "src-missing") is None


def test_name_keyed_comparator_flags_missing_source_style():
    def style(name, **kw):
        base = dict(Name=name, ShortName=name, Type=0, Context=0,
                    Structure=0, Function=0, UserLevel=0,
                    IsPublishedTextStyle=True, IsFootnoteStyle=False,
                    IsBuiltIn=False, BasedOnRA=None, NextRA=None, Rules=None)
        base.update(kw)
        return SimpleNamespace(**base)

    result = compare_styles_by_name(
        [style("Normal"), style("MyCustomGloss")],
        [style("Normal")],
    )
    assert result["missing"] == ["MyCustomGloss"]
    assert result["matched"] == ["Normal"]
    assert result["diverged"] == {}
