"""Issue #537: ReversalForm ImportError must reach exec_skips without drop collector."""
from __future__ import annotations

import builtins
from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import GrammarCategory, SkipReason


def _fake_entry(ms):
    return SimpleNamespace(ReversalForm=ms)


def test_reversal_form_import_error_appends_skip_when_only_exec_skips_wired(monkeypatch):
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
    assert "ReversalForm" in sk.detail
    assert "ImportError" in sk.detail


def test_reversal_form_import_error_still_appends_drop_when_collector_wired(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)

    real_import = builtins.__import__

    def _blocking_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "SIL.LCModel.Core.Text":
            raise ImportError("blocked")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _blocking_import)

    dropped: list = []
    ms = SimpleNamespace()
    reversals._set_reversal_form_alt(
        _fake_entry(ms), SimpleNamespace(), "en", "x", dropped, "guid-1")

    assert len(dropped) == 1
    assert dropped[0].field_name == "ReversalForm"
    assert "ImportError" in dropped[0].reason