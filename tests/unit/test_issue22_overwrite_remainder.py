"""Issue #22 remainder -- true Overwrite shapes held by the #983 slice.

Bool/int explicit-default resets, reference-collection member removal
beyond the resolver subset (FR-007 keep_fields preserved), template
slot-sequence reconciliation, and custom-field blanking. Preview Blank
rows are the same decisions Move applies; Merge never blanks;
operator-SKIPped writing systems are preserved; re-runs are idempotent.
"""
from types import SimpleNamespace as NS

from gramtrans.Lib import custom_values
from gramtrans.Lib.conflict import (
    MergeWriteMode,
    apply_overwrite_deletions,
    compute_overwrite_deletions,
    decide_merge_write,
    overwrite_collection_props,
)
from gramtrans.Lib.models import GrammarCategory, Selection


def _rows(src, tgt, **kw):
    return [(d.field, d.kind, d.member_guid, d.source_value)
            for d in compute_overwrite_deletions(src, tgt, **kw)]


# -- 1. bool/int scalars ----------------------------------------------------

def test_bool_int_explicit_default_resets_absent_never_blanks():
    src = {"IsAbstract": False, "HomographNumber": 0, "Disabled": None}
    tgt = {"IsAbstract": True, "HomographNumber": 3, "Disabled": True,
           "AbsentBool": True, "AbsentInt": 2}
    assert _rows(src, tgt) == [
        ("Disabled", "reset", "", False),
        ("HomographNumber", "reset", "", 0),
        ("IsAbstract", "reset", "", False),
    ]
    # Non-default source values are writes, not deletions.
    assert _rows({"IsAbstract": True, "HomographNumber": 2},
                 {"IsAbstract": False, "HomographNumber": 3}) == []


def test_bool_int_reset_applied_verified_and_idempotent():
    obj = NS(IsAbstract=True, HomographNumber=3)
    deletions = compute_overwrite_deletions(
        {"IsAbstract": False, "HomographNumber": 0},
        {"IsAbstract": True, "HomographNumber": 3})
    dropped = []
    assert apply_overwrite_deletions(
        obj, deletions, NS(), dropped=dropped) == (2, 0)
    assert (obj.IsAbstract, obj.HomographNumber) == (False, 0)
    # Re-applying the same decision is a no-op success; recomputing on
    # the cleared state decides nothing.
    assert apply_overwrite_deletions(
        obj, deletions, NS(), dropped=dropped) == (2, 0)
    assert compute_overwrite_deletions(
        {"IsAbstract": False, "HomographNumber": 0},
        {"IsAbstract": False, "HomographNumber": 0}) == ()
    assert dropped == []


def test_bool_int_reset_failure_recorded():
    class _Stubborn:
        IsAbstract = True

        def __setattr__(self, name, value):
            pass  # silent no-op setter

    dropped = []
    deletions = compute_overwrite_deletions(
        {"IsAbstract": False}, {"IsAbstract": True})
    assert apply_overwrite_deletions(
        _Stubborn(), deletions, NS(), dropped=dropped) == (0, 1)
    assert "IsAbstract" in dropped[0].reason


def test_merge_never_blanks_any_remainder_shape():
    src = {"IsAbstract": False, "HomographNumber": 0,
           "UsageTypesRC": [], "Gloss": {"en": "sky"}}
    tgt = {"IsAbstract": True, "HomographNumber": 3,
           "UsageTypesRC": ["g1"], "Gloss": {"en": "sky", "fr": "ciel"}}
    for mode in (MergeWriteMode.UPDATE, MergeWriteMode.FILL_GAPS,
                 MergeWriteMode.LINK):
        assert decide_merge_write(src, tgt, mode).deletions == ()
    assert decide_merge_write(
        src, tgt, MergeWriteMode.OVERWRITE).deletions


# -- 2. reference collections beyond the resolver ---------------------------

def test_rc_target_only_members_removed_explicit_empty_clears():
    assert _rows({"UsageTypesRC": ["g1"]},
                 {"UsageTypesRC": ["g1", "g2"]}) == [
        ("UsageTypesRC", "member", "g2", None)]
    assert _rows({"UsageTypesRC": []},
                 {"UsageTypesRC": ["g1", "g2"]}) == [
        ("UsageTypesRC", "member", "g1", None),
        ("UsageTypesRC", "member", "g2", None)]
    # Absent source key never blanks; owning collections never decided.
    assert _rows({}, {"UsageTypesRC": ["g1"]}) == []
    assert _rows({"SensesOS": []}, {"SensesOS": ["g1"]}) == []


def test_rc_resolver_routed_fields_stay_fr007():
    src = {"DoNotPublishInRC": [], "UsageTypesRC": []}
    tgt = {"DoNotPublishInRC": ["g1"], "UsageTypesRC": ["g2"]}
    assert _rows(src, tgt, keep_fields={"DoNotPublishInRC"}) == [
        ("UsageTypesRC", "member", "g2", None)]


