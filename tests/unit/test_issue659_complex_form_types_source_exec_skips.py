"""Issue #659 — missing source complex form type reaches exec_skips."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


def test_complex_form_types_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(
        categories,
        "_walk_possibilities_via_lexdb",
        lambda _source, _oa, **_k: [],
    )

    class _Proj:
        pass

    src = _Proj()
    tgt = _Proj()
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261223-205200", started_at="2026-12-23T20:52:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "cft-missing"
    action = PlannedAction(
        category=GrammarCategory.COMPLEX_FORM_TYPES,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.complex_form_types_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.COMPLEX_FORM_TYPES
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED