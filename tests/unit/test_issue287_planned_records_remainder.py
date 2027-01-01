"""Issue #287 remainder -- texts/wordforms/reversals/thesaurus/appendix
decide sites apply Preview's planned records on Move.

PR #982 wired categories/owned reference fields. The remaining sites
decided again at Move (texts genres/tags via rebind, wordform CategoryRA
via rebind, reversal PartOfSpeechRA via Move re-plan, thesaurus via
re-resolve, appendixes via fresh ownership scan). Their planners now
record flat `ReferenceDecisionRecord`s on the plan tree
(`references.planned_record_holders` indexes them in transfer.execute)
and Move applies them: refusals verbatim, LINK/UPDATE rebound by GUID,
absent target = stale-plan REPORT_DROPPED, never re-decided into CREATE.
No record keeps each site's stored-decision / fresh-decide fallback.
"""
from __future__ import annotations

import types

from gramtrans.Lib import categories, references, reversals, texts, wordforms
from gramtrans.Lib.models import (
    AnalysisPlan,
    ParagraphPlan,
    ReferenceAction,
    ReferenceDecision,
    ReferenceDecisionRecord,
    ReversalDecision,
    SegmentPlan,
    TextTransferPlan,
)

WS_EN = 100
ITEM = "11111111-1111-1111-1111-111111111111"
OWNER = "owner-guid"


class _FakeMultiString:
    def __init__(self, data=None):
        self._data = dict(data or {})

    def get_String(self, ws_handle):
        return types.SimpleNamespace(Text=self._data.get(ws_handle))


class _FakePossibility:
    def __init__(self, guid, name="", owner=None):
        self.Guid = guid
        self.guid = guid
        self.Name = _FakeMultiString({WS_EN: name} if name else {})
        self.Abbreviation = _FakeMultiString()
        self.Description = _FakeMultiString()
        self.IsProtected = False
        self.Owner = owner
        self.OwningPossibility = owner
        self.SubPossibilitiesOS = []


class _FakeList:
    def __init__(self, items=()):
        self.PossibilitiesOS = list(items)


def _record(owner_kind, owner_guid, field_name, action, **kw):
    return ReferenceDecisionRecord(
        owner_kind=owner_kind, owner_guid=owner_guid, field_name=field_name,
        action=action, item_name="Water", item_guid=ITEM, **kw)


def _ctx(*holders):
    return types.SimpleNamespace(
        _planned_reference_decisions=references.index_planned_reference_decisions(
            list(holders)))


def _holder(*records):
    return types.SimpleNamespace(reference_decisions=tuple(records))


# ---------------------------------------------------------------------------
# Plan-tree holders are indexed
# ---------------------------------------------------------------------------

def test_planned_record_holders_walk_text_and_reversal_trees():
    genre = _record("Text", "text-1", "GenresRC", ReferenceAction.CREATE)
    tag = _record("TextTag", "tag-1", "TagRA", ReferenceAction.LINK)
    cat = _record("WfiAnalysis", "an-1", "CategoryRA", ReferenceAction.LINK)
    pos = _record("ReversalIndexEntry", "rev-1", "PartOfSpeechRA",
                  ReferenceAction.CREATE)
    sub_pos = _record("ReversalIndexEntry", "rev-2", "PartOfSpeechRA",
                      ReferenceAction.LINK)
    plan = types.SimpleNamespace(
        actions=(), overwrites=(),
        text_plans=(TextTransferPlan(
            source_guid="text-1", reference_decisions=(genre,),
            paragraphs=(ParagraphPlan(source_guid="p1", segments=(
                SegmentPlan(source_guid="s1", reference_decisions=(tag,),
                            analyses=(AnalysisPlan(
                                source_guid="an-1",
                                reference_decisions=(cat,)),)),
            )),)),),
        reversal_decisions=(ReversalDecision(
            source_entry_guid="rev-1", reference_decisions=(pos,),
            sub_entry_decisions=(ReversalDecision(
                source_entry_guid="rev-2", reference_decisions=(sub_pos,)),)),),
    )
    index = references.index_planned_reference_decisions(
        references.planned_record_holders(plan))
    assert index[("text-1", "GenresRC", ITEM)] is genre
    assert index[("tag-1", "TagRA", ITEM)] is tag
    assert index[("an-1", "CategoryRA", ITEM)] is cat
    assert index[("rev-1", "PartOfSpeechRA", ITEM)] is pos
    assert index[("rev-2", "PartOfSpeechRA", ITEM)] is sub_pos


# ---------------------------------------------------------------------------
# Thesaurus dynamic resolver
# ---------------------------------------------------------------------------

