"""Issue #500: plan-phase FR-020 WS capture must reach exec_skips without dropped."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Ws:
    def __init__(self, ws_id, handle):
        self.Id = ws_id
        self.Handle = handle


def _source_with_ws():
    ws_ops = SimpleNamespace(GetAll=lambda: [_Ws("en", 1)])
    return SimpleNamespace(
        WritingSystems=ws_ops,
        GetDefaultVernacularWS=lambda: ("en", "English"),
    )


def test_capture_per_ws_unmapped_uses_exec_skips():
    source = _source_with_ws()
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    ws_map = {"en": "fr"}
    tgt_ws_ids = {"de"}  # mapped id not in target inventory

    out = texts.capture_per_ws(
        lambda o, h: "hello", object(), source, ws_map, tgt_ws_ids,
        owner_kind="Segment", owner_guid="seg-1", owner_label="T",
        field_name="FreeTranslation", dropped=None, ctx=ctx)

    assert out == {}
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "seg-1"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "writing system not mapped" in sk.detail


def test_capture_vernacular_unmapped_uses_exec_skips():
    source = _source_with_ws()
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    out = texts.capture_vernacular(
        "baseline", source, {"en": "fr"}, {"de"},
        owner_kind="Segment", owner_guid="seg-2", owner_label="T",
        field_name="BaselineText", dropped=None, ctx=ctx)

    assert out == {}
    assert len(exec_skips) == 1
    assert exec_skips[0].source_guid == "seg-2"


def test_capture_per_ws_still_appends_dropped_collector():
    source = _source_with_ws()
    dropped: list = []

    texts.capture_per_ws(
        lambda o, h: "x", object(), source, {"en": "fr"}, {"de"},
        owner_kind="Segment", owner_guid="seg-3", owner_label="",
        field_name="LiteralTranslation", dropped=dropped, ctx=None)

    assert len(dropped) == 1
    assert dropped[0].reason == "writing system not mapped"