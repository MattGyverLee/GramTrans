"""Issue #687: phoneme shell _create_with_guid failure reaches exec_skips."""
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
    phoneme_set = SimpleNamespace(PhonemesOC=[])
    ctx = RunContext(
        source_handle=SimpleNamespace(
            Phonemes=SimpleNamespace(GetAll=lambda: [object()]),
        ),
        source_project_name="Src",
        source_project_path="/s",
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(
                LangProject=SimpleNamespace(
                    PhonologicalDataOA=SimpleNamespace(
                        PhonemeSetsOS=[phoneme_set],
                    ),
                ),
            ),
        ),
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-687",
        started_at="2026-12-24T10:49:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    phon_guid = "phon-create-fail-687"
    create_msg = (
        "Factory IPhPhonemeFactory Create(Guid) failed for GUID "
        f"{phon_guid}: duplicate guid"
    )

    monkeypatch.setattr(categories, "_guid_str_from", lambda _r: phon_guid)

    def _raise_create(*_a, **_k):
        raise RuntimeError(create_msg)

    monkeypatch.setattr(categories, "_create_with_guid", _raise_create)

    lcm_mock = type("LCM", (), {"IPhPhonemeFactory": object()})()
    lcm_mock.SIL = lcm_mock  # patch.dict shape

    action = PlannedAction(
        category=GrammarCategory.PHONEMES,
        source_guid=phon_guid,
        intended_target_guid=phon_guid,
        summary="phoneme",
    )

    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        outcome = categories.phonemes_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONEMES
    assert skip.source_guid == phon_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert create_msg in skip.detail