def test_thesaurus_planned_refusal_stands_without_retrying_mirror(monkeypatch):
    def _boom(*a, **k):  # discovery/mirror must not even be retried
        raise AssertionError("planned refusal must short-circuit")

    monkeypatch.setattr(references, "discover_owning_possibility_list", _boom)
    ctx = _ctx(_holder(_record(
        "LexSense", OWNER, "ThesaurusItemsRC", ReferenceAction.REPORT_DROPPED,
        reason="owning CmPossibilityList has no equivalent in target")))
    dropped = []
    decision, spec = references.resolve_thesaurus_item(
        _FakePossibility(ITEM, "Water"), object(), {},
        owner_guid=OWNER, dropped=dropped, context=ctx)
    assert spec is None
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert [d.reason for d in dropped] == [
        "owning CmPossibilityList has no equivalent in target"]


def test_thesaurus_planned_link_absent_is_stale_not_create(monkeypatch):
    src_list = _FakeList()
    tgt_list = _FakeList()  # item absent at Move; fresh decide would CREATE
    monkeypatch.setattr(references, "discover_owning_possibility_list",
                        lambda item: src_list)
    monkeypatch.setattr(references, "mirror_possibility_list_to_target",
                        lambda lst, target, errors=None: tgt_list)
    ctx = _ctx(_holder(_record(
        "LexSense", OWNER, "ThesaurusItemsRC", ReferenceAction.LINK,
        planned=True)))
    dropped = []
    decision, spec = references.resolve_thesaurus_item(
        _FakePossibility(ITEM, "Water"), object(), {},
        owner_guid=OWNER, dropped=dropped, context=ctx)
    assert spec is not None
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert "stale plan" in dropped[0].reason


# ---------------------------------------------------------------------------
# AppendixesRC link-by-GUID
# ---------------------------------------------------------------------------

class _FakeColl:
    def __init__(self):
        self._items = []

    def Add(self, item):
        self._items.append(item)

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)


def _appendix_setup(target_appendixes):
    src_ap = types.SimpleNamespace(Guid=ITEM, guid=ITEM)
    sense = types.SimpleNamespace(
        Guid=OWNER, guid=OWNER, ClassName="LexSense",
        Gloss=_FakeMultiString(), AppendixesRC=[src_ap])
    new_sense = types.SimpleNamespace(AppendixesRC=_FakeColl())
    target = types.SimpleNamespace(appendixes=list(target_appendixes))
    return sense, new_sense, target


def test_appendix_planned_refusal_stands_when_appendix_appears():
    tgt_ap = types.SimpleNamespace(Guid=ITEM, guid=ITEM)
    sense, new_sense, target = _appendix_setup([tgt_ap])  # now owned
    ctx = _ctx(_holder(_record(
        "LexSense", OWNER, "AppendixesRC", ReferenceAction.REPORT_DROPPED,
        reason="no LexAppendix with this GUID (planned)")))
    dropped = []
    categories._resolve_sense_appendixes(
        sense, new_sense, target, dropped, context=ctx)
    assert list(new_sense.AppendixesRC) == []  # refusal not reopened
    assert [d.reason for d in dropped] == [
        "no LexAppendix with this GUID (planned)"]


def test_appendix_planned_link_vanished_is_stale_drop():
    sense, new_sense, target = _appendix_setup([])  # appendix vanished
    ctx = _ctx(_holder(_record(
        "LexSense", OWNER, "AppendixesRC", ReferenceAction.LINK,
        target_guid=ITEM)))
    dropped = []
    categories._resolve_sense_appendixes(
        sense, new_sense, target, dropped, context=ctx)
    assert list(new_sense.AppendixesRC) == []
    assert len(dropped) == 1 and "stale plan" in dropped[0].reason


# ---------------------------------------------------------------------------
# Texts genres/tags (stored decision + planned record)
# ---------------------------------------------------------------------------

def test_text_planned_link_absent_is_stale_not_rebound_create():
    spec = texts._genre_spec()
    src = _FakePossibility(ITEM, "Narrative")
    stored = ReferenceDecision(action=ReferenceAction.LINK, target_item=None,
                               source_item=src, planned=True)
    ctx = _ctx(_holder(_record(
        "Text", OWNER, "GenresRC", ReferenceAction.LINK, planned=True)))
    target = types.SimpleNamespace(Cache=types.SimpleNamespace(
        LangProject=types.SimpleNamespace(GenreListOA=_FakeList())))
    dropped = []
    rebound = texts._rebind_or_drop(
        stored, target, spec, {}, None, dropped,
        "Text", OWNER, "GenresRC", ctx=ctx)
    assert rebound.action == ReferenceAction.REPORT_DROPPED
    assert "stale plan" in dropped[0].reason


