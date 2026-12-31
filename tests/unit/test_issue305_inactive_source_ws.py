"""Issue #305: source writing systems the data uses but the project does not
have active are listed on the Writing Systems page, and text in a writing
system the run will not carry is reported with a count, never lost silently."""
from types import SimpleNamespace as NS

import pytest

from gramtrans.Lib import ws_mapping as wm
from gramtrans.Lib.models import (
    DROP_ORIGIN_WS_USAGE, WSChoice, WSKind, WSMapping, WSMappingChoice,
    WSMappingEntry, move_blind_plan_drops,
)

_FWDATA = """<rt class="CmSemanticDomain">
<Name><AUni ws="en">Sky</AUni>
<AUni ws="fr">Ciel</AUni></Name>
<Description><AStr ws="fr"><Run ws="en">x</Run></AStr></Description>
</rt>
<rt class="LexPronunciation"><Form><AUni ws="etu">a</AUni><AUni ws="etu-fonipa">a</AUni></Form></rt>
<rt class="MoMorphType"><Name><AUni ws="ko">b</AUni></Name></rt>
"""


def _ws_ops(vern, anal):
    defs = {t: NS(Id=t, Handle=i) for i, t in enumerate(dict.fromkeys(vern + anal))}
    return NS(GetAll=lambda: list(defs.values()),
              GetVernacular=lambda: [defs[t] for t in vern])


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "src.fwdata"
    path.write_text(_FWDATA, encoding="utf-8")
    lang = NS(CurrentVernacularWritingSystems=[NS(Id="etu")],
              CurrentAnalysisWritingSystems=[NS(Id="en")])
    return NS(
        WritingSystems=_ws_ops(["etu"], ["en"]), Cache=NS(LangProject=lang),
        project=NS(
            ProjectId=NS(Path=str(path)),
            ServiceLocator=NS(WritingSystemManager=NS(WritingSystems=[
                NS(Id=t) for t in ("en", "etu", "etu-fonipa", "fr")]))))


def _target(vern=("etu",), anal=("en",)):
    return NS(WritingSystems=_ws_ops(list(vern), list(anal)))


def _map(*pairs):
    return WSMapping(entries=tuple(
        WSMappingEntry(source_ws_id=s, source_ws_kind=WSKind.ANALYSIS,
                       target_ws_id=t, create_in_target=False) for s, t in pairs))


def _skip(tag):
    return WSMappingChoice(source_ws_id=tag, source_ws_kind=WSKind.ANALYSIS,
                           choice=WSChoice.SKIP)


def test_usage_counts_kind_and_activity(source):
    """Run-level `ws=` is not an alternative; `ko` was never loaded by LCM."""
    usage = {u.tag: (u.kind, u.alternatives, u.active)
             for u in wm.source_ws_usage(source)}
    assert usage == {
        "en": (WSKind.ANALYSIS, 1, True),
        "etu": (WSKind.VERNACULAR, 1, True),
        "fr": (WSKind.ANALYSIS, 2, False),
        "etu-fonipa": (WSKind.VERNACULAR, 1, False),
    }


def test_handle_without_a_project_file_reports_nothing():
    assert wm.source_ws_usage(_target()) == ()
    assert wm.ws_usage_losses(_target(), _target(), None) == []


def test_mapped_inactive_ws_is_carried_not_reported_lost(source):
    """Layer 1 (#305): a MAP/CREATE row for an inactive tag transfers its
    stored text, so no loss record; the unmapped inactive tag still is."""
    losses = wm.ws_usage_losses(source, _target(), _map(("fr", "fr")))
    by_tag = {d.owner_label: d for d in losses}
    assert set(by_tag) == {"etu-fonipa"}
    assert by_tag["etu-fonipa"].reason.startswith("unmapped_ws: ")
    assert "not mapped" in by_tag["etu-fonipa"].reason
    assert {d.severity for d in losses} == {"warning"}


