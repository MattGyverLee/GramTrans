"""Issue #22 Part 2 -- true Overwrite blanking (GramTrans-side mirror).

flexicon has no mirror mode, so GramTrans computes deletions from the
source/pre-overwrite target props dicts (conflict.compute_overwrite_deletions,
shared by Preview and Move) and clears them directly with read-back
verification. Merge never blanks; operator-SKIPped writing systems and
interactive keep-target decisions are never blanked.
"""
from types import SimpleNamespace as NS

from gramtrans.Lib.conflict import (
    ItemDisposition, apply_overwrite_deletions, compute_disposition,
    compute_overwrite_deletions,
)
from gramtrans.Lib.models import ConflictMode


def _deletions(src, tgt, **kw):
    return [(d.field, d.ws_id) for d in
            compute_overwrite_deletions(src, tgt, **kw)]


def test_target_only_ws_alternative_is_blanked():
    src = {"Gloss": {"en": "sky"}}
    tgt = {"Gloss": {"en": "sky", "fr": "ciel"}}
    assert _deletions(src, tgt, ws_map={"en": "en"}) == [("Gloss", "fr")]


def test_source_blanked_alternative_is_blanked_under_mapping():
    src = {"Gloss": {"en": "sky", "fr": ""}}
    tgt = {"Gloss": {"en": "sky", "fr": "ciel"}}
    assert _deletions(src, tgt, ws_map={"en": "en", "fr": "fr"}) == [
        ("Gloss", "fr")]


def test_mapped_alternative_with_source_text_is_kept():
    src = {"Gloss": {"en": "sky", "fr": "ciel"}}
    tgt = {"Gloss": {"en": "sky", "fr": "ciel"}}
    assert _deletions(src, tgt, ws_map={"en": "en", "fr": "fr"}) == []


def test_operator_skipped_ws_is_never_blanked():
    src = {"Gloss": {"en": "sky"}}
    tgt = {"Gloss": {"en": "sky", "fr": "ciel"}}
    assert _deletions(src, tgt, ws_map={"en": "en"},
                      skipped_ws={"fr"}) == []


def test_unmapped_source_text_protects_target_alternative():
    # Source fr text exists but is not mapped: not transferred, so the
    # target fr alternative must not be destroyed either.
    src = {"Gloss": {"en": "sky", "fr": "ciel-src"}}
    tgt = {"Gloss": {"en": "sky", "fr": "ciel-tgt"}}
    assert _deletions(src, tgt, ws_map={"en": "en"}) == []


def test_scalar_and_ra_blanking_rules():
    src = {"Source": "", "StatusRA": "", "HomographNumber": 0,
           "DoNotPublishInRC": []}
    tgt = {"Source": "old", "StatusRA": "guid-1", "HomographNumber": 3,
           "DoNotPublishInRC": ["guid-2"], "AbsentRA": "guid-3"}
    # Scalar blanked; RA blanked only on explicit empty source key;
    # explicit int default resets and explicit empty RC clears
    # (remainder slice; resolver-routed fields stay keep_fields).
    assert _deletions(src, tgt) == [
        ("DoNotPublishInRC", None), ("HomographNumber", None),
        ("Source", None), ("StatusRA", None)]


def test_keep_fields_and_custom_fields_excluded():
    src = {}
    tgt = {"Gloss": {"fr": "ciel"}, "CustomField.Note": "x"}
    assert _deletions(src, tgt, keep_fields={"Gloss"}) == []


def test_deletion_only_divergence_is_overwrite_disposition():
    src = {"Gloss": {"en": "sky"}}
    tgt = {"Gloss": {"en": "sky", "fr": "ciel"}}
    assert compute_disposition(
        src, tgt, ConflictMode.OVERWRITE,
        ws_map={"en": "en"}) == ItemDisposition.OVERWRITE
    # Merge (UPDATE) still never treats a target-only alt as divergence.
    assert compute_disposition(
        src, tgt, ConflictMode.UPDATE,
        ws_map={"en": "en"}) == ItemDisposition.SKIP


class _FakeMultiString:
    def __init__(self, alts):
        self.alts = dict(alts)  # handle -> text

    def get_String(self, handle):
        return NS(Text=self.alts.get(handle, ""))

    def set_String(self, handle, value):
        if value is None:
            self.alts.pop(handle, None)
        else:
            self.alts[handle] = value


def _target(handles):
    return NS(WritingSystems=NS(
        GetAll=lambda: [NS(Id=i, Handle=h) for i, h in handles.items()],
        GetAllInStore=lambda: []))


def test_apply_clears_multistring_scalar_and_ra_verified():
    obj = NS(Gloss=_FakeMultiString({1: "sky", 2: "ciel"}),
             Source="old", StatusRA=NS(Guid="guid-1"))
    deletions = compute_overwrite_deletions(
        {"Gloss": {"en": "sky"}, "Source": "", "StatusRA": ""},
        {"Gloss": {"en": "sky", "fr": "ciel"}, "Source": "old",
         "StatusRA": "guid-1"},
        ws_map={"en": "en"})
    applied, failures = apply_overwrite_deletions(
        obj, deletions, _target({"en": 1, "fr": 2}), dropped=[])
    assert (applied, failures) == (3, 0)
    assert obj.Gloss.alts == {1: "sky"}
    assert obj.Source == ""
    assert obj.StatusRA is None


def test_apply_failure_is_recorded_not_counted():
    obj = NS(Gloss=_FakeMultiString({2: "ciel"}))
    deletions = compute_overwrite_deletions(
        {}, {"Gloss": {"fr": "ciel"}})
    dropped = []
    applied, failures = apply_overwrite_deletions(
        obj, deletions, _target({}), dropped=dropped,
        owner_kind="LexSense", owner_guid="g1")
    assert (applied, failures) == (0, 1)
    assert obj.Gloss.alts == {2: "ciel"}  # untouched
    assert len(dropped) == 1
    assert "Gloss[fr]" in dropped[0].reason


def test_preview_render_matches_move_computation(monkeypatch):
    from gramtrans.Lib import merge_preview, preview
    from gramtrans.Lib.models import GrammarCategory, PlannedOverwrite

    props = {
        ("src", "g1"): {"Gloss": {"en": "sky"}},
        ("tgt", "g1"): {"Gloss": {"en": "sky", "fr": "ciel"}},
    }

    def fake_props_for(handle, category, guid, owner_guid=""):
        return props[(handle, guid)]

    monkeypatch.setattr(merge_preview, "props_for", fake_props_for)
    plan = NS(
        overwrites=(PlannedOverwrite(
            category=GrammarCategory.SENSE, source_guid="g1",
            target_guid="g1", summary="sky", owner_guid="e1"),),
        context=NS(source_handle="src", target_handle="tgt"),
        selection=NS(ws_mapping_choices=()),
        ws_mapping=None,
    )
    lines = preview.render_overwrite_deletions(plan)
    assert any("Blank" in line and "Gloss[fr]" in line for line in lines)
    assert preview.count_overwrite_deletions(plan) == 1
    # Merge-mode overwrites never blank and render nothing.
    import dataclasses
    plan.overwrites = (dataclasses.replace(
        plan.overwrites[0], write_mode="merge"),)
    assert preview.render_overwrite_deletions(plan) == ()
