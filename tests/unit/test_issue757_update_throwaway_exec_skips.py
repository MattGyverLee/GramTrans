"""Issue #757: UPDATE scalar failures must reach exec_skips with throwaway dropped=[]."""

from __future__ import annotations

import types

from gramtrans.Lib import transfer
from gramtrans.Lib.models import GrammarCategory, PlannedOverwrite, SkipReason


def test_scalar_update_failure_appends_exec_skip_with_throwaway_dropped(monkeypatch):
    monkeypatch.setattr(transfer, "_phoneme_env_field_diff_enabled", lambda: True)
    monkeypatch.setattr(transfer, "apply_residue", lambda *a, **k: None)
    monkeypatch.setattr(transfer, "restore_residue_history", lambda *a, **k: None)

    class _Obj:
        def __init__(self, guid):
            self.Guid = guid
            self.ClassName = "PhPhoneme"

    class _Ops:
        def GetAll(self):
            return [_Obj("src"), _Obj("tgt")]

        def GetSyncableProperties(self, obj):
            # Source and target must DIVERGE, else disposition is SKIP and
            # the raising apply below is never reached (the pre-fix fakes
            # passed only because the sink's missing `Info` raised instead).
            return {"Name": {"en": "b" if obj.Guid == "src" else "a"}}

    def _boom(*_a, **_k):
        raise RuntimeError("scalar write failed")

    monkeypatch.setattr(transfer, "apply_update_semantic", _boom)

    source = types.SimpleNamespace(Phonemes=_Ops())
    target = types.SimpleNamespace(
        Phonemes=_Ops(),
        Cache=types.SimpleNamespace(DefaultAnalWs=1),
        WritingSystems=types.SimpleNamespace(
            GetAll=lambda: [types.SimpleNamespace(Id="en")]),
    )
    sink = types.SimpleNamespace(
        Info=lambda m: None,
        warnings=[],
        Warning=lambda m: sink.warnings.append(m),
    )
    tag = types.SimpleNamespace(with_snapshot=lambda p: tag, serialize=lambda: "t")
    ow = PlannedOverwrite(
        category=GrammarCategory.PHONEMES,
        source_guid="src",
        target_guid="tgt",
        summary="/a/",
        write_mode="merge",
    )
    exec_skips: list = []
    ctx = types.SimpleNamespace(_exec_skips=exec_skips)
    throwaway: list = []

    returned = transfer._execute_update_semantic(
        ow, source, target, sink, tag, dropped=throwaway, context=ctx)

    assert throwaway == []
    assert returned == []
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "scalar UPDATE failed" in sk.detail