def test_unmapped_inactive_ws_loss_counts_builtin(source):
    losses = wm.ws_usage_losses(source, _target(), _map())
    fr = next(d for d in losses if d.owner_label == "fr")
    assert "2 built-in alternative(s)" in fr.reason


def test_operator_skip_is_reported_as_such(source):
    losses = wm.ws_usage_losses(source, _target(), _map(), [_skip("fr")])
    fr = next(d for d in losses if d.owner_label == "fr")
    assert fr.reason.startswith("unmapped_ws_user_chose_skip: ")
    assert fr.severity == "info"


def test_active_ws_is_lost_only_when_unmapped_and_absent_from_target(source):
    def tags(target, mapping, choices=()):
        return {d.owner_label for d in
                wm.ws_usage_losses(source, target, mapping, choices)
                } - {"fr", "etu-fonipa"}

    other = _target(vern=("abc",))
    assert tags(other, _map()) == {"etu"}
    assert tags(other, _map(("etu", "abc"))) == set()
    # Issue #324: operator SKIP is reported even when the target has the tag.
    assert tags(_target(), _map(), [_skip("etu")]) == {"etu"}


def test_move_report_carries_the_preview_records(source):
    losses = wm.ws_usage_losses(source, _target(), _map())
    assert {d.origin for d in losses} == {DROP_ORIGIN_WS_USAGE}
    assert move_blind_plan_drops(NS(dropped_items=tuple(losses))) == tuple(losses)


# ---- the Writing Systems page ----------------------------------------------

@pytest.fixture
def make_page(source):
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6 import QtWidgets
    if not isinstance(QtWidgets.QWidget, type):
        pytest.skip("PyQt6 is stubbed")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from gramtrans.Lib.ui.wizard_page_ws import _PageWritingSystems

    def _make(target):
        page = _PageWritingSystems()
        page._app = app
        page._projects_page = lambda: NS(
            _host=source, context=lambda: NS(target_handle=target))
        page.initializePage()
        return page
    return _make


def _rows(table):
    return [(table.item(r, 0).text(), table.cellWidget(r, 1).currentIndex())
            for r in range(table.rowCount())]


def test_page_lists_inactive_ws_marked_and_skipped_by_default(make_page):
    page = make_page(_target())
    assert _rows(page._vern_table) == [
        ("etu", page._CHOICE_MAP),
        ("etu-fonipa (inactive in source, 1 built-in values)", page._CHOICE_SKIP)]
    assert _rows(page._anal_table) == [
        ("en", page._CHOICE_MAP),
        ("fr (inactive in source, 2 built-in values)", page._CHOICE_SKIP)]
    assert page.ws_skip_choices() == ()  # nobody chose these; Preview warns
    assert {e.source_ws_id for e in page.ws_mapping().entries} == {"etu", "en"}


def test_page_row_is_managed_like_any_other(make_page):
    page = make_page(_target())
    page._anal_table.cellWidget(1, 1).setCurrentIndex(page._CHOICE_CREATE)
    entry = next(e for e in page.ws_mapping().entries if e.source_ws_id == "fr")
    assert (entry.target_ws_id, entry.create_in_target) == ("fr", True)


def test_page_maps_to_an_existing_tag_unless_an_active_row_took_it(make_page):
    page = make_page(_target(anal=("en", "fr")))
    assert _rows(page._anal_table)[1][1] == page._CHOICE_MAP
    # Source `en` has no identical tag here, so it bridges onto `fr` first.
    page = make_page(_target(anal=("fr",)))
    assert _rows(page._anal_table)[1][1] == page._CHOICE_SKIP
    page.ws_mapping()  # stays one-to-one


def test_only_a_skip_the_operator_made_counts_as_chosen(make_page):
    page = make_page(_target())
    combo = page._anal_table.cellWidget(1, 1)
    combo.setCurrentIndex(page._CHOICE_CREATE)
    combo.setCurrentIndex(page._CHOICE_SKIP)
    assert [c.source_ws_id for c in page.ws_skip_choices()] == ["fr"]
