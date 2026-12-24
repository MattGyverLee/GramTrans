"""Issue #667: rule-shell _create_with_guid failure reaches exec_skips."""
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
    ClassName = "PhSegmentRule"


def test_create_with_guid_failure_sinks_to_exec_skips(monkeypatch):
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
        run_id="GT-667",
        started_at="2026-12-24T00:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    rule_guid = "rule-create-fail-667"
    create_msg = (
        "Factory IPhSegmentRuleFactory Create(Guid) failed for GUID "
        f"{rule_guid}: duplicate guid"
    )

    monkeypatch.setattr(categories, "_guid_str_from", lambda _r: rule_guid)
    monkeypatch.setattr(categories, "_shared_unwrap", lambda r: r)
    monkeypatch.setattr(
        categories, "_phon_rule_guid_preflight",
        lambda *_a: [],
    )

    def _raise_create(*_a, **_k):
        raise RuntimeError(create_msg)

    monkeypatch.setattr(categories, "_create_with_guid", _raise_create)

    def _must_not_apply(*_a, **_k):
        pytest.fail("_phon_rule_apply_body must not run when create failed")

    monkeypatch.setattr(categories, "_phon_rule_apply_body", _must_not_apply)

    lcm_mock = MagicMock()
    lcm_mock.ICmObject.return_value = SimpleNamespace(ClassName="PhSegmentRule")

    action = PlannedAction(
        category=GrammarCategory.PHONOLOGICAL_RULES,
        source_guid=rule_guid,
        intended_target_guid=rule_guid,
        summary="segment rule",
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
    assert create_msg in skip.detail