class _Coll(list):
    def Remove(self, member):
        list.remove(self, member)


def _member(guid):
    return NS(Guid=guid)


def test_rc_member_removal_applied_verified_idempotent():
    keep, gone = _member("g1"), _member("g2")
    obj = NS(UsageTypesRC=_Coll([keep, gone]))
    deletions = compute_overwrite_deletions(
        {"UsageTypesRC": ["g1"]}, {"UsageTypesRC": ["g1", "g2"]})
    dropped = []
    assert apply_overwrite_deletions(
        obj, deletions, NS(), dropped=dropped) == (1, 0)
    assert list(obj.UsageTypesRC) == [keep]
    assert apply_overwrite_deletions(
        obj, deletions, NS(), dropped=dropped) == (1, 0)
    assert dropped == []


def test_rc_member_removal_failure_recorded():
    class _Refusing(_Coll):
        def Remove(self, member):
            raise RuntimeError("no")

    obj = NS(UsageTypesRC=_Refusing([_member("g2")]))
    deletions = compute_overwrite_deletions(
        {"UsageTypesRC": []}, {"UsageTypesRC": ["g2"]})
    dropped = []
    assert apply_overwrite_deletions(
        obj, deletions, NS(), dropped=dropped) == (0, 1)
    assert len(obj.UsageTypesRC) == 1
    assert "UsageTypesRC" in dropped[0].reason


def test_sense_collection_props_beyond_resolver_subset():
    src = NS(UsageTypesRC=[_member("g1")], SemanticDomainsRC=[],
             DoNotPublishInRC=[])
    tgt = NS(UsageTypesRC=[_member("g1"), _member("g2")],
             SemanticDomainsRC=[_member("g3")],
             DoNotPublishInRC=[_member("g4")])
    src_props, tgt_props, errors = overwrite_collection_props(
        src, tgt, "sense")
    # Fields absent on both sides are not applicable, not errors.
    assert errors == ()
    rows = _rows(src_props, tgt_props,
                 keep_fields={"DoNotPublishInRC"})
    assert rows == [("SemanticDomainsRC", "member", "g3", None),
                    ("UsageTypesRC", "member", "g2", None)]


def test_unreadable_collection_reported_not_decided():
    src = NS(UsageTypesRC=[NS()])  # member with no GUID
    tgt = NS(UsageTypesRC=[_member("g1")])
    src_props, tgt_props, errors = overwrite_collection_props(
        src, tgt, "sense")
    assert src_props == tgt_props == {}
    assert errors and errors[0][0] == "UsageTypesRC"


# -- 4. template slot reconciliation ----------------------------------------

def test_template_slot_sequences_reconciled_reference_only():
    slot_a, slot_b = _member("slot-a"), _member("slot-b")
    src = NS(PrefixSlotsRS=[slot_a], SuffixSlotsRS=[])
    tgt = NS(PrefixSlotsRS=_Coll([slot_a, slot_b]),
             SuffixSlotsRS=_Coll([slot_b]))
    src_props, tgt_props, errors = overwrite_collection_props(
        src, tgt, "affix_templates")
    assert errors == ()
    deletions = compute_overwrite_deletions(src_props, tgt_props)
    assert [(d.field, d.member_guid) for d in deletions] == [
        ("PrefixSlotsRS", "slot-b"), ("SuffixSlotsRS", "slot-b")]
    dropped = []
    assert apply_overwrite_deletions(
        tgt, deletions, NS(), dropped=dropped) == (2, 0)
    assert list(tgt.PrefixSlotsRS) == [slot_a]
    assert list(tgt.SuffixSlotsRS) == []
    # The slot object itself is untouched (still owned by its POS).
    assert slot_b.Guid == "slot-b"
    # Idempotent re-run decides nothing.
    src_props, tgt_props, _ = overwrite_collection_props(
        src, tgt, "affix_templates")
    assert compute_overwrite_deletions(src_props, tgt_props) == ()


# -- 3. custom fields ---------------------------------------------------------

BOOL, INT, STRING, MULTI, REF, REFS = 1, 2, 13, 16, 24, 26


