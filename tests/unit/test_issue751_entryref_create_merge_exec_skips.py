"""Issue #751 -- Move C1 entryref create pass must surface value-merge losses
on ``context._exec_skips`` when ``context._dropped`` is absent."""
from __future__ import annotations

import sys

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason

from _fakes_entryref import FakeRefSeq, ctx_create_and_wire, ref_record


class _RefNoSummary:
    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.HideMinorEntry = 0


class _Entry:
    def __init__(self, guid: str, refs) -> None:
        self.guid = guid
        self.EntryRefsOS = refs


class _FakeTarget:
    def __init__(self, entries: dict) -> None:
        self._entries = entries

    def get_object_by_guid(self, guid):
        return self._entries.get(str(guid).lower()) or self._entries.get(guid)


def _resolve_target_by_guid(target, guid, expected_class=None):
    del expected_class
    return target._entries.get(str(guid).lower()) or target._entries.get(guid)


def test_entryref_create_pass_inv1_merge_reaches_exec_skips_without_dropped(
    monkeypatch,
):
    monkeypatch.setattr(categories, "_resolve_target_by_guid", _resolve_target_by_guid)
    sys.modules.pop("SIL.LCModel", None)

    ref = _RefNoSummary("ref-1")
    entry = _Entry("entry-1", FakeRefSeq([ref]))
    target = _FakeTarget({"entry-1": entry})
    rec = ref_record("ref-1", summary={"en": "text"})
    ctx = ctx_create_and_wire({"entry-1": [rec]}, dropped=[])
    object.__setattr__(ctx, "_dropped", None)
    object.__setattr__(ctx, "_ws_map", None)
    object.__setattr__(ctx, "_closure_category", GrammarCategory.STEMS)
    exec_skips = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    skips = categories._run_entryref_create_pass(ctx, target, tag=None)

    assert skips == []
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert skip.category == GrammarCategory.STEMS
    assert "Summary" in skip.detail
    assert "unavailable" in skip.detail.lower()