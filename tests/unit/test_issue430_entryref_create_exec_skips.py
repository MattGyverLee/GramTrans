"""Issue #430: C1 degraded LexEntryRef create reaches exec_skips without drop collector."""
from __future__ import annotations

import sys

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason

from _fakes_entryref import (
    FakeRefSeq as _FakeRefSeq,
    make_ctx,
    ref_record as _ref_record,
)


class _FakeTargetEntry:
    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.EntryRefsOS = _FakeRefSeq()


class _FakeTarget:
    def __init__(self, entries: dict) -> None:
        self._entries = entries

    def GetFactory(self, _iface):
        raise ImportError("no factory")


def _resolve_target_by_guid(target, guid, expected_class=None):
    del expected_class
    return target._entries.get(str(guid).lower()) or target._entries.get(guid)


def _ctx(*, dropped, exec_skips, bindings):
    ctx = make_ctx()
    plan = type("P", (), {"entryref_create_bindings": bindings, "identity_remap": {}})()
    object.__setattr__(ctx, "_run_plan", plan)
    if dropped is not None:
        object.__setattr__(ctx, "_dropped", dropped)
    if exec_skips is not None:
        object.__setattr__(ctx, "_exec_skips", exec_skips)
    return ctx


def test_entryref_create_degraded_factory_appends_skip_when_only_exec_skips_wired(
    monkeypatch,
):
    monkeypatch.setattr(categories, "_resolve_target_by_guid", _resolve_target_by_guid)
    sys.modules.pop("SIL.LCModel", None)
    entry = _FakeTargetEntry("entry-1")
    target = _FakeTarget({"entry-1": entry})
    exec_skips = []
    ctx = _ctx(
        dropped=None,
        exec_skips=exec_skips,
        bindings={"entry-1": [_ref_record("ref-1", ref_type=0)]},
    )

    skips = categories._run_entryref_create_pass(ctx, target, tag=None)

    assert skips == []
    assert len(entry.EntryRefsOS) == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category == GrammarCategory.STEMS
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "EntryRefsOS" in sk.detail


def test_entryref_create_degraded_factory_noops_without_collector_or_exec_skips(
    monkeypatch,
):
    monkeypatch.setattr(categories, "_resolve_target_by_guid", _resolve_target_by_guid)
    sys.modules.pop("SIL.LCModel", None)
    entry = _FakeTargetEntry("entry-1")
    target = _FakeTarget({"entry-1": entry})
    ctx = _ctx(
        dropped=None,
        exec_skips=None,
        bindings={"entry-1": [_ref_record("ref-1", ref_type=0)]},
    )

    categories._run_entryref_create_pass(ctx, target, tag=None)

    assert len(entry.EntryRefsOS) == 0