"""Issue #324: Writing Systems SKIP is honoured when the target already has
that tag -- flexicon must not write by identity, and Preview reports the skip."""
from types import SimpleNamespace as NS

import pytest

from gramtrans.Lib import ws_mapping as wm
from gramtrans.Lib.models import WSMapping, WSMappingChoice, WSChoice, WSKind


def _skip(tag):
    return WSMappingChoice(source_ws_id=tag, source_ws_kind=WSKind.VERNACULAR,
                           choice=WSChoice.SKIP)


def test_skip_maps_to_absent_target_id():
    mapping = WSMapping(entries=())
    choices = (_skip("etu"),)
    assert wm.to_ws_map_dict(mapping, choices) == {
        "etu": wm._SKIPPED_WS_TARGET_ID,
    }


def test_ws_map_skip_prevents_identity_write():
    class _Ops:
        def __init__(self):
            self.written = []

        def ApplySyncableProperties(self, obj, props, ws_map=None, **kw):
            for key, val in props.items():
                if isinstance(val, dict):
                    for ws, text in val.items():
                        tgt = (ws_map or {}).get(ws, ws)
                        if tgt != wm._SKIPPED_WS_TARGET_ID:
                            self.written.append((ws, tgt, text))

    ops = _Ops()
    props = {"Name": {"etu": "lemma", "en": "gloss"}}
    ws_map = wm.to_ws_map_dict(WSMapping(), (_skip("etu"),))
    ops.ApplySyncableProperties(None, props, ws_map=ws_map)
    assert ops.written == [("en", "en", "gloss")]


def test_usage_loss_reports_skip_when_target_has_tag(tmp_path):
    fwdata = tmp_path / "x.fwdata"
    fwdata.write_text(
        '<rt class="LexEntry"><Lemma><AUni ws="etu">a</AUni></Lemma></rt>',
        encoding="utf-8",
    )

    def _ws_ops(tags):
        defs = {t: NS(Id=t, Handle=i) for i, t in enumerate(tags)}
        return NS(GetAll=lambda: list(defs.values()),
                  GetVernacular=lambda: [defs["etu"]])

    source = NS(
        WritingSystems=_ws_ops(("etu", "en")),
        project=NS(
            ProjectId=NS(Path=str(fwdata)),
            ServiceLocator=NS(WritingSystemManager=NS(
                WritingSystems=[NS(Id="etu"), NS(Id="en")]))),
    )
    target = NS(WritingSystems=_ws_ops(("etu", "en")))
    losses = wm.ws_usage_losses(
        source, target, WSMapping(), [_skip("etu")])
    assert len(losses) == 1
    assert losses[0].owner_label == "etu"
    assert losses[0].reason.startswith("unmapped_ws_user_chose_skip:")