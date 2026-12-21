"""Issue #306: custom-field VALUES are transferred, counted in Preview, and
never lost in silence (spec 016 FR-008/FR-010/FR-011/SC-003/SC-004). Host-free.

The fakes reproduce the traps of a real project pair: field ids and writing-
system handles differ between source and target, and a field declared on
``MoForm`` is NOT found through a concrete allomorph class.
"""
from __future__ import annotations

import dataclasses
import itertools
import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, custom_values, merge_preview, owned
from gramtrans.Lib.models import (
    GrammarCategory, RunContext, RunMode, RunReport, Selection, WSKind, WSMapping,
    WSMappingEntry,
)
from gramtrans.Lib.preview import build_run_plan, render_preview_extra_lines
from gramtrans.Lib.report import render_text_summary
from gramtrans.Lib.transfer import execute

BOOL, INT, GENDATE, STRING, MULTI, STTEXT, REF, REFS = (
    1, 2, 8, 13, 16, 23, 24, 26)
_hvos = itertools.count(1)


class Obj:
    """Any LCM object: an HVO, a GUID, and whatever collections it owns."""

    def __init__(self, guid, class_name="", **attrs):
        self.Hvo = next(_hvos)
        self.Guid = self.guid = guid
        self.ClassName = class_name
        self.__dict__.update(attrs)


class GenDate:
    def __init__(self, text=""):
        self.text = text

    IsEmpty = property(lambda self: not self.text)

    def __eq__(self, other):
        return self.text == other.text


class Sda:
    """DomainDataByFlid over a plain dict; records every write."""

    def __init__(self, objects):
        self.values, self.writes, self.objects = {}, [], objects

    def _set(self, hvo, flid, value):
        self.writes.append((hvo, flid, value))
        self.values[hvo, flid] = value

    def get_StringProp(self, hvo, flid):
        return SimpleNamespace(Text=self.values.get((hvo, flid)))

    def get_MultiStringProp(self, hvo, flid):
        alts = list(self.values.get((hvo, flid), {}).items())
        return SimpleNamespace(
            StringCount=len(alts),
            GetStringFromIndex=lambda i, _: (
                SimpleNamespace(Text=alts[i][1]), alts[i][0]))

    def get_MultiStringAlt(self, hvo, flid, ws):
        return SimpleNamespace(Text=self.values.get((hvo, flid), {}).get(ws))

    def SetMultiStringAlt(self, hvo, flid, ws, tss):
        self._set(hvo, flid,
                  {**self.values.get((hvo, flid), {}), ws: tss.Text})

    def SetString(self, hvo, flid, tss):
        self._set(hvo, flid, tss.Text)

    def get_IntProp(self, hvo, flid):
        return self.values.get((hvo, flid), 0)

    def get_BooleanProp(self, hvo, flid):
        return self.values.get((hvo, flid), False)

    def get_GenDateProp(self, hvo, flid):
        return self.values.get((hvo, flid), GenDate())

    SetInt = SetBoolean = SetGenDate = SetObjProp = _set

    def get_ObjectProp(self, hvo, flid):
        return self.values.get((hvo, flid), 0)

    def get_VecSize(self, hvo, flid):
        return len(self.values.get((hvo, flid), []))

    def get_VecItem(self, hvo, flid, i):
        return self.values[hvo, flid][i]

    def Replace(self, hvo, flid, start, end, items, count):
        assert (start, end) == (0, self.get_VecSize(hvo, flid))
        assert len(items) == count
        self._set(hvo, flid, list(items))

    def get_ObjFromGuid(self, guid):
        return {o.Guid: h for h, o in self.objects.items()}[guid]


class _Ops:
    """Any flexicon Operations accessor without syncable properties."""

    def __init__(self, items=()):
        self.items = list(items)

    def GetAll(self):
        return list(self.items)

    def GetSyncableProperties(self, obj):
        return {}

    def ApplySyncableProperties(self, obj, props, ws_map=None, **kw):
        pass


