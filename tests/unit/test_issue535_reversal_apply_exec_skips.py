"""Issue #535 — reversal Move apply losses must reach exec_skips without dropped."""

from __future__ import annotations

import sys
import types
from unittest import mock

from gramtrans.Lib import reversals
from gramtrans.Lib.models import GrammarCategory, ReversalDecision, SkipReason


class _Ctx:
    def __init__(self):
        self._exec_skips = []


def _entry_decision(*, guid="e1", ws="en", text="lemma", index_ref=object()):
    return ReversalDecision(
        source_entry_guid=guid,
        target_index_ref=index_ref,
        target_ws_id=ws,
        pos_decision=None,
        reversal_form_alts={ws: text},
    )


def test_ensure_target_index_create_failure_reports_exec_skip():
    class _ReversalIndexes:
        def Create(self, ws_id, name):  # noqa: N802
            raise RuntimeError("index create failed")

    class _Target:
        ReversalIndexes = _ReversalIndexes()

    decision = _entry_decision(guid="idx-fail", index_ref=None)
    ctx = _Ctx()
    assert reversals._ensure_target_index(
        decision, _Target(), None, {}, None, ctx) is None
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.category == GrammarCategory.ENTRY
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ReversalIndex.WritingSystem" in sk.detail
    assert "index create failed" in sk.detail


def test_top_level_create_failure_reports_exec_skip():
    class _Entries:
        def Create(self, index, text, sense):  # noqa: N802
            raise RuntimeError("entry create failed")

    class _Target:
        ReversalEntries = _Entries()

    ctx = _Ctx()
    result = reversals._create_top_level_entry(
        _Target(), object(), "en", "lemma", None,
        _entry_decision(guid="top-create-fail"), None, ctx)
    assert result is None
    assert len(ctx._exec_skips) == 1
    assert "create failed" in ctx._exec_skips[0].detail


def test_sub_entry_create_failure_reports_exec_skip(monkeypatch):
    class _Subentries:
        def __iter__(self):
            return iter([])

        def Add(self, _entry):  # noqa: N802
            return None

    class _Parent:
        SubentriesOS = _Subentries()

    class _Target:
        pass

    def _boom_factory(target, name):
        raise RuntimeError("factory missing")

    monkeypatch.setattr(reversals.owned, "_get_owned_factory", _boom_factory)

    ctx = _Ctx()
    reversals._create_sub_entry(
        _Target(), _Parent(), "en", "sub-lemma", None,
        _entry_decision(guid="sub-create-fail"), None, ctx)

    assert len(ctx._exec_skips) == 1
    assert "SubentriesOS" in ctx._exec_skips[0].detail
    assert "factory missing" in ctx._exec_skips[0].detail


def test_set_reversal_form_alt_handle_miss_reports_exec_skip(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)

    fake_text = types.ModuleType("SIL.LCModel.Core.Text")

    class _Ts:
        @staticmethod
        def MakeString(text, ws):  # noqa: N802
            raise AssertionError("must not be reached with a null handle")

    fake_text.TsStringUtils = _Ts
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Text", fake_text)

    class _Target:
        def WSHandle(self, ws_id):  # noqa: N802
            return None

    class _Ms:
        def set_String(self, *a):  # noqa: N802
            raise AssertionError("must not be written")

    class _NewEntry:
        ReversalForm = _Ms()

    ctx = _Ctx()
    reversals._set_reversal_form_alt(
        _NewEntry(), _Target(), "zz-absent", "x", None, "e-form-alt", ctx)
    assert len(ctx._exec_skips) == 1
    assert "ReversalForm" in ctx._exec_skips[0].detail
    assert "zz-absent" in ctx._exec_skips[0].detail or "absent" in ctx._exec_skips[0].detail


def test_apply_reversals_entry_failure_reports_exec_skip(monkeypatch):
    def _raise(*_a, **_k):
        raise ValueError("apply blew up")

    monkeypatch.setattr(reversals, "_apply_one_entry", _raise)

    ctx = _Ctx()
    reversals.apply_reversals(
        [_entry_decision(guid="apply-fail")],
        target=object(),
        ctx=ctx,
        tag=None,
        resolver_cache={},
        dropped=None,
    )

    assert len(ctx._exec_skips) == 1
    assert ctx._exec_skips[0].source_guid == "apply-fail"
    assert "reversal entry apply failed" in ctx._exec_skips[0].detail
    assert "apply blew up" in ctx._exec_skips[0].detail