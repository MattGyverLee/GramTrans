"""Issue #691: stratum shell _create_with_guid failure reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


def test_create_with_guid_failure_sinks_to_exec_skips(monkeypatch):
    exec_skips: list = []
    ctx = RunContext(
        source_handle=SimpleNamespace(
            Strata=SimpleNamespace(GetAll=lambda: [object()]),
        ),
        source_project_name="Src",
        source_project_path="/s",
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(
                LangProject=SimpleNamespace(
                    MorphologicalDataOA=SimpleNamespace(StrataOS=[]),
                ),
            ),
        ),
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-691",
        started_at="2026-12-24T12:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    stratum_guid = "stratum-create-fail-691"
    create_msg = (
        "Factory IMoStratumFactory Create(Guid) failed for GUID "
        f"{stratum_guid}: duplicate guid"
    )

    monkeypatch.setattr(categories, "_guid_str_from", lambda _r: stratum_guid)

    def _raise_create(*_a, **_k):
        raise RuntimeError(create_msg)

    monkeypatch.setattr(categories, "_create_with_guid", _raise_create)

    lcm_mock = type(
        "LCM",
        (),
        {
            "IMoStratumFactory": object(),
            "IPhRegularRule": object(),
            "ICmObject": object(),
        },
    )()
    lcm_mock.SIL = lcm_mock

    action = PlannedAction(
        category=GrammarCategory.STRATA,
        source_guid=stratum_guid,
        intended_target_guid=stratum_guid,
        summary="stratum",
    )

    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        outcome = categories.strata_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.STRATA
    assert skip.source_guid == stratum_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert create_msg in skip.detail