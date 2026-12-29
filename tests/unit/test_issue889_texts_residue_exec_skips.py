"""Issue #889: TEXTS apply_residue WRITE_FAILED must reach exec_skips."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from gramtrans.Lib import residue as residue_mod
from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason


def test_apply_residue_write_failed_sinks_to_exec_skips(monkeypatch):
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    def _boom(*_a, **_k):
        raise RuntimeError("WRITE_FAILED: Description.set_String silent no-op")

    monkeypatch.setattr(residue_mod, "apply_residue", _boom)

    texts._apply_residue_or_report(
        object(), 1, object(), "WfiAnalysis",
        dropped=None, ctx=ctx,
        owner_guid="an-1", owner_label="demo",
    )

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "an-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail


def test_non_write_failed_runtime_error_propagates(monkeypatch):
    monkeypatch.setattr(
        residue_mod, "apply_residue",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("other failure")))

    with pytest.raises(RuntimeError, match="other failure"):
        texts._apply_residue_or_report(
            object(), 1, object(), "Text",
            dropped=[], ctx=None,
            owner_guid="t-1", owner_label="",
        )