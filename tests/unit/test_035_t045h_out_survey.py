"""Feature 035 -- T045h cycle 10 (P1.1): the OUT-class survey on the REAL path.

``run_fullcopy_sweep.survey_for_coverage`` is the helper
``record_plane_2_measurements`` calls to build the survey ``classify_coverage``
reads. These tests drive it with a real (tiny) ``.fwdata`` under a tmp projects
root and the real scan, never a hand-built survey.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parents[2]
for _p in (_ROOT, _ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from debug import run_fullcopy_sweep as sweep  # noqa: E402
from debug.fullsweep import coverage as C  # noqa: E402


def _root_with_source(tmp_path, rows: str, name="SrcProj") -> Path:
    d = tmp_path / name
    d.mkdir()
    (d / ("%s.fwdata" % name)).write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<languageproject>\n%s</languageproject>\n'
        % rows, encoding="utf-8")
    return tmp_path


def _artifact():
    return SimpleNamespace(errors=[])


def _in_scope_survey(floor):
    return {c: 1 for c in floor.in_scope_classes if c not in floor.known_absent_names}


def test_real_path_surfaces_present_unmeasured_note(tmp_path):
    rows = "".join(
        '<rt class="Note" guid="00000000-0000-0000-0000-00000000000%d"/>\n' % i
        for i in range(3))
    rows += '<rt class="LexEntry" guid="11111111-1111-1111-1111-111111111111"/>\n'
    root = _root_with_source(tmp_path, rows)
    floor = C.load_coverage_floor()
    art = _artifact()
    survey, measured = sweep.survey_for_coverage(
        art, floor, _in_scope_survey(floor),
        projects_root=str(root), source_name="SrcProj")
    assert measured is True and not art.errors
    # every OUT class carries a count (0 when absent), none is a missing key
    for cls in floor.excluded_present_unmeasured:
        assert cls in survey
    rpt = C.classify_coverage(floor, survey=survey, excluded_survey_measured=measured)
    got = {x["class"]: x["source_instances"] for x in rpt.present_unmeasured}
    assert got == {"Note": 3}
    assert rpt.reports_clean is False
    assert rpt.status_for("Note") == C.STATUS_PRESENT_UNMEASURED


def test_failing_out_scan_is_visible_not_an_empty_present_unmeasured(tmp_path, monkeypatch):
    root = _root_with_source(tmp_path, '<rt class="Note" guid="x"/>\n')
    floor = C.load_coverage_floor()

    def boom(*a, **k):
        raise OSError("disk went away")

    monkeypatch.setattr(sweep, "scan_class_presence", boom)
    art = _artifact()
    survey, measured = sweep.survey_for_coverage(
        art, floor, _in_scope_survey(floor),
        projects_root=str(root), source_name="SrcProj")
    assert measured is False
    assert any("OUT-class survey" in e["error"] for e in art.errors)
    # a missing key is NOT zero
    for cls in floor.excluded_present_unmeasured:
        assert cls not in survey
    rpt = C.classify_coverage(floor, survey=survey, excluded_survey_measured=measured)
    assert rpt.present_unmeasured == ()
    assert rpt.reports_clean is False
    assert rpt.as_dict()["excluded_survey_measured"] is False


def test_missing_source_project_is_visible(tmp_path):
    root = _root_with_source(tmp_path, "")
    floor = C.load_coverage_floor()
    art = _artifact()
    survey, measured = sweep.survey_for_coverage(
        art, floor, _in_scope_survey(floor),
        projects_root=str(root), source_name="NoSuchProject")
    assert measured is False
    assert art.errors and "not measured" in art.errors[0]["error"]
    assert "Note" not in survey
