"""Issue #335: inactive-WS usage losses count built-in alternatives only."""
from types import SimpleNamespace as NS

import pytest

from gramtrans.Lib import ws_mapping as wm
from gramtrans.Lib.models import WSKind, WSMapping, WSMappingEntry


_CUSTOM_FIELDS = ("Tone",)


class _FakeCustomFields:
    def GetAllFields(self, owner_class):
        return [(1, name) for name in _CUSTOM_FIELDS]


def _ws_ops(vern, anal):
    defs = {t: NS(Id=t, Handle=i) for i, t in enumerate(dict.fromkeys(vern + anal))}
    return NS(GetAll=lambda: list(defs.values()),
              GetVernacular=lambda: [defs[t] for t in vern])


def _target(vern=("etu",), anal=("en",)):
    return NS(WritingSystems=_ws_ops(list(vern), list(anal)))


def _map(*pairs):
    return WSMapping(entries=tuple(
        WSMappingEntry(source_ws_id=s, source_ws_kind=WSKind.ANALYSIS,
                       target_ws_id=t, create_in_target=False) for s, t in pairs))


@pytest.fixture
def source_with_custom(tmp_path):
    path = tmp_path / "src.fwdata"
    path.write_text(
        """<rt class="CmSemanticDomain">
<Name><AUni ws="en">Sky</AUni><AUni ws="fr">Ciel</AUni></Name>
<Description><AStr ws="fr"><Run ws="en">x</Run></AStr></Description>
</rt>
<rt class="LexEntry"><Custom name="Tone"><AUni ws="fr">high</AUni></Custom></rt>
""",
        encoding="utf-8",
    )
    lang = NS(CurrentVernacularWritingSystems=[NS(Id="etu")],
              CurrentAnalysisWritingSystems=[NS(Id="en")])
    return NS(
        WritingSystems=_ws_ops(["etu"], ["en"]),
        CustomFields=_FakeCustomFields(),
        Cache=NS(LangProject=lang),
        project=NS(
            ProjectId=NS(Path=str(path)),
            CustomFields=_FakeCustomFields(),
            ServiceLocator=NS(WritingSystemManager=NS(WritingSystems=[
                NS(Id=t) for t in ("en", "etu", "fr")]))),
    )


def test_inactive_ws_loss_counts_builtin_only(source_with_custom):
    # Unmapped inactive: loss counts built-in only. (Mapped inactive is
    # carried since #305 Layer 1 and yields no loss record at all.)
    assert wm.ws_usage_losses(
        source_with_custom, _target(), _map(("fr", "fr"))) == []
    losses = wm.ws_usage_losses(source_with_custom, _target(), _map())
    fr = next(d for d in losses if d.owner_label == "fr")
    assert "2 built-in alternative(s)" in fr.reason
    assert "built-in field text" in fr.reason
    usage = {u.tag: (u.alternatives, u.builtin_alternatives)
             for u in wm.source_ws_usage(source_with_custom)}
    assert usage["fr"] == (3, 2)


def test_fwdata_custom_wrapper_needs_no_field_catalog(tmp_path):
    """Live `.fwdata` wraps values in ``<Custom name=\"…\">``, not field tags."""
    fwdata = tmp_path / "live-shape.fwdata"
    fwdata.write_text(
        '<rt class="LexEntry">'
        '<Custom name="Allomorph Comment"><AUni ws="fr">x</AUni></Custom>'
        '</rt>',
        encoding="utf-8",
    )
    src = NS(project=NS(ProjectId=NS(Path=str(fwdata))))
    usage = wm.source_ws_usage(src)
    assert len(usage) == 1 and usage[0].builtin_alternatives == 0
    assert wm.ws_usage_losses(src, _target(), _map(("fr", "fr"))) == []


def test_inactive_ws_custom_only_alternative_is_not_reported(tmp_path):
    fwdata = tmp_path / "custom-only.fwdata"
    fwdata.write_text(
        '<rt class="LexEntry"><Custom name="Tone"><AUni ws="fr">only-custom</AUni></Custom></rt>',
        encoding="utf-8",
    )
    lang = NS(CurrentVernacularWritingSystems=[NS(Id="etu")],
              CurrentAnalysisWritingSystems=[NS(Id="en")])
    src = NS(
        WritingSystems=_ws_ops(["etu"], ["en"]),
        CustomFields=_FakeCustomFields(),
        Cache=NS(LangProject=lang),
        project=NS(
            ProjectId=NS(Path=str(fwdata)),
            CustomFields=_FakeCustomFields(),
            ServiceLocator=NS(WritingSystemManager=NS(WritingSystems=[
                NS(Id=t) for t in ("en", "etu", "fr")]))),
    )
    assert wm.ws_usage_losses(src, _target(), _map(("fr", "fr"))) == []