"""Non-``_safe`` failure reporting: transfer / conflict / references.

Principle: a failure that never reaches ``dropped`` / ``exec_skips`` (or a
returned ``Skip``) is a bug -- a log/report-sink line alone reads as success
in the Move report. These host-free tests drive the failure sites with
duck-typed fakes and assert each one lands on a sink exactly once.
"""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import conflict, references, transfer
from gramtrans.Lib.models import (
    GrammarCategory,
    PlannedOverwrite,
    ReferenceAction,
    ReferenceCardinality,
    ReferenceDecision,
    ReferenceFieldSpec,
)

GUID = "aaaaaaaa-1111-2222-3333-444444444444"
GUID2 = "bbbbbbbb-1111-2222-3333-444444444444"


class _Sink:
    def __init__(self):
        self.info, self.warnings = [], []

    def Info(self, msg):  # noqa: N802 -- mirrors report sink
        self.info.append(msg)

    def Warning(self, msg):  # noqa: N802
        self.warnings.append(msg)


def _tag():
    return SimpleNamespace(
        run_id="r", serialize=lambda: "t",
        with_snapshot=lambda props: SimpleNamespace(run_id="r"))


def _overwrite(category=GrammarCategory.GRAM_CATEGORIES, write_mode="merge"):
    return PlannedOverwrite(
        category=category, source_guid=GUID, target_guid=GUID,
        summary="item", write_mode=write_mode)


# ---------------------------------------------------------------------------
# conflict.apply_update_semantic
# ---------------------------------------------------------------------------

class _Ops:
    def __init__(self, store=None, fail_fields=(), skip_fields=(),
                 readback_raises=False):
        self.store = dict(store or {})
        self.fail_fields = set(fail_fields)
        self.skip_fields = set(skip_fields)
        self.readback_raises = readback_raises

    def ApplySyncableProperties(self, obj, props, ws_map=None):  # noqa: N802
        for key, value in props.items():
            if key in self.fail_fields:
                raise TypeError(f"cannot write {key}")
            if key not in self.skip_fields:
                self.store[key] = value

    def GetSyncableProperties(self, obj):  # noqa: N802
        if self.readback_raises:
            raise RuntimeError("COM gone")
        return dict(self.store)


def test_apply_update_readback_failure_unverified_not_counted_and_dropped():
    dropped = []
    ops = _Ops({"Name": {"en": "old"}}, readback_raises=True)
    n = conflict.apply_update_semantic(
        {"Name": {"en": "new"}}, {"Name": {"en": "old"}}, ops, object(),
        dropped=dropped, owner_kind="PartOfSpeech", owner_guid=GUID,
        owner_label="Verb")
    assert n == 0  # unverified is not written
    assert len(dropped) == 1
    assert dropped[0].field_name == "Name"
    assert "unverified" in dropped[0].reason
    # De-duplicated on a repeat of the same failure.
    conflict.apply_update_semantic(
        {"Name": {"en": "new"}}, {"Name": {"en": "old"}}, ops, object(),
        dropped=dropped, owner_kind="PartOfSpeech", owner_guid=GUID,
        owner_label="Verb")
    assert len(dropped) == 1


def test_apply_update_per_field_and_partial_apply_dropped():
    dropped = []
    ops = _Ops({"Good": "old", "Bad": "old", "Skipped": "old"},
               fail_fields={"Bad"}, skip_fields={"Skipped"})
    n = conflict.apply_update_semantic(
        {"Good": "new", "Bad": "new", "Skipped": "new"},
        {"Good": "old", "Bad": "old", "Skipped": "old"},
        ops, object(), dropped=dropped, owner_kind="PartOfSpeech",
        owner_guid=GUID, owner_label="Verb")
    assert n == 1
    assert {d.field_name for d in dropped} == {"Bad", "Skipped"}


def test_apply_update_failure_routes_to_exec_skips_over_throwaway_dropped():
    skips = []
    ops = _Ops({"Name": "old"}, fail_fields={"Name"})
    conflict.apply_update_semantic(
        {"Name": "new"}, {"Name": "old"}, ops, object(),
        dropped=[], exec_skips=skips,
        category=GrammarCategory.GRAM_CATEGORIES,
        owner_kind="PartOfSpeech", owner_guid=GUID, owner_label="Verb")
    assert len(skips) == 1
    assert "Name" in skips[0].detail


# ---------------------------------------------------------------------------
# conflict.collect_overwrite_conflicts
# ---------------------------------------------------------------------------

