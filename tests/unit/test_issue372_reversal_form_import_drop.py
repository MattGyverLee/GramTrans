"""Issue #372: .NET ReversalForm path must report TsStringUtils ImportError."""

import builtins
from types import SimpleNamespace

from gramtrans.Lib import reversals


def test_dotnet_path_import_error_is_reported(monkeypatch):
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)

    real_import = builtins.__import__

    def _blocking_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "SIL.LCModel.Core.Text":
            raise ImportError("SIL assemblies not loaded")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _blocking_import)

    class _Ms:
        def set_String(self, *args, **kwargs):  # noqa: N802
            raise AssertionError("must not write when import failed")

    entry = SimpleNamespace(ReversalForm=_Ms())
    dropped: list = []
    reversals._set_reversal_form_alt(
        entry,
        SimpleNamespace(WSHandle=lambda _ws: object()),
        "en",
        "lemma",
        dropped=dropped,
        entry_guid="entry-guid-372",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "ReversalForm"
    assert dropped[0].owner_guid == "entry-guid-372"
    assert dropped[0].item_name == "en"
    assert "ReversalForm write failed: ImportError" in dropped[0].reason


def test_dotnet_path_success_when_import_works(monkeypatch):
    """Regression: fake TsStringUtils module still writes when import succeeds."""
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda obj: True)

    import sys
    import types

    fake_text = types.ModuleType("SIL.LCModel.Core.Text")

    class _Ts:
        @staticmethod
        def MakeString(text, ws):  # noqa: N802
            return ("ts", text, ws)

    fake_text.TsStringUtils = _Ts
    monkeypatch.setitem(sys.modules, "SIL.LCModel.Core.Text", fake_text)

    handle = object()

    class _Target:
        def WSHandle(self, ws_id):  # noqa: N802
            assert ws_id == "fr"
            return handle

    class _Ms:
        def __init__(self):
            self.calls = []

        def set_String(self, ws, ts):  # noqa: N802
            self.calls.append((ws, ts))

        def get_String(self, ws):  # noqa: N802 -- R6 read-back
            for w, ts in reversed(self.calls):
                if w == ws:
                    return SimpleNamespace(Text=ts[1])
            return None

    ms = _Ms()
    entry = SimpleNamespace(ReversalForm=ms)
    dropped: list = []
    reversals._set_reversal_form_alt(
        entry, _Target(), "fr", "mot", dropped=dropped, entry_guid="e",
    )
    assert ms.calls == [(handle, ("ts", "mot", handle))]
    assert dropped == []