class Project:
    """`fields`: (flid, owner_class, name, type) rows. `ws`: {id: handle} of the
    ACTIVE systems; `inactive` the ones only the factory can name."""

    def __init__(self, fields=(), ws=None, inactive=None, items=(), entries=()):
        self.fields = list(fields)
        self.ws = ws or {}
        objects = {o.Hvo: o for o in items}
        self.sda = Sda(objects)
        names = {h: i for i, h in {**self.ws, **(inactive or {})}.items()}
        self.Cache = SimpleNamespace(
            DefaultAnalWs=next(iter(self.ws.values()), 0),
            DomainDataByFlid=self.sda,
            MetaDataCacheAccessor=SimpleNamespace(
                GetFieldType=lambda flid: next(
                    f[3] for f in self.fields if f[0] == flid)),
            WritingSystemFactory=SimpleNamespace(GetStrFromWs=names.get),
            ServiceLocator=SimpleNamespace(
                ObjectRepository=SimpleNamespace(GetObject=objects.get)),
            LangProject=SimpleNamespace(LexDbOA=None))
        self.CustomFields = self
        self.WritingSystems = SimpleNamespace(GetAll=lambda: [
            SimpleNamespace(Id=i, Handle=h) for i, h in self.ws.items()])
        self.LexEntry = _Ops(entries)
        self.Senses = self.Examples = self.Allomorphs = _Ops()

    def GetAllFields(self, cls):
        return [(f, n, t, "") for f, c, n, t in self.fields if c == cls]

    def FindField(self, cls, name):
        return next((f for f, c, n, _ in self.fields
                     if (c, n) == (cls, name)), None)

    def GetValue(self, obj, name, ws=None):  # flexicon's concrete-class lookup
        flid = self.FindField(obj.ClassName, name)
        if flid is None:
            raise ValueError("Custom field %r not found for %s"
                             % (name, obj.ClassName))
        return self.sda.values.get((obj.Hvo, flid))

    def GetFactory(self, iface):
        return _Factory()

    def GetService(self, name):
        return _Factory()


class _Factory:
    def Create(self, guid=None, owner=None):
        new = Obj(str(guid), SensesOS=_Owned(), ExamplesOS=_Owned(),
                  AlternateFormsOS=_Owned(), LexemeFormOA=None)
        if isinstance(owner, Obj):
            (owner.SensesOS if _Factory.child == "sense"
             else owner.ExamplesOS).Add(new)
        _Factory.made[str(guid)] = new
        return new


class _Owned(list):
    Add = list.append


def selection(on=True, picks=None, **more):
    cats = {GrammarCategory.CUSTOM_FIELDS: on}
    cats.update(more.pop("cats", {}))
    return Selection(
        categories=cats,
        leaf_item_picks=({GrammarCategory.CUSTOM_FIELDS: frozenset(picks)}
                         if picks is not None else {}), **more)


def run(source, target, cls, src, new, ws_map=None, sel=None, **kw):
    """One fill; returns (counts, drops)."""
    filler = custom_values.build(
        source, target, sel or selection(), ws_map or {}, write=new is not None)
    dropped = []
    filler.fill(cls, src, new, dropped, owner_guid="owner", owner_label="x", **kw)
    return filler.counts(), dropped


# ---------------------------------------------------------------------------
# The value copy
# ---------------------------------------------------------------------------

def test_string_value_lands_under_the_targets_own_field_id():
    src, new = Obj("s"), Obj("s")
    source = Project([(101, "LexSense", "Target Equivalent", STRING)])
    target = Project([(101, "LexSense", "Other", STRING),
                      (202, "LexSense", "Target Equivalent", STRING)])
    source.sda.values[src.Hvo, 101] = "chien"
    (count,), dropped = run(source, target, "LexSense", src, new)
    assert target.sda.values == {(new.Hvo, 202): "chien"}
    assert (count.filled, count.dropped, dropped) == (1, 0, [])


def test_moform_field_is_filled_on_a_concrete_allomorph():
    src, new = Obj("a", "MoStemAllomorph"), Obj("a", "MoStemAllomorph")
    source = Project([(1, "MoForm", "Allomorph Comment", MULTI)], {"en": 10})
    target = Project([(2, "MoForm", "Allomorph Comment", MULTI)], {"en": 20})
    source.sda.values[src.Hvo, 1] = {10: "rare"}
    run(source, target, "MoForm", src, new)
    assert target.sda.values == {(new.Hvo, 2): {20: "rare"}}


