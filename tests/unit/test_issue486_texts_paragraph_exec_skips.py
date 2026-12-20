"""Issue #486: paragraph/segment structural create drops must not vanish without a sink."""

from types import SimpleNamespace

import pytest

from gramtrans.Lib import texts
from gramtrans.Lib.models import (
    GrammarCategory,
    ParagraphPlan,
    SegmentPlan,
    SkipReason,
    TextTransferPlan,
)


class _ParaOpsRaise:
    def GetAll(self, text):
        return []

    def Create(self, *args, **kwargs):
        raise RuntimeError("boom")


class _ParaOpsOk:
    def __init__(self, para):
        self._para = para

    def GetAll(self, text):
        return []

    def Create(self, *args, **kwargs):
        return self._para


class _SegOpsAppendFails:
    def GetAll(self, para):
        return []

    def AppendSentence(self, *args, **kwargs):
        return None


def _noop(*args, **kwargs):
    return None


def _plan_with_one_segment():
    return TextTransferPlan(
        source_guid="text-g",
        title="Demo",
        paragraphs=(
            ParagraphPlan(
                source_guid="para-g",
                baseline={1: "hello"},
                segments=(
                    SegmentPlan(source_guid="seg-g", baseline={1: "hello"}),
                ),
            ),
        ),
    )


def _call_apply_paragraphs(para_ops, seg_ops, *, dropped, ctx):
    plan = _plan_with_one_segment()
    target_text = object()
    return texts._apply_paragraphs(
        plan,
        target=object(),
        target_text=target_text,
        para_ops=para_ops,
        seg_ops=seg_ops,
        ctx=ctx,
        tag="gramtrans",
        ws_map={1: 1},
        tgt_id2h={1: 1},
        default_vern_handle=1,
        _wordforms=SimpleNamespace(
            apply_analyses=_noop,
            apply_alignment=_noop,
        ),
        apply_residue=_noop,
        resolver_cache={},
        source=None,
        dropped=dropped,
    )


def test_paragraph_create_exception_uses_exec_skips_when_no_collector():
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    already, created = _call_apply_paragraphs(
        _ParaOpsRaise(), _SegOpsAppendFails(), dropped=None, ctx=ctx)

    assert already is False
    assert created == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "para-g"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "StTxtPara.Create" in sk.detail
    assert "paragraph create failed" in sk.detail


def test_append_sentence_failure_uses_exec_skips_when_no_collector(monkeypatch):
    monkeypatch.setattr(texts, "_rebuild_segments_with_source_guids", lambda *a, **k: None)
    monkeypatch.setattr(texts, "_log_segment_guid_loss", _noop)
    monkeypatch.setattr(texts, "_write_segment_fields", _noop)
    monkeypatch.setattr(texts, "_apply_segment_notes", _noop)
    monkeypatch.setattr(texts, "_apply_segment_tags", _noop)

    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    para = object()

    already, created = _call_apply_paragraphs(
        _ParaOpsOk(para), _SegOpsAppendFails(), dropped=None, ctx=ctx)

    assert already is False
    assert created == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-g"
    assert "Segment.AppendSentence" in sk.detail
    assert "segment slot could not be created" in sk.detail


def test_paragraph_failure_still_uses_dropped_collector_when_present():
    dropped = []

    _call_apply_paragraphs(_ParaOpsRaise(), _SegOpsAppendFails(), dropped=dropped, ctx=SimpleNamespace())

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "StTxtPara"
    assert dropped[0].field_name == "Create"