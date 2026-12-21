"""Issue #402: MSA drop reporting must reach exec_skips without drop collector."""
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


def test_report_dropped_msa_emits_drop_when_collector_wired():
    dropped: list = []
    entry = _fake_entry()
    msa = _fake_msa()
    categories._report_dropped_msa(
        dropped, entry, msa, "MoStemMsa", "unit test reason")

    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "MorphoSyntaxAnalysesOC"
    assert rec.item_name == "MoStemMsa"
    assert "unit test reason" in rec.reason


def test_report_dropped_msa_appends_skip_when_only_exec_skips_wired():
    exec_skips: list = []
    entry = _fake_entry()
    msa = _fake_msa()

    categories._report_dropped_msa(
        None, entry, msa, "MoStemMsa", "POS missing in target",
        exec_skips=exec_skips,
        category=GrammarCategory.AFFIXES,
    )

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIXES
    assert sk.source_guid == entry.guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "MoStemMsa" in sk.detail
    assert "POS missing in target" in sk.detail


def test_report_dropped_msa_noops_without_collector_or_exec_skips():
    entry = _fake_entry()
    msa = _fake_msa()
    categories._report_dropped_msa(
        None, entry, msa, "MoStemMsa", "silent path")