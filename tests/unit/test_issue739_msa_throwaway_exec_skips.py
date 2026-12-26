"""Issue #739: MSA drops must reach exec_skips when closure uses throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def _fake_msa():
    return SimpleNamespace(
        guid="aaaaaaaa-1111-2222-3333-444444444444",
        ClassName="MoStemMsa",
    )


def _fake_entry():
    return SimpleNamespace(
        guid="eeeeeeee-5555-6666-7777-888888888888",
        ClassName="LexEntry",
    )


def test_report_dropped_msa_throwaway_dropped_routes_to_exec_skips():
    """Mirrors _walk_lex_entry_closure: dropped=[] but only context._exec_skips."""
    exec_skips: list = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.AFFIXES,
    )
    entry = _fake_entry()
    msa = _fake_msa()

    categories._report_dropped_msa(
        [], entry, msa, "MoStemMsa", "unit throwaway path",
        **categories._msa_skip_report_kw(ctx),
    )

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIXES
    assert sk.source_guid == entry.guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MoStemMsa" in sk.detail


def test_report_dropped_msa_wired_collector_unchanged():
    dropped: list = []
    entry = _fake_entry()
    msa = _fake_msa()
    categories._report_dropped_msa(
        dropped, entry, msa, "MoStemMsa", "unit test reason")

    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)