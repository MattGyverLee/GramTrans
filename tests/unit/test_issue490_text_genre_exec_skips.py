"""Issue #490: text genre apply/Add drops must not vanish without a drop collector."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import (
    GrammarCategory,
    ReferenceAction,
    ReferenceDecision,
    SkipReason,
    TextTransferPlan,
)


class _NoAdd:
    def __iter__(self):
        return iter(())

    def Add(self, item):
        raise RuntimeError("GenresRC.Add blocked")


def _genre_decision(src_guid="g-1"):
    return ReferenceDecision(
        action=ReferenceAction.CREATE,
        source_item=SimpleNamespace(Name="Genre", Guid=src_guid),
        target_item=object(),
    )


def test_genresrc_add_failure_uses_exec_skips_when_no_collector(monkeypatch):
    """Inner _drop from GenresRC.Add must land on ctx._exec_skips."""

    def _apply_reference(*args, **kwargs):
        return object()

    monkeypatch.setattr(texts._references, "apply_reference", _apply_reference)
    monkeypatch.setattr(texts._references, "rebind_planned_link", lambda *a, **k: a[0])

    target_text = SimpleNamespace(GenresRC=_NoAdd())
    plan = TextTransferPlan(
        source_guid="text-g",
        title="T",
        genre_decisions=(_genre_decision(),),
    )
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._apply_genres(
        plan, object(), target_text, {}, None, None, None, dropped=None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "text-g"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "Text.GenresRC" in sk.detail
    assert "GenresRC" in sk.detail