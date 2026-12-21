"""Issue #436: ReversalForm failures must reach exec_skips without drop collector."""
from __future__ import annotations

import builtins
from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


def _fake_entry(ms):
    return SimpleNamespace(ReversalForm=ms)


def test_reversal_form_emits_drop_when_collector_wired(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)
    dropped: list = []
    ms = SimpleNamespace()

    class _Target:
        def WSHandle(self, ws_id):  # noqa: N802
            return None

    class _Ts:
        @staticmethod
        def MakeString(text, handle):  # noqa: N802
            return text

    import sys
    fake_mod = SimpleNamespace(TsStringUtils=_Ts)
    sys.modules["SIL.LCModel.Core.Text"] = fake_mod

    reversals._set_reversal_form_alt(
        _fake_entry(ms), _Target(), "en", "lemma", dropped, "entry-guid-1")

    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ReversalForm"
    assert "absent in target" in rec.reason


def test_reversal_form_appends_skip_when_only_exec_skips_wired(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)

    real_import = builtins.__import__

    def _blocking_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "SIL.LCModel.Core.Text":
            raise ImportError("SIL assemblies not loaded")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _blocking_import)

    exec_skips: list = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    ms = SimpleNamespace()

    reversals._set_reversal_form_alt(
        _fake_entry(ms), SimpleNamespace(), "fr", "mot",
        None, "bbbbbbbb-1111-2222-3333-444444444444", ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ENTRY
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "ReversalForm fr" in sk.detail
    assert "ImportError" in sk.detail


def test_reversal_form_prefers_context_dropped_over_exec_skips(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)
    ctx_dropped: list = []
    exec_skips: list = []
    ctx = SimpleNamespace(_dropped=ctx_dropped, _exec_skips=exec_skips)
    ms = SimpleNamespace()

    class _Target:
        def WSHandle(self, ws_id):  # noqa: N802
            return None

    class _Ts:
        @staticmethod
        def MakeString(text, handle):  # noqa: N802
            return text

    import sys
    sys.modules["SIL.LCModel.Core.Text"] = SimpleNamespace(TsStringUtils=_Ts)

    reversals._set_reversal_form_alt(
        _fake_entry(ms), _Target(), "en", "x", None, "guid-a", ctx)

    assert len(ctx_dropped) == 1
    assert len(exec_skips) == 0


def test_reversal_form_noops_without_any_collector(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)

    real_import = builtins.__import__

    def _blocking_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "SIL.LCModel.Core.Text":
            raise ImportError("no sil")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _blocking_import)

    ms = SimpleNamespace()
    reversals._set_reversal_form_alt(
        _fake_entry(ms), SimpleNamespace(), "en", "x", None, "guid-b", None)