class _Sda:
    def __init__(self, objects):
        self.values, self.objects = {}, objects

    def get_StringProp(self, hvo, flid):
        return NS(Text=self.values.get((hvo, flid)))

    def get_MultiStringProp(self, hvo, flid):
        alts = list(self.values.get((hvo, flid), {}).items())
        return NS(StringCount=len(alts),
                  GetStringFromIndex=lambda i, _: (
                      NS(Text=alts[i][1]), alts[i][0]))

    def get_MultiStringAlt(self, hvo, flid, ws):
        return NS(Text=self.values.get((hvo, flid), {}).get(ws))

    def SetMultiStringAlt(self, hvo, flid, ws, tss):
        text = tss.Text if hasattr(tss, "Text") else tss
        alts = dict(self.values.get((hvo, flid), {}))
        if text:
            alts[ws] = text
        else:
            alts.pop(ws, None)
        self.values[hvo, flid] = alts

    def SetString(self, hvo, flid, tss):
        self.values[hvo, flid] = tss.Text if hasattr(tss, "Text") else tss

    def get_IntProp(self, hvo, flid):
        return self.values.get((hvo, flid), 0)

    def get_BooleanProp(self, hvo, flid):
        return self.values.get((hvo, flid), False)

    def _set(self, hvo, flid, value):
        self.values[hvo, flid] = value

    SetInt = SetBoolean = SetObjProp = _set

    def get_ObjectProp(self, hvo, flid):
        return self.values.get((hvo, flid), 0)

    def get_VecSize(self, hvo, flid):
        return len(self.values.get((hvo, flid), []))

    def get_VecItem(self, hvo, flid, i):
        return self.values[hvo, flid][i]

    def Replace(self, hvo, flid, start, end, items, count):
        self.values[hvo, flid] = list(items)

    def get_ObjFromGuid(self, guid):
        return {o.Guid: h for h, o in self.objects.items()}[guid]


class _Project:
    """fields: (flid, owner, name, type); ws {id: handle}."""

    def __init__(self, fields, ws=None, items=()):
        self.fields, self.ws = fields, ws or {}
        objects = {o.Hvo: o for o in items}
        self.sda = _Sda(objects)
        names = {h: i for i, h in self.ws.items()}
        self.Cache = NS(
            DefaultAnalWs=next(iter(self.ws.values()), 0),
            DomainDataByFlid=self.sda,
            MetaDataCacheAccessor=NS(GetFieldType=lambda flid: next(
                f[3] for f in self.fields if f[0] == flid)),
            WritingSystemFactory=NS(GetStrFromWs=names.get),
            ServiceLocator=NS(ObjectRepository=NS(
                GetObject=objects.get)),
            LangProject=NS(LexDbOA=None))
        self.CustomFields = self
        self.WritingSystems = NS(GetAll=lambda: [
            NS(Id=i, Handle=h) for i, h in self.ws.items()])

    def GetAllFields(self, cls):
        return [(f, n, t, "") for f, c, n, t in self.fields if c == cls]

    def FindField(self, cls, name):
        return next((f for f, c, n, _ in self.fields
                     if (c, n) == (cls, name)), None)


_hvo = [100]


def _obj(guid):
    _hvo[0] += 1
    return NS(Hvo=_hvo[0], Guid=guid, ClassName="LexSense")


def _filler(source, target, write=True, ws_map=None):
    selection = Selection(
        categories={GrammarCategory.CUSTOM_FIELDS: True})
    return custom_values.build(
        source, target, selection, ws_map or {}, write=write)


def _custom_pair():
    fields_src = [(1, "LexSense", "Note", MULTI),
                  (2, "LexSense", "Flag", BOOL),
                  (3, "LexSense", "Count", INT),
                  (4, "LexSense", "Label", STRING)]
    fields_tgt = [(11, "LexSense", "Note", MULTI),
                  (12, "LexSense", "Flag", BOOL),
                  (13, "LexSense", "Count", INT),
                  (14, "LexSense", "Label", STRING)]
    source = _Project(fields_src, {"en": 10, "fr": 11})
    target = _Project(fields_tgt, {"en": 20, "fr": 21})
    src, tgt = _obj("s1"), _obj("s1")
    source.sda.values[src.Hvo, 1] = {10: "dog"}
    target.sda.values[tgt.Hvo, 11] = {20: "dog", 21: "chien"}
    target.sda.values[tgt.Hvo, 12] = True
    target.sda.values[tgt.Hvo, 13] = 7
    target.sda.values[tgt.Hvo, 14] = "old"
    return source, target, src, tgt


def test_custom_blanking_plan_is_preview_rows_and_move_clears():
    source, target, src, tgt = _custom_pair()
    preview = _filler(source, target, write=False)
    rows = preview.overwrite_plan("LexSense", src, tgt)
    assert [(r.field, r.ws_id) for r in rows] == [
        ("custom field LexSense.Note", "fr"),
        ("custom field LexSense.Flag", None),
        ("custom field LexSense.Count", None),
        ("custom field LexSense.Label", None),
    ]
    assert preview.snapshot("LexSense", tgt)[
        "CustomField.LexSense.Note"] == {"en": "dog", "fr": "chien"}

    filler = _filler(source, target)
    dropped = []
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                overwrite=True)
    assert dropped == []
    assert target.sda.values[tgt.Hvo, 11] == {20: "dog"}
    assert target.sda.values[tgt.Hvo, 12] is False
    assert target.sda.values[tgt.Hvo, 13] == 0
    assert not target.sda.values[tgt.Hvo, 14]
    # Idempotent: a second overwrite decides and drops nothing.
    assert filler.overwrite_plan("LexSense", src, tgt) == ()
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                overwrite=True)
    assert dropped == []


