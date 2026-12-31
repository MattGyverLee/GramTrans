"""Issue #959: GUID-matched referent accepted when ClassName is unreadable."""

from __future__ import annotations

from gramtrans.Lib import categories as c


class _Pos:
    def __init__(self, guid, cls="PartOfSpeech"):
        self.guid = guid
        self.ClassName = cls


def test_guid_matched_referent_repointed_when_class_name_unreadable(monkeypatch):
    src_p = _Pos("p1")
    tgt_p = _Pos("p1")

    def _cn(obj):
        if obj is tgt_p:
            return None
        return getattr(obj, "ClassName", None)

    monkeypatch.setattr(c, "_class_name_of", _cn)
    monkeypatch.setattr(c, "_is_dotnet", lambda obj: True)
    monkeypatch.setattr(
        c,
        "_cast_lcm",
        lambda obj, iface: object() if iface == "IPartOfSpeech" else obj,
    )

    assert c.classify_ref_repoint(src_p, None, {"p1": tgt_p}) == (c.REPOINT, tgt_p)


def test_wrong_class_in_target_still_unresolved():
    p = _Pos("p1")
    assert c.classify_ref_repoint(
        p, None, {"p1": _Pos("p1", "MoInflClass")})[0] == c.REPOINT_SKIP_UNRESOLVED