def test_every_alternative_is_ws_mapped_and_the_unmappable_one_reported():
    src, new = Obj("s"), Obj("s")
    source = Project([(1, "LexSense", "N", MULTI)], {"en": 10, "mgz": 11},
                     inactive={"fr": 12})
    target = Project([(2, "LexSense", "N", MULTI)], {"en": 11, "etu": 10})
    source.sda.values[src.Hvo, 1] = {10: "dog", 11: "mbwa", 12: "chien"}
    (count,), dropped = run(source, target, "LexSense", src, new,
                            ws_map={"mgz": "etu"})
    # Handles 10/11 are swapped between the projects on purpose.
    assert target.sda.values == {(new.Hvo, 2): {11: "dog", 10: "mbwa"}}
    assert [d.item_name for d in dropped] == ["fr"]
    assert (count.filled, count.partial, count.dropped) == (1, 1, 0)


def test_preview_counts_a_writing_system_the_run_will_create():
    src = Obj("s")
    source = Project([(1, "LexSense", "N", MULTI)], {"mgz": 11})
    target = Project([(2, "LexSense", "N", MULTI)], {"en": 11})
    source.sda.values[src.Hvo, 1] = {11: "mbwa"}

    def preview(**kw):
        filler = custom_values.build(
            source, target, selection(), {}, write=False, **kw)
        dropped = []
        filler.fill("LexSense", src, None, dropped, "owner", "x")
        return filler.counts()[0].planned, len(dropped)
    assert preview() == (0, 1)
    assert preview(pending_ws=["mgz"]) == (1, 0)


def test_build_run_plan_passes_the_writing_systems_to_be_created(monkeypatch):
    _, source, target = _pair()
    seen = {}
    real = custom_values.build

    def spy(*a, **kw):
        seen.update(kw)
        return real(*a, **kw)
    monkeypatch.setattr(custom_values, "build", spy)
    entry = WSMappingEntry(
        source_ws_id="mgz", source_ws_kind=WSKind.VERNACULAR,
        target_ws_id="mgz", create_in_target=True)
    build_run_plan(_context(source, target), selection(),
                   WSMapping((entry,)), source, target)
    assert list(seen["pending_ws"]) == ["mgz"]


def test_formatting_lost_in_a_plain_text_field_is_reported():
    src, new = Obj("s"), Obj("s")
    source = Project([(1, "LexSense", "N", 14)], {"en": 10})
    target = Project([(2, "LexSense", "N", MULTI)], {"en": 11})
    rich = SimpleNamespace(Text="dog", RunCount=2)
    source.sda.get_MultiStringProp = lambda hvo, flid: SimpleNamespace(
        StringCount=1, GetStringFromIndex=lambda i, _: (rich, 10))
    (count,), (drop,) = run(source, target, "LexSense", src, new)
    assert target.sda.values == {(new.Hvo, 2): {11: "dog"}}
    assert drop.relocated and "formatting" in drop.reason
    assert (count.filled, count.partial) == (1, 0)


def test_an_item_of_another_list_is_not_written_into_the_field(monkeypatch):
    item, src, new = Obj("g-item"), Obj("s"), Obj("s")
    there = Obj("g-item", OwningList=Obj("LIST-A"))
    source = Project([(1, "LexSense", "One", REF)], items=[item])
    target = Project([(2, "LexSense", "One", REF)], items=[there])
    source.sda.values[src.Hvo, 1] = item.Hvo
    for root, filled in (("list-b", 0), ("list-a", 1)):
        monkeypatch.setattr(
            custom_values._cats(), "_harvest_field_shape",
            lambda project, flid, r=root: (REF, 0, r, 0))
        (count,), dropped = run(source, target, "LexSense", src, new)
        assert count.filled == filled
        assert ["different list" in d.reason for d in dropped] \
            == [True] * (1 - filled)


@pytest.mark.parametrize("kind, value", [
    (INT, 42), (BOOL, True), (GENDATE, GenDate("1999"))])