def test_custom_merge_and_skipped_ws_never_blank():
    source, target, src, tgt = _custom_pair()
    filler = _filler(source, target)
    dropped = []
    # Merge (fill-gaps) leaves every target value.
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                only_if_empty=True)
    assert target.sda.values[tgt.Hvo, 11] == {20: "dog", 21: "chien"}
    assert target.sda.values[tgt.Hvo, 12] is True
    # Operator-SKIPped fr alternative is preserved under Overwrite.
    rows = filler.overwrite_plan("LexSense", src, tgt, skipped_ws={"fr"})
    assert all(r.ws_id != "fr" for r in rows)
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                overwrite=True, skipped_ws={"fr"})
    assert target.sda.values[tgt.Hvo, 11] == {20: "dog", 21: "chien"}


def test_custom_ref_members_target_only_removed_empty_clears():
    item_a, item_b = _obj("item-a"), _obj("item-b")
    tgt_a, tgt_b = _obj("item-a"), _obj("item-b")
    source = _Project([(1, "LexSense", "Tags", REFS)],
                      items=[item_a, item_b])
    target = _Project([(2, "LexSense", "Tags", REFS)],
                      items=[tgt_a, tgt_b])
    src, tgt = _obj("s1"), _obj("s1")
    source.sda.values[src.Hvo, 1] = [item_a.Hvo]
    target.sda.values[tgt.Hvo, 2] = [tgt_a.Hvo, tgt_b.Hvo]
    filler = _filler(source, target)
    rows = filler.overwrite_plan("LexSense", src, tgt)
    assert [(r.field, r.target_value) for r in rows] == [
        ("custom field LexSense.Tags", "item-b")]
    dropped = []
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                overwrite=True)
    assert target.sda.values[tgt.Hvo, 2] == [tgt_a.Hvo]
    assert dropped == []
    # Explicit empty source clears the rest.
    source.sda.values[src.Hvo, 1] = []
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                overwrite=True)
    assert target.sda.values[tgt.Hvo, 2] == []
    assert dropped == []


def test_custom_blanking_failure_recorded_not_silent():
    source, target, src, tgt = _custom_pair()

    def _refuse(hvo, flid, value):
        raise RuntimeError("read-only")

    target.sda.SetBoolean = _refuse
    filler = _filler(source, target)
    dropped = []
    filler.fill("LexSense", src, tgt, dropped, owner_guid="s1",
                overwrite=True)
    assert any("Flag" in d.field_name
               and "overwrite blanking not applied" in d.reason
               for d in dropped)
    assert target.sda.values[tgt.Hvo, 12] is True


# -- Preview rows -------------------------------------------------------------

def test_preview_blank_rows_cover_remainder_shapes(monkeypatch):
    from gramtrans.Lib import merge_preview, preview
    from gramtrans.Lib.models import PlannedOverwrite

    src_obj = NS(UsageTypesRC=[_member("g1")])
    tgt_obj = NS(UsageTypesRC=[_member("g1"), _member("g2")])
    props = {
        ("src", "g1"): {"IsAbstract": False, "Gloss": {"en": "sky"}},
        ("tgt", "g1"): {"IsAbstract": True,
                        "Gloss": {"en": "sky", "fr": "ciel"}},
    }
    monkeypatch.setattr(
        merge_preview, "props_for",
        lambda handle, category, guid, owner_guid="": props[(handle, guid)])
    monkeypatch.setattr(
        merge_preview, "object_for",
        lambda handle, category, guid, owner_guid="":
        src_obj if handle == "src" else tgt_obj)
    plan = NS(
        overwrites=(PlannedOverwrite(
            category=GrammarCategory.SENSE, source_guid="g1",
            target_guid="g1", summary="sky", owner_guid="e1"),),
        context=NS(source_handle="src", target_handle="tgt"),
        selection=NS(ws_mapping_choices=()),
        ws_mapping=None,
    )
    lines = preview.render_overwrite_deletions(plan)
    blank = [line for line in lines if "Blank" in line]
    assert any("IsAbstract" in line for line in blank)
    assert any("UsageTypesRC" in line and "g2" in line for line in blank)
    assert any("Gloss[fr]" in line for line in blank)
    assert preview.count_overwrite_deletions(plan) == len(blank) == 3