@pytest.fixture
def _live_collect(monkeypatch):
    monkeypatch.setattr(conflict, "_is_live_project", lambda p: True)
    sil = types.ModuleType("SIL")
    lcmodel = types.ModuleType("SIL.LCModel")
    lcmodel.ICmObject = lambda obj: obj
    sil.LCModel = lcmodel
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcmodel)


def _collect_plan(category):
    return SimpleNamespace(overwrites=(PlannedOverwrite(
        category=category, source_guid=GUID, target_guid=GUID,
        summary="item"),))


def test_collect_conflicts_unwired_category_dropped(_live_collect):
    dropped = []
    source = SimpleNamespace(LexEntry=SimpleNamespace(GetAll=lambda: []))
    prompts = conflict.collect_overwrite_conflicts(
        _collect_plan(GrammarCategory.SEMANTIC_DOMAINS), source, source,
        dropped=dropped)
    assert prompts == ()
    assert len(dropped) == 1
    assert "not collected" in dropped[0].reason


def test_collect_conflicts_ops_absent_and_object_not_found(_live_collect,
                                                           monkeypatch):
    dropped = []
    source = SimpleNamespace(LexEntry=SimpleNamespace(GetAll=lambda: []))
    target = SimpleNamespace(LexEntry=None)
    conflict.collect_overwrite_conflicts(
        _collect_plan(GrammarCategory.ENTRY), source, target,
        dropped=dropped)
    assert len(dropped) == 1
    assert "ops accessor" in dropped[0].reason

    dropped2 = []
    monkeypatch.setattr(conflict, "_find_target_entry_by_guid",
                        lambda *a: None)
    conflict.collect_overwrite_conflicts(
        _collect_plan(GrammarCategory.ENTRY), source, source,
        dropped=dropped2)
    assert len(dropped2) == 1
    assert "not found" in dropped2[0].reason


def test_collect_conflicts_finder_absent(_live_collect, monkeypatch):
    monkeypatch.setattr(
        conflict, "_OW_OPS",
        {"entry": ("LexEntry", "LexEntry", "_no_such_finder")})
    dropped = []
    source = SimpleNamespace(LexEntry=SimpleNamespace(GetAll=lambda: []))
    conflict.collect_overwrite_conflicts(
        _collect_plan(GrammarCategory.ENTRY), source, source,
        dropped=dropped)
    assert len(dropped) == 1
    assert "finder" in dropped[0].reason


# ---------------------------------------------------------------------------
# references
# ---------------------------------------------------------------------------

class _AltMs:
    """Multistring fake whose middle alternative raises on read."""

    StringCount = 3

    def GetStringFromIndex(self, i):  # noqa: N802
        if i == 1:
            raise RuntimeError("alt gone")
        return (SimpleNamespace(Text=f"text{i}"), 10 + i)


def test_multistring_dict_per_alt_failure_recorded_and_later_alts_kept():
    errors = []
    out = references._multistring_dict(_AltMs(), errors=errors)
    assert out == {10: "text0", 12: "text2"}
    assert len(errors) == 1
    assert "alternative 1" in errors[0]


def test_owner_ids_failures_recorded_in_errors():
    class _Owner:
        @property
        def Name(self):  # noqa: N802
            raise RuntimeError("name gone")

        Gloss = "gloss-label"

        @property
        def Guid(self):  # noqa: N802
            raise RuntimeError("guid gone")

    errors = []
    guid, label = references._owner_ids(_Owner(), errors=errors)
    assert (guid, label) == ("", "gloss-label")
    assert any("Name" in e for e in errors)
    assert any("guid" in e for e in errors)


