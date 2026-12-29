"""Issue #388: UPDATE scalar/enrichment failures must reach extra_skips without dropped."""
from __future__ import annotations

import types

from gramtrans.Lib import transfer
from gramtrans.Lib.models import GrammarCategory, PlannedOverwrite, Skip, SkipReason


def test_execute_update_semantic_scalar_failure_returns_skip_without_collector(
        monkeypatch,
):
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

    skips = transfer._execute_update_semantic(
        ow, source, target, sink, tag, dropped=None)

    assert len(skips) == 1
    assert isinstance(skips[0], Skip)
    assert skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "scalar UPDATE failed" in skips[0].detail