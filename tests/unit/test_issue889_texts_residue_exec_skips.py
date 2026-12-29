"""Issue #889 / class-wide WRITE_FAILED reporting: failures that used to die
in `_safe`/logs must reach `dropped` / `ctx._exec_skips`.

Covers the residue seam (texts/wordforms, from slice PR #890, adapted to
keep the fail-soft posture `_safe` had), the paragraph raw-create detail
threading, and the pictures sub-write sites.
"""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import pictures, residue as residue_mod, texts
from gramtrans.Lib.models import GrammarCategory, SkipReason


# ---------------------------------------------------------------- residue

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


def test_apply_residue_write_failed_sinks_to_dropped(monkeypatch):
    dropped = []
    monkeypatch.setattr(
        residue_mod, "apply_residue",
        lambda *_a, **_k: (_ for _ in ()).throw(
            RuntimeError("WRITE_FAILED: Description silent no-op")))

    texts._apply_residue_or_report(
        object(), 1, object(), "Text",
        dropped=dropped, ctx=None,
        owner_guid="t-1", owner_label="My Text",
    )

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Text"
    assert dropped[0].field_name == "Description"
    assert "WRITE_FAILED" in dropped[0].reason


def test_non_write_failed_failure_stays_fail_soft(monkeypatch):
    # Adapted from PR #890: the sites were `_safe`-wrapped (fail-soft), so a
    # non-WRITE_FAILED residue failure is logged + swallowed, never raised
    # into the walk, and not reported as a drop.
    dropped = []
    monkeypatch.setattr(
        residue_mod, "apply_residue",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("other failure")))

    texts._apply_residue_or_report(
        object(), 1, object(), "Text",
        dropped=dropped, ctx=None,
        owner_guid="t-1", owner_label="",
    )
    assert dropped == []


# -------------------------------------------------------------- paragraphs

def test_create_paragraph_threads_write_failed_detail(monkeypatch):
    # Raw path verified-fails -> detail reaches _failure_out even though the
    # whitespace fallback wrapper still lands (stripped) paragraph.
    def _raw_fail(target, target_text, content, ws_handle, guid=None,
                  *, _failure_out=None):
        _failure_out.append("WRITE_FAILED: ParagraphsOS Add silent no-op")
        return None

    monkeypatch.setattr(texts, "_raw_create_paragraph", _raw_fail)
    para_ops = SimpleNamespace(
        Create=lambda text, content, ws, guid=None: SimpleNamespace(
            Contents=content.strip()))
    failures = []
    para = texts._create_paragraph(
        para_ops, object(), object(), "ka ", 1, _failure_out=failures)
    assert para is not None and para.Contents == "ka"
    assert failures and failures[0].startswith("WRITE_FAILED:")

    # Blank path: no wrapper fallback, detail still threaded for the drop.
    failures = []
    para = texts._create_paragraph(
        para_ops, object(), object(), "", 1, _failure_out=failures)
    assert para is None
    assert failures and failures[0].startswith("WRITE_FAILED:")


# ---------------------------------------------------------------- pictures

class _Sense:
    Guid = "sense-1"
    ClassName = "LexSense"


class _Pic:
    Guid = "pic-1"
    ClassName = "CmPicture"
    Caption = None
    LayoutPos = 3


def test_layout_scalar_write_failed_reaches_dropped():
    class _Dst:
        _layout_pos = 0

        @property
        def LayoutPos(self):
            return self._layout_pos

        @LayoutPos.setter
        def LayoutPos(self, value):
            pass  # silent no-op

    dropped = []
    pictures._copy_layout_scalars(
        _Pic(), _Dst(), dropped=dropped, ctx=None, src_sense=_Sense())
    assert len(dropped) == 1
    assert dropped[0].field_name == "PicturesOS.LayoutPos"
    assert dropped[0].owner_guid == "sense-1"
    assert dropped[0].item_guid == "pic-1"
    assert "WRITE_FAILED" in dropped[0].reason


def test_pictures_os_add_write_failed_reaches_exec_skips():
    class _Coll(list):
        def Add(self, obj):
            pass  # silent no-op: never lands

    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    new_sense = SimpleNamespace(PicturesOS=_Coll())
    ok = pictures._append_owned_picture(
        new_sense, object(), dropped=None, ctx=ctx,
        src_sense=_Sense(), src_pic=_Pic())
    assert ok is False
    assert len(exec_skips) == 1
    # Pictures category convention: ctx._closure_category or STEMS.
    assert exec_skips[0].category is GrammarCategory.STEMS
    assert "WRITE_FAILED" in exec_skips[0].detail
    assert "PicturesOS.Add" in exec_skips[0].detail


def test_cmfile_internal_path_write_failed_reaches_dropped():
    class _File:
        _path = ""

        @property
        def InternalPath(self):
            return self._path

        @InternalPath.setter
        def InternalPath(self, value):
            pass  # silent no-op

    dropped = []
    pictures._set_cmfile_internal_path(
        _File(), "Pictures/dog.jpg", dropped=dropped, ctx=None,
        src_sense=_Sense(), src_pic=_Pic())
    assert len(dropped) == 1
    assert dropped[0].field_name == "PicturesOS.InternalPath"
    assert "WRITE_FAILED" in dropped[0].reason