def test_scalars_use_their_own_setter(kind, value):
    src, new = Obj("e"), Obj("e")
    source = Project([(1, "LexEntry", "F", kind)])
    target = Project([(2, "LexEntry", "F", kind)])
    source.sda.values[src.Hvo, 1] = value
    (count,), dropped = run(source, target, "LexEntry", src, new)
    assert target.sda.values == {(new.Hvo, 2): value}
    assert (count.filled, dropped) == (1, [])


def test_list_items_resolve_by_guid_and_a_missing_one_is_reported():
    north, east = Obj("g-north"), Obj("g-east")
    far, t_north = Obj("g-far"), Obj("g-north")
    src, new = Obj("s"), Obj("s")
    source = Project([(1, "LexSense", "R", REFS), (3, "LexSense", "One", REF)],
                     items=[north, east])
    target = Project([(2, "LexSense", "R", REFS), (4, "LexSense", "One", REF)],
                     items=[far, t_north])
    source.sda.values[src.Hvo, 1] = [north.Hvo, east.Hvo]
    source.sda.values[src.Hvo, 3] = north.Hvo
    _, dropped = run(source, target, "LexSense", src, new)
    assert target.sda.values == {(new.Hvo, 2): [t_north.Hvo],
                                 (new.Hvo, 4): t_north.Hvo}
    assert [d.item_guid for d in dropped] == ["g-east"]


@pytest.mark.parametrize("target_fields, kind, value, why", [
    ([], STRING, "x", "does not exist"),
    ([(2, "LexEntry", "F", INT)], STRING, "x", "different type"),
    ([(2, "LexEntry", "F", STTEXT)], STTEXT, 77, "not supported"),
])
def test_what_cannot_be_written_is_a_drop_and_never_vanishes(
        target_fields, kind, value, why):
    src, new = Obj("e"), Obj("e")
    source = Project([(1, "LexEntry", "F", kind)])
    target = Project(target_fields)
    source.sda.values[src.Hvo, 1] = value
    (count,), dropped = run(source, target, "LexEntry", src, new)
    assert target.sda.writes == []
    assert (count.filled, count.dropped) == (0, 1)
    assert why in dropped[0].reason and dropped[0].owner_guid == "owner"


def test_a_raising_write_and_a_silent_no_op_write_are_both_drops(monkeypatch):
    src, new = Obj("e"), Obj("e")
    source = Project([(1, "LexEntry", "A", STRING), (3, "LexEntry", "B", INT)])
    target = Project([(2, "LexEntry", "A", STRING), (4, "LexEntry", "B", INT)])
    source.sda.values.update({(src.Hvo, 1): "x", (src.Hvo, 3): 5})

    def boom(*a):
        raise RuntimeError("locked")
    target.sda.SetString = boom
    target.sda.SetInt = lambda *a: None
    counts, dropped = run(source, target, "LexEntry", src, new)
    assert ["locked" in dropped[0].reason, "read-back" in dropped[1].reason] \
        == [True, True]
    assert [c.dropped for c in counts] == [1, 1]


def test_second_run_writes_nothing_and_empty_source_never_clears():
    src, new = Obj("s"), Obj("s")
    source = Project([(1, "LexSense", "N", MULTI), (3, "LexSense", "T", STRING)],
                     {"en": 10})
    target = Project([(2, "LexSense", "N", MULTI), (4, "LexSense", "T", STRING)],
                     {"en": 20})
    source.sda.values[src.Hvo, 1] = {10: "dog"}
    target.sda.values[new.Hvo, 4] = "keep me"
    run(source, target, "LexSense", src, new)
    assert len(target.sda.writes) == 1
    (first, _), dropped = run(source, target, "LexSense", src, new)
    assert len(target.sda.writes) == 1 and first.filled == 1 and not dropped
    assert target.sda.values[new.Hvo, 4] == "keep me"


def test_fill_gaps_merge_keeps_a_value_the_target_already_has():
    src, new = Obj("e"), Obj("e")
    source = Project([(1, "LexEntry", "F", STRING)])
    target = Project([(2, "LexEntry", "F", STRING)])
    source.sda.values[src.Hvo, 1] = "source"
    target.sda.values[new.Hvo, 2] = "target"
    run(source, target, "LexEntry", src, new, only_if_empty=True)
    assert target.sda.writes == []
    run(source, target, "LexEntry", src, new)
    assert target.sda.values[new.Hvo, 2] == "source"


