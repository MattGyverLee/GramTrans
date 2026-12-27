"""Issue #665: ADD-path GUID preflight refusal reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _SrcRule:
    ClassName = "PhRegularRule"


def test_add_preflight_collision_sinks_to_exec_skips(monkeypatch):
    exec_skips: list = []
    ctx = RunContext(
        source_handle=SimpleNamespace(
            PhonRules=SimpleNamespace(GetAll=lambda: [_SrcRule()]),
        ),
        source_project_name="Src",
        source_project_path="/s",
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(
                LangProject=SimpleNamespace(
                    PhonologicalDataOA=SimpleNamespace(PhonRulesOS=[]),
                ),
            ),
        ),
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-665",
        started_at="2026-12-23T00:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    rule_guid = "rule-preflight-collision"
    problems = ["GUID ctx-1 (PhSimpleContextNC) cannot be reused"]

    monkeypatch.setattr(categories, "_guid_str_from", lambda _r: rule_guid)
    monkeypatch.setattr(categories, "_shared_unwrap", lambda r: r)
    monkeypatch.setattr(
        categories, "_phon_rule_guid_preflight",
        lambda *_a: problems,
    )

    def _must_not_create(*_a, **_k):
        pytest.fail("_create_with_guid must not run when preflight refuses")

    monkeypatch.setattr(categories, "_create_with_guid", _must_not_create)

    lcm_mock = MagicMock()
    lcm_mock.ICmObject.return_value = SimpleNamespace(ClassName="PhRegularRule")

    action = PlannedAction(
        category=GrammarCategory.PHONOLOGICAL_RULES,
        source_guid=rule_guid,
        intended_target_guid=rule_guid,
        summary="t",
    )

    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        outcome = categories.phonological_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.source_guid == rule_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "issue #47" in skip.detail
    assert "structural_rebuild refused" in skip.detail