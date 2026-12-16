"""Issues #313/#318: what the owned walk does when flexicon would reject an
example's translations.

Since flexicon #985/#986, `ExampleOperations.ApplySyncableProperties` raises
`FP_ParameterError` before writing ANYTHING when a translation's type is not in
the target, or its GUID is taken by another object. The walk must not lose the
example text over a missing type, and must never let the error escape.
"""
from __future__ import annotations

import pytest
from test_owned_object_walk import (
    _FakeContext,
    _FakeExample,
    _FakePossibility,
    _FakeProject,
    _FakeSourceSense,
    _FakeSyncOps,
    _FakeTargetList,
    _FakeTranslation,
    _NewSense,
)

from gramtrans.Lib import owned

KNOWN = "d7f7164a-e8cf-11d3-9764-00c04f186933"
SUBTYPE = "d7f7164b-e8cf-11d3-9764-00c04f186933"
MISSING = "99999999-0000-0000-0000-000000000009"


class FakeParameterError(Exception):
    """Stands in for flexicon's FP_ParameterError (an Exception subclass)."""


class _ExampleOps(_FakeSyncOps):
    """flexicon's post-#985 contract: check every row, then write."""

    def __init__(self, known=(), taken=()):
        super().__init__()
        self.known, self.taken = set(known), set(taken)

    def GetSyncableProperties(self, ex):
        return {"Example": ex.Guid, "TranslationsOC": [
            {"Guid": t.Guid, "Translation": {"en": "text"},
             "TypeRA": t.TypeRA.Guid if t.TypeRA is not None else None}
            for t in ex.TranslationsOC]}

    def _write_translations_to_example(self, obj, props):
        """Mirror flexicon writing ``TranslationsOC`` onto the target example."""
        if not hasattr(obj, "TranslationsOC"):
            return
        coll = obj.TranslationsOC
        coll.Clear()
        for row in props.get("TranslationsOC") or []:
            type_ra = (
                _FakePossibility(row["TypeRA"])
                if row.get("TypeRA") is not None else None
            )
            text = (row.get("Translation") or {}).get("en", "")
            tr = _FakeTranslation(row["Guid"], text=text, type_ra=type_ra)
            if hasattr(coll, "Add"):
                coll.Add(tr)
            else:
                coll.append(tr)

    def ApplySyncableProperties(self, obj, props, ws_map=None):
        for row in props["TranslationsOC"]:
            if row["TypeRA"] and row["TypeRA"] not in self.known:
                raise FakeParameterError("type not in project")
            if row["Guid"] in self.taken:
                raise FakeParameterError("GUID already used")
        super().ApplySyncableProperties(obj, props, ws_map)
        self._write_translations_to_example(obj, props)


def _setup(examples, taken=()):
    parent = _FakePossibility(KNOWN, name="Free translation")
    parent.SubPossibilitiesOS = [_FakePossibility(SUBTYPE, name="Nested")]
    target = _FakeProject(translation_tags=_FakeTargetList([parent]))
    target.Examples = _ExampleOps(known=(KNOWN, SUBTYPE), taken=taken)
    source = _FakeProject()
    source.Examples = _ExampleOps()
    return (_FakeSourceSense("sense", examples=examples), target,
            _FakeContext(source, target))


def _walk(examples, taken=()):
    src, target, ctx = _setup(examples, taken)
    new_sense, dropped = _NewSense(), []
    owned.walk_owned_children(src, new_sense, ctx, "tag", {}, dropped)
    applied = {ex.Guid: props for ex, props, _ws in target.Examples.apply_calls}
    return applied, new_sense, dropped


def _tr(guid, type_guid, name="Custom"):
    return _FakeTranslation(
        guid, type_ra=_FakePossibility(type_guid, name=name) if type_guid else None)


def test_missing_type_keeps_the_text_untyped_and_reports_the_type():
    ex = _FakeExample("ex", translations=(_tr("t1", MISSING), _tr("t2", KNOWN)))
    applied, _sense, dropped = _walk([ex])

    assert [(r["Guid"], r["TypeRA"], r["Translation"])
            for r in applied["ex"]["TranslationsOC"]] == [
        ("t1", None, {"en": "text"}), ("t2", KNOWN, {"en": "text"})]
    assert [(d.owner_kind, d.owner_guid, d.field_name, d.item_guid, d.item_name)
            for d in dropped] == [
        ("CmTranslation", "t1", "TypeRA", MISSING, "Custom")]


@pytest.mark.parametrize("type_guid", [None, KNOWN, SUBTYPE, KNOWN.upper()])
def test_untyped_and_resolvable_types_are_left_alone(type_guid):
    ex = _FakeExample("ex", translations=(_tr("t1", type_guid),))
    src, target, ctx = _setup([ex])
    target.Examples.known.add(type_guid)
    dropped = []
    owned.walk_owned_children(src, _NewSense(), ctx, "tag", {}, dropped)
    (_obj, props, _ws), = target.Examples.apply_calls
    assert props["TranslationsOC"][0]["TypeRA"] == type_guid
    assert dropped == []


def test_any_other_rejection_is_reported_and_the_walk_continues():
    bad = _FakeExample("bad", translations=(_tr("taken", KNOWN),))
    good = _FakeExample("good", translations=(_tr("free", KNOWN),))
    applied, new_sense, dropped = _walk([bad, good], taken=("taken",))

    assert list(applied) == ["good"]
    assert [e.Guid for e in new_sense.ExamplesOS] == ["bad", "good"]
    assert [(d.field_name, d.item_guid, d.reason) for d in dropped] == [
        ("ExamplesOS", "bad", "child content not copied: GUID already used")]


def test_preview_reports_the_same_lost_type_as_move():
    ex = _FakeExample("ex", translations=(_tr("t1", MISSING), _tr("t2", KNOWN)))
    _applied, _sense, moved = _walk([ex])
    src, target, ctx = _setup([ex])
    previewed = []
    owned.plan_owned_object_decisions(src, ctx, {}, previewed)
    assert previewed == moved != []
    assert target.Examples.apply_calls == []