def test_deselected_field_gets_no_write_and_no_drop():
    src, new = Obj("e"), Obj("e")
    fields = [(1, "LexEntry", "A", STRING), (2, "LexEntry", "B", STRING)]
    source, target = Project(fields), Project(fields)
    source.sda.values.update({(src.Hvo, 1): "a", (src.Hvo, 2): "b"})
    counts, dropped = run(source, target, "LexEntry", src, new,
                          sel=selection(picks=["cf:LexEntry:B"]))
    assert target.sda.values == {(new.Hvo, 2): "b"}
    assert [c.field_name for c in counts] == ["B"] and not dropped
    assert custom_values.build(
        source, target, selection(on=False), {}, write=True) is None


# ---------------------------------------------------------------------------
# The real Preview and Move paths
# ---------------------------------------------------------------------------

FIELDS = (("LexEntry", "E"), ("LexSense", "S"), ("LexExampleSentence", "X"),
          ("MoForm", "A"))


def _pair():
    """One entry with a sense, a sub-sense, an example and two allomorphs, each
    carrying a value. The target already has every field but `LexSense.S`."""
    example = Obj("x1", "LexExampleSentence", TranslationsOC=[])
    sub = Obj("s2", "LexSense", SensesOS=[], ExamplesOS=[], ExtendedNoteOS=[])
    sense = Obj("s1", "LexSense", SensesOS=[sub], ExamplesOS=[example],
                ExtendedNoteOS=[])
    lexeme = Obj("a1", "MoStemAllomorph")
    alt = Obj("a2", "MoAffixAllomorph")
    entry = Obj("e1", "LexEntry", SensesOS=[sense], LexemeFormOA=lexeme,
                AlternateFormsOS=[alt], PronunciationsOS=[], EtymologyOS=[],
                MorphoSyntaxAnalysesOC=[], EntryRefsOS=[])
    source = Project([(i, c, n, STRING) for i, (c, n) in enumerate(FIELDS, 1)],
                     {"en": 10}, entries=[entry])
    target = Project([(i, c, n, STRING) for i, (c, n) in enumerate(FIELDS, 51)
                      if n != "S"], {"en": 20})
    for owner, flid in ((entry, 1), (sense, 2), (sub, 2), (example, 3),
                        (lexeme, 4), (alt, 4)):
        source.sda.values[owner.Hvo, flid] = "value of " + owner.Guid
    return entry, source, target


EXPECTED = {"E": 1, "S": 2, "X": 1, "A": 2}


def _context(source, target):
    return RunContext(
        source_handle=source, source_project_name="S", source_project_path="s",
        target_handle=target, target_project_name="T", target_project_path="t",
        run_id="GT-20261215-000000", started_at="2026-12-15T00:00:00Z")


def test_preview_counts_every_owner_level_and_writes_nothing():
    entry, source, target = _pair()
    context = _context(source, target)
    filler = custom_values.build(source, target, selection(), {}, write=False)
    custom_values.attach(context, filler)
    categories._plan_entry_reference_decisions(entry, context, target)
    counts = {c.field_name: c for c in filler.counts()}
    assert {n: c.planned for n, c in counts.items()} == EXPECTED
    assert [n for n, c in counts.items() if c.is_new] == ["S"]
    assert target.sda.writes == []