def _spec():
    return ReferenceFieldSpec(
        owner_class="LexSense", field_name="SenseTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: None, hierarchical=True)


def test_apply_reference_link_without_target_dropped():
    dropped = []
    decision = ReferenceDecision(
        action=ReferenceAction.LINK,
        source_item=SimpleNamespace(guid=GUID2),
        target_item=None)
    result = references.apply_reference(
        decision, SimpleNamespace(), None, _spec(), {}, _tag(),
        dropped=dropped, owner_guid=GUID, owner_label="sense")
    assert result is None
    assert len(dropped) == 1
    assert "LINK not written" in dropped[0].reason
    assert dropped[0].item_guid == GUID2


def test_apply_reference_update_partial_apply_reaches_dropped():
    # The UPDATE arm's apply_update_semantic call must thread `dropped`:
    # a silently-skipped field lands there, not only in the log.
    dropped = []
    src_item = SimpleNamespace(
        guid=GUID2,
        Name=SimpleNamespace(_data={1: "new"}),
        Abbreviation=None, Description=None)
    tgt_item = SimpleNamespace(
        guid=GUID2,
        Name=SimpleNamespace(_data={1: "old"}),
        Abbreviation=None, Description=None)
    ops = _Ops({}, skip_fields={"Name"})
    # Read-back reports the old value: the write was silently skipped.
    ops.store = {"Name": {"en": "old"}}
    ops.project = SimpleNamespace(WritingSystems=SimpleNamespace(
        GetAll=lambda: [SimpleNamespace(Id="en", Handle=1)]))
    target = SimpleNamespace(PossibilityLists=ops)
    decision = ReferenceDecision(
        action=ReferenceAction.UPDATE,
        source_item=src_item, target_item=tgt_item)
    source = SimpleNamespace(WritingSystems=SimpleNamespace(
        GetAll=lambda: [SimpleNamespace(Id="en", Handle=1)]))
    references.apply_reference(
        decision, target, None, _spec(), {}, _tag(), source=source,
        dropped=dropped, owner_guid=GUID, owner_label="sense")
    assert any(d.field_name == "Name" for d in dropped)


def test_iter_target_possibility_lists_unexpected_accessor_recorded(
        monkeypatch):
    def _boom(target):
        raise RuntimeError("inventory gone")

    spec = ReferenceFieldSpec(
        owner_class="LexSense", field_name="SenseTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=_boom, hierarchical=True)
    monkeypatch.setattr(references, "REFERENCE_FIELD_MAP", (spec,))
    errors = []
    assert list(references._iter_target_possibility_lists(
        SimpleNamespace(), errors=errors)) == []
    assert len(errors) == 1
    assert "SenseTypeRA" in errors[0]

    # Expected absent-optional shape stays quiet.
    def _absent(target):
        raise AttributeError("no such list")

    spec2 = ReferenceFieldSpec(
        owner_class="LexSense", field_name="SenseTypeRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=_absent, hierarchical=True)
    monkeypatch.setattr(references, "REFERENCE_FIELD_MAP", (spec2,))
    errors2 = []
    assert list(references._iter_target_possibility_lists(
        SimpleNamespace(), errors=errors2)) == []
    assert errors2 == []


# ---------------------------------------------------------------------------
# transfer._execute_update_semantic early failures + WS projection
# ---------------------------------------------------------------------------

def test_update_not_wired_dropped_and_skip_without_sink():
    dropped = []
    result = transfer._execute_update_semantic(
        _overwrite(GrammarCategory.VARIANT_TYPES),
        SimpleNamespace(), SimpleNamespace(), _Sink(), _tag(),
        dropped=dropped)
    assert result == []
    assert len(dropped) == 1
    assert "not wired" in dropped[0].reason

    result = transfer._execute_update_semantic(
        _overwrite(GrammarCategory.VARIANT_TYPES),
        SimpleNamespace(), SimpleNamespace(), _Sink(), _tag())
    assert len(result) == 1  # returned Skip is the sink
    assert "not wired" in result[0].detail


def test_update_ops_absent_and_object_not_found_dropped():
    dropped = []
    transfer._execute_update_semantic(
        _overwrite(), SimpleNamespace(), SimpleNamespace(), _Sink(), _tag(),
        dropped=dropped)
    assert len(dropped) == 1
    assert "ops accessor" in dropped[0].reason

    ops = SimpleNamespace(
        GetAll=lambda recursive=False: [],
        GetSyncableProperties=lambda obj: {},
        ApplySyncableProperties=lambda *a, **k: None)
    dropped2 = []
    transfer._execute_update_semantic(
        _overwrite(), SimpleNamespace(POS=ops), SimpleNamespace(POS=ops),
        _Sink(), _tag(), dropped=dropped2)
    assert len(dropped2) == 1
    assert "not found" in dropped2[0].reason


def test_to_update_target_space_dropped_ws_alt_recorded():
    dropped = []
    target = SimpleNamespace(WritingSystems=SimpleNamespace(
        GetAll=lambda: [SimpleNamespace(Id="en", Handle=1)]))
    src, _tgt = transfer._to_update_target_space(
        GrammarCategory.PHONEMES,
        {"Name": {"en": "x", "mgz-fonipa": "y"}, "Gloss": {"mgz": ""}},
        {}, {}, target, dropped=dropped, owner_guid=GUID,
        owner_label="phoneme")
    assert src["Name"] == {"en": "x"}
    # Only the non-empty dropped alt records; the empty one is no loss.
    assert len(dropped) == 1
    assert dropped[0].field_name == "Name"
    assert dropped[0].item_name == "mgz-fonipa"


# ---------------------------------------------------------------------------
# transfer gold-reserved merge
# ---------------------------------------------------------------------------

class _Ts:
    def __init__(self, text):
        self.Text = text


class _Ms:
    def __init__(self, by_handle=None, explode_write=False,
                 explode_read=False):
        self.by_handle = dict(by_handle or {})
        self.explode_write = explode_write
        self.explode_read = explode_read

    def get_String(self, handle):  # noqa: N802
        if self.explode_read:
            raise RuntimeError("read gone")
        text = self.by_handle.get(handle)
        return _Ts(text) if text is not None else None

    def set_String(self, handle, value):  # noqa: N802
        if self.explode_write:
            raise RuntimeError("write gone")
        self.by_handle[handle] = value


class _Item:
    def __init__(self, name=None, **kw):
        self.guid = GUID
        self.Name = _Ms(name, **kw)
        self.Abbreviation = _Ms()
        self.Description = _Ms()


def _project(item, ws_pairs, getall=None):
    return SimpleNamespace(
        POS=SimpleNamespace(
            GetAll=getall or (lambda recursive=False: [item])),
        WritingSystems=SimpleNamespace(GetAll=lambda: [
            SimpleNamespace(Id=i, Handle=h) for i, h in ws_pairs]),
    )


def _gold(source, target, dropped=None, **kw):
    return transfer._execute_gold_reserved_merge(
        _overwrite(), source, target, _Sink(), dropped=dropped, **kw)


def test_gold_iterator_failure_dropped_once_no_duplicate_not_found():
    def _boom(recursive=False):
        raise RuntimeError("POS gone")

    dropped = []
    src = _Item({1: "Verb"})
    _gold(_project(src, [("en", 1)], getall=_boom),
          _project(_Item(), [("en", 10)]), dropped=dropped)
    assert len(dropped) == 1
    assert "source POS iteration failed" in dropped[0].reason


def test_gold_source_and_target_not_found_dropped():
    dropped = []
    _gold(_project(_Item(), [("en", 1)],
                   getall=lambda recursive=False: []),
          _project(_Item(), [("en", 10)]), dropped=dropped)
    assert len(dropped) == 1
    assert "source object not found" in dropped[0].reason

    dropped2 = []
    _gold(_project(_Item({1: "Verb"}), [("en", 1)]),
          _project(_Item(), [("en", 10)],
                   getall=lambda recursive=False: []),
          dropped=dropped2)
    assert len(dropped2) == 1
    assert "target object not found" in dropped2[0].reason


def test_gold_unmapped_ws_text_dropped_empty_alt_not():
    dropped = []
    src = _Item({1: "Verb", 2: "Verbe"})
    tgt = _Item()
    _gold(_project(src, [("en", 1), ("fr", 2)]),
          _project(tgt, [("en", 10)]), dropped=dropped)
    assert tgt.Name.by_handle == {10: "Verb"}
    assert len(dropped) == 1
    assert dropped[0].item_name == "ws=fr"

    dropped2 = []
    src2 = _Item({1: "Verb"})
    _gold(_project(src2, [("en", 1), ("fr", 2)]),
          _project(_Item(), [("en", 10)]), dropped=dropped2)
    assert dropped2 == []  # fr alt empty: nothing lost


def test_gold_write_and_read_failures_dropped():
    dropped = []
    src = _Item({1: "Verb"})
    tgt = _Item(explode_write=True)
    _gold(_project(src, [("en", 1)]), _project(tgt, [("en", 10)]),
          dropped=dropped)
    assert len(dropped) == 1
    assert "write failed" in dropped[0].reason

    dropped2 = []
    src2 = _Item({1: "Verb"}, explode_read=True)
    _gold(_project(src2, [("en", 1)]), _project(_Item(), [("en", 10)]),
          dropped=dropped2)
    assert len(dropped2) == 1
    assert "source slot read failed" in dropped2[0].reason

    # Target read failure records, and the fill is still attempted.
    dropped3 = []
    tgt3 = _Item(explode_read=True)
    _gold(_project(_Item({1: "Verb"}), [("en", 1)]),
          _project(tgt3, [("en", 10)]), dropped=dropped3)
    assert len(dropped3) == 1
    assert "target slot read failed" in dropped3[0].reason
    assert tgt3.Name.by_handle == {10: "Verb"}


def test_gold_no_sink_returns_skips_and_exec_skips_context_wins():
    src = _Item({1: "Verb"}, explode_read=True)
    skips = _gold(_project(src, [("en", 1)]),
                  _project(_Item(), [("en", 10)]))
    assert len(skips) == 1

    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    result = _gold(_project(_Item({1: "Verb"}, explode_read=True),
                            [("en", 1)]),
                   _project(_Item(), [("en", 10)]),
                   dropped=[], context=ctx)
    assert result == []
    assert len(exec_skips) == 1


def test_gold_ws_enumeration_failure_dropped():
    dropped = []
    src = _Item({1: "Verb"})
    target = _project(_Item(), [("en", 10)])
    target.WritingSystems = SimpleNamespace(
        GetAll=lambda: (_ for _ in ()).throw(RuntimeError("ws gone")))
    _gold(_project(src, [("en", 1)]), target, dropped=dropped)
    reasons = [d.reason for d in dropped]
    assert any("target writing-system enumeration failed" in r
               for r in reasons)
    # The unmapped en alt is also a recorded loss, not a silent skip.
    assert any("no counterpart target writing system" in r for r in reasons)


# ---------------------------------------------------------------------------
# transfer enrichment helpers
# ---------------------------------------------------------------------------

def test_wire_template_slots_unreadable_sequence_dropped():
    class _Tpl:
        @property
        def PrefixSlotsRS(self):  # noqa: N802
            raise RuntimeError("seq gone")

    drops = transfer._wire_enriched_template_slots(
        _Tpl(), SimpleNamespace(), SimpleNamespace(),
        SimpleNamespace(), _Sink(), GUID)
    assert len(drops) == 1
    assert "unreadable" in drops[0].reason


def test_complete_reference_forms_source_enumeration_failure_dropped():
    plan = SimpleNamespace(
        actions=[SimpleNamespace(category=GrammarCategory.GRAM_CATEGORIES)],
        overwrites=())
    source = SimpleNamespace(POS=SimpleNamespace(
        GetAll=lambda recursive=False: (_ for _ in ()).throw(
            RuntimeError("POS gone"))))
    dropped = []
    transfer._complete_reference_form_structs(
        plan, source, SimpleNamespace(), _Sink(), dropped)
    assert len(dropped) == 1
    assert "enumeration failed" in dropped[0].reason


def test_enrich_scalar_copy_failure_in_extra_drops(monkeypatch):
    # Drive _enrich_one_collection with a created child whose scalar copy
    # raises: the child counts added, the shell loss rides the drops list.
    cats = transfer._categories_mod()
    child = SimpleNamespace(guid=GUID2, ClassName="MoInflAffixSlot")
    monkeypatch.setattr(cats, "_pos_owned_collection",
                        lambda obj, field: (field, [child]))
    monkeypatch.setattr(cats, "_match_collection_child",
                        lambda *a: None)
    monkeypatch.setattr(
        transfer, "_pos_writable_collection",
        lambda obj, field: (obj, field, []))
    monkeypatch.setattr(
        transfer, "_create_collection_child",
        lambda *a: (SimpleNamespace(guid=GUID2), None))

    def _boom(*a, **k):
        raise RuntimeError("copy gone")

    monkeypatch.setattr(cats, "_copy_multistrings_ws_mapped", _boom)
    row, drops = transfer._enrich_one_collection(
        "AffixSlotsOC", SimpleNamespace(recurse=False),
        SimpleNamespace(), SimpleNamespace(), SimpleNamespace(),
        SimpleNamespace(), _Sink(), GUID, {}, {}, {}, frozenset())
    assert row.added == 1
    assert len(drops) == 1
    assert "scalars" in drops[0].reason


def test_null_tolerant_msa_failures_dropped(monkeypatch):
    # Stub the SIL surface the null-tolerant path imports.
    sil = types.ModuleType("SIL")
    lcmodel = types.ModuleType("SIL.LCModel")
    domain = types.ModuleType("SIL.LCModel.DomainServices")

    class _Factory:
        def Create(self, entry, sgm):  # noqa: N802
            raise RuntimeError("factory gone")

    lcmodel.IMoInflAffMsaFactory = lambda raw: _Factory()
    lcmodel.IMoInflAffMsa = lambda obj: obj
    lcmodel.ILexEntry = lambda obj: obj
    lcmodel.ILexEntry.kClassId = 1
    domain.SandboxGenericMSA = SimpleNamespace
    domain.MsaType = SimpleNamespace(kInfl=1)
    sil.LCModel = lcmodel
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", lcmodel)
    monkeypatch.setitem(sys.modules, "SIL.LCModel.DomainServices", domain)

    dropped = []
    result = transfer._create_inflaff_msa_null_tolerant(
        SimpleNamespace(GetFactory=lambda iface: object()),
        SimpleNamespace(), None, [], _Sink(),
        dropped=dropped, src_guid=GUID)
    assert result is None
    assert len(dropped) == 1
    assert "MSA creation" in dropped[0].reason