def test_text_no_record_keeps_stored_decision_rebind():
    spec = texts._genre_spec()
    src = _FakePossibility(ITEM, "Narrative")
    tgt = _FakePossibility(ITEM, "Narrative")
    stored = ReferenceDecision(action=ReferenceAction.LINK, target_item=tgt,
                               source_item=src)
    dropped = []
    rebound = texts._rebind_or_drop(
        stored, object(), spec, {}, None, dropped,
        "Text", OWNER, "GenresRC", ctx=types.SimpleNamespace())
    assert rebound is stored and dropped == []


# ---------------------------------------------------------------------------
# Wordform CategoryRA
# ---------------------------------------------------------------------------

class _FakeWaOps:
    def __init__(self):
        self.set_calls = []

    def SetCategory(self, analysis_obj, category):
        self.set_calls.append(category)


def _wordform_target(pos_items=()):
    return types.SimpleNamespace(Cache=types.SimpleNamespace(
        LangProject=types.SimpleNamespace(
            PartsOfSpeechOA=_FakeList(pos_items))))


def test_wordform_planned_link_absent_is_stale_and_unset():
    src = _FakePossibility(ITEM, "Noun")
    plan = AnalysisPlan(
        source_guid=OWNER,
        category_decision=ReferenceDecision(
            action=ReferenceAction.LINK, target_item=None,
            source_item=src, planned=True))
    ctx = _ctx(_holder(_record(
        "WfiAnalysis", OWNER, "CategoryRA", ReferenceAction.LINK,
        planned=True)))
    wa = _FakeWaOps()
    dropped = []
    wordforms._apply_category(
        plan, _wordform_target(), object(), wa, {}, "tag", {}, dropped,
        ctx=ctx)
    assert wa.set_calls == []
    assert len(dropped) == 1 and "stale plan" in dropped[0].reason


def test_wordform_planned_link_rebinds_created_pos_by_guid():
    src = _FakePossibility(ITEM, "Noun")
    created = _FakePossibility(ITEM, "Noun")
    plan = AnalysisPlan(
        source_guid=OWNER,
        category_decision=ReferenceDecision(
            action=ReferenceAction.LINK, target_item=None,
            source_item=src, planned=True))
    ctx = _ctx(_holder(_record(
        "WfiAnalysis", OWNER, "CategoryRA", ReferenceAction.LINK,
        planned=True)))
    wa = _FakeWaOps()
    dropped = []
    wordforms._apply_category(
        plan, _wordform_target([created]), object(), wa, {}, "tag", {},
        dropped, ctx=ctx)
    assert wa.set_calls == [created] and dropped == []


# ---------------------------------------------------------------------------
# Reversal PartOfSpeechRA
# ---------------------------------------------------------------------------

def _reversal_entry():
    return types.SimpleNamespace(
        Guid=OWNER, guid=OWNER,
        PartOfSpeechRA=_FakePossibility(ITEM, "Noun"))


def test_reversal_planned_refusal_stands_when_list_appears():
    index = types.SimpleNamespace(PartsOfSpeechOA=_FakeList())
    ctx = _ctx(_holder(_record(
        "ReversalIndexEntry", OWNER, "PartOfSpeechRA",
        ReferenceAction.REPORT_DROPPED,
        reason="target reversal category list absent")))
    dropped = []
    decision = reversals._decide_reversal_category(
        _reversal_entry(), OWNER, index, {}, {}, dropped, ctx)
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert [d.reason for d in dropped] == [
        "target reversal category list absent"]


def test_reversal_planned_link_absent_is_stale_not_create():
    index = types.SimpleNamespace(PartsOfSpeechOA=_FakeList())
    ctx = _ctx(_holder(_record(
        "ReversalIndexEntry", OWNER, "PartOfSpeechRA",
        ReferenceAction.LINK, planned=True)))
    dropped = []
    decision = reversals._decide_reversal_category(
        _reversal_entry(), OWNER, index, {}, {}, dropped, ctx)
    assert decision.action == ReferenceAction.REPORT_DROPPED
    assert "stale plan" in dropped[0].reason


def test_reversal_planned_create_still_creates():
    index = types.SimpleNamespace(PartsOfSpeechOA=_FakeList())
    ctx = _ctx(_holder(_record(
        "ReversalIndexEntry", OWNER, "PartOfSpeechRA",
        ReferenceAction.CREATE)))
    dropped = []
    decision = reversals._decide_reversal_category(
        _reversal_entry(), OWNER, index, {}, {}, dropped, ctx)
    assert decision.action == ReferenceAction.CREATE and dropped == []
