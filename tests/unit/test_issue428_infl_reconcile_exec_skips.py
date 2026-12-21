"""Issue #428: deferred infl-pair reconcile reaches exec_skips when dropped unwired."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, RunContext, SkipReason


def _ctx(*, dropped, exec_skips, deferred_pairs, links=None, with_plan=True):
    ctx = RunContext(
        source_handle=object(),
        source_project_name="S",
        source_project_path="/s",
        target_handle=object(),
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20260101-000000",
        started_at="2026-01-01T00:00:00",
    )
    if with_plan:
        plan = SimpleNamespace(
            actions=(),
            feature_category_links=links if links is not None else {},
            context=ctx,
        )
        object.__setattr__(ctx, "_run_plan", plan)
    object.__setattr__(ctx, "_deferred_infl_pairs", list(deferred_pairs))
    object.__setattr__(ctx, "_infl_pairs_settled", set())
    if dropped is not None:
        object.__setattr__(ctx, "_dropped", dropped)
    if exec_skips is not None:
        object.__setattr__(ctx, "_exec_skips", exec_skips)
    return ctx


def test_reconcile_with_exec_skips_only_reports_absent_from_link_map():
    ctx = _ctx(
        dropped=None,
        exec_skips=[],
        deferred_pairs=[("pos-1", "feat-1")],
        links={},
    )
    added = categories._reconcile_deferred_infl_pairs(ctx)
    assert len(added) == 1
    assert added[0].item_guid == "feat-1"
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category is GrammarCategory.POS_INFLECTABLE_FEATS
    assert skip.source_guid == "pos-1"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "feat-1" in skip.detail


def test_reconcile_exec_skips_is_idempotent_via_settled():
    ctx = _ctx(
        dropped=None,
        exec_skips=[],
        deferred_pairs=[("pos-1", "feat-1")],
        links={},
    )
    categories._reconcile_deferred_infl_pairs(ctx)
    categories._reconcile_deferred_infl_pairs(ctx)
    assert len(ctx._exec_skips) == 1


def test_reconcile_without_any_collector_is_noop():
    ctx = _ctx(
        dropped=None,
        exec_skips=None,
        deferred_pairs=[("pos-1", "feat-1")],
    )
    assert categories._reconcile_deferred_infl_pairs(ctx) == []