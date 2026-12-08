"""Issue #117: stem / affix picks narrow STEMS / AFFIXES, and Preview says so.

Issue #288: the picks live only in ``leaf_item_picks``.
"""
from types import SimpleNamespace as NS

from gramtrans.Lib import categories as C
from gramtrans.Lib.models import GrammarCategory, Selection
from gramtrans.Lib.preview import lexicon_pick_notes


def _entry(guid, affix):
    return NS(guid=guid, LexemeFormOA=NS(MorphTypeRA=NS(IsAffixType=affix)))


def _ctx(entries):
    return NS(source_handle=NS(LangProject=NS(LexDbOA=NS(EntriesOC=entries))))


ENTRIES = [_entry("s1", False), _entry("s2", False), _entry("a1", True), _entry("a2", True)]


def _guids(res):
    return sorted(e.guid for e in res)


def test_stem_picks_narrow_stems():
    sel = Selection(categories={GrammarCategory.STEMS: True},
                    leaf_item_picks={GrammarCategory.STEMS: frozenset({"S1"})})
    assert _guids(C.stems_enumerate_source(_ctx(ENTRIES), sel)) == ["s1"]


def test_affix_picks_narrow_affixes():
    sel = Selection(categories={GrammarCategory.AFFIXES: True},
                    leaf_item_picks={GrammarCategory.AFFIXES: frozenset({"a2"})})
    assert _guids(C.affixes_enumerate_source(_ctx(ENTRIES), sel)) == ["a2"]


def test_no_picks_transfers_all():
    sel = Selection(categories={GrammarCategory.STEMS: True, GrammarCategory.AFFIXES: True})
    assert _guids(C.stems_enumerate_source(_ctx(ENTRIES), sel)) == ["s1", "s2"]
    assert _guids(C.affixes_enumerate_source(_ctx(ENTRIES), sel)) == ["a1", "a2"]


def test_present_empty_picks_transfer_none():
    # Issue #288: key present but empty means "none", not "all".
    sel = Selection(categories={GrammarCategory.STEMS: True},
                    leaf_item_picks={GrammarCategory.STEMS: frozenset()})
    assert _guids(C.stems_enumerate_source(_ctx(ENTRIES), sel)) == []


def test_notes_distinguish_empty_from_set():
    empty = Selection(categories={GrammarCategory.STEMS: True})
    (n,) = lexicon_pick_notes(empty)
    assert "no stem picks set" in n and "every stem" in n
    one = Selection(categories={GrammarCategory.STEMS: True},
                    leaf_item_picks={GrammarCategory.STEMS: frozenset({"s1"})})
    (n,) = lexicon_pick_notes(one)
    assert "only the 1 picked stem entry" in n
    assert lexicon_pick_notes(Selection(categories={})) == ()
