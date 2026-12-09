"""T074(f): ``survey_class_presence --check`` ignores generated_at."""
import importlib.util
import json
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "_survey", _REPO / "debug" / "survey_class_presence.py")
survey = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(survey)

DOC = {"generated_at": "2026-01-01T00:00:00+0000", "root": "r",
       "corpus": {"instances": {"A": 1}}, "per_project": {"P": {"instances": {"A": 1}}}}


def test_diff_ignores_generated_at():
    other = dict(DOC, generated_at="2030-05-05T00:00:00+0000")
    assert survey.diff_surveys(DOC, other) == []


def test_diff_names_changed_sections():
    other = dict(DOC, corpus={"instances": {"A": 2}})
    assert survey.diff_surveys(DOC, other) == ["corpus"]


def test_check_mode_exit_codes(monkeypatch, tmp_path, capsys):
    out = tmp_path / "s.json"
    out.write_text(json.dumps(DOC), encoding="utf-8")
    monkeypatch.setattr(survey, "build_survey",
                        lambda root: dict(DOC, generated_at="later"))
    assert survey.main(["--check", "--root", str(tmp_path), "--out", str(out)]) == 0
    monkeypatch.setattr(survey, "build_survey",
                        lambda root: dict(DOC, corpus={"instances": {"A": 9}}))
    assert survey.main(["--check", "--root", str(tmp_path), "--out", str(out)]) == 1
    assert "corpus" in capsys.readouterr().out
    assert out.read_text(encoding="utf-8") == json.dumps(DOC)   # nothing written