@pytest.fixture
def fake_host(monkeypatch):
    """Just enough of SIL/System for `_walk_lex_entry_closure` to run."""
    lcm = types.ModuleType("SIL.LCModel")
    lcm.__getattr__ = lambda name: (lambda obj: obj)
    system = types.ModuleType("System")
    system.Guid = SimpleNamespace(Parse=str)
    sil = types.ModuleType("SIL")
    sil.LCModel = lcm
    for name, mod in (("SIL", sil), ("SIL.LCModel", lcm), ("System", system)):
        monkeypatch.setitem(sys.modules, name, mod)
    _Factory.made = {}
    _Factory.child = "sense"
    from gramtrans.Lib import residue
    monkeypatch.setattr(residue, "apply_residue", lambda *a, **k: None)
    monkeypatch.setattr(
        categories, "create_with_guid", lambda f, guid, kind: f.Create(guid))
    for name in ("_create_and_wire_sense_msa",
                 "_create_entry_owned_msas_without_sense"):
        monkeypatch.setattr(categories, name, lambda *a, **k: None)
    monkeypatch.setattr(
        owned, "_create_owned_child",
        lambda spec, src, *a, **k: _Factory().Create(src.Guid))


def test_move_fills_every_owner_level_through_the_real_entry_walk(fake_host):
    entry, source, target = _pair()
    target.fields.append((99, "LexSense", "S", STRING))  # the schema pre-pass
    context = _context(source, target)
    filler = custom_values.build(source, target, selection(), {}, write=True)
    custom_values.attach(context, filler)
    dropped = []
    categories._walk_lex_entry_closure(
        entry, context, None, GrammarCategory.STEMS, dropped=dropped)
    made = {o.Hvo: g for g, o in _Factory.made.items()}
    assert {made[h]: v for (h, _), v in target.sda.values.items()} == {
        g: "value of " + g for g in ("e1", "s1", "s2", "x1", "a1", "a2")}
    assert {c.field_name: c.filled for c in filler.counts()} == EXPECTED
    assert not [d for d in dropped if "custom field" in d.field_name]


def test_plan_and_report_carry_the_counts_end_to_end():
    """`build_run_plan` -> `execute` -> report, with a target that already holds
    everything so Move writes nothing (the idempotent re-run)."""
    _, source, target = _pair()
    target.fields.append((99, "LexSense", "S", STRING))
    sel = selection()
    plan = build_run_plan(
        _context(source, target), sel, WSMapping(()), source, target)
    assert [(c.owner_class, c.field_name) for c in plan.custom_field_fills] \
        == list(FIELDS)
    planned = dataclasses.replace(plan, custom_field_fills=tuple(
        dataclasses.replace(c, planned=3) for c in plan.custom_field_fills))
    sink = SimpleNamespace(**{n: (lambda *a: None)
                              for n in ("Info", "Warning", "Error", "Blank")})
    report = execute(planned, source, target, sink, None)
    assert [(c.planned, c.filled) for c in report.custom_field_fills] \
        == [(3, 0)] * 4
    text = "\n".join(render_text_summary(report))
    assert "LexSense.S (existing field): 0 of 3 planned value(s) filled" in text
    preview = RunReport.build_from_plan(
        planned, RunMode.PREVIEW, wall_clock_seconds=0.0)
    text = "\n".join(render_text_summary(preview))
    assert "MoForm.A (existing field): 3 value(s) to fill" in text

    # What the user actually sees: the stats panel never calls
    # `render_text_summary`, and the FlexTools module prints only extra lines.
    extra = render_preview_extra_lines(planned)
    assert "MoForm.A (existing field): 3 value(s) to fill" in "\n".join(extra)
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    from gramtrans.Lib.ui.stats_panel import StatsPanel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    assert app is not None
    panel = StatsPanel()
    panel.set_report(preview, extra)
    assert panel._extra_view.toPlainText().count("MoForm.A") == 1
    panel.set_report(report)
    assert "0 of 3 planned value(s) filled" in panel._extra_view.toPlainText()


# ---------------------------------------------------------------------------
# Merge preview pane
# ---------------------------------------------------------------------------

def test_pane_shows_moform_fields_and_every_alternative():
    allo = Obj("a", "MoStemAllomorph")
    project = Project([(1, "MoForm", "Note", MULTI), (2, "MoForm", "T", STRING)],
                      {"en": 10}, inactive={"fr": 12})
    project.sda.values.update(
        {(allo.Hvo, 1): {10: "dog", 12: "chien"}, (allo.Hvo, 2): "plain"})
    assert merge_preview._read_custom_fields(project, allo, "MoForm", "") == {
        "Note": {"en": "dog", "fr": "chien"}, "T": "plain"}
