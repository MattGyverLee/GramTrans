"""Issue #961: planned-destination class guard must use ICmObject ClassName."""
import sys
import types

import pytest

from gramtrans.Lib import texts as texts_mod
from gramtrans.Lib import transfer
from gramtrans.Lib.models import MatchBasis, MatchBasisRecord


TGT_GUID = "aaaaaaaa-0000-0000-0000-000000000001"
SRC_GUID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"


class _BrokenStaticClassName:
    def __init__(self, guid=TGT_GUID):
        self.Guid = guid

    @property
    def ClassName(self):
        raise RuntimeError("static wrapper")


class _FakeTarget:
    def __init__(self, objects=None):
        self._objects = dict(objects or {})

    def Object(self, guid):
        return self._objects.get(guid)


def _identity_record(object_class="PartOfSpeech", target=TGT_GUID):
    return MatchBasisRecord(
        basis=MatchBasis.IDENTITY,
        object_class=object_class,
        source_guid=SRC_GUID,
        target_guid=target,
        candidate_count=1,
    )


def test_resolved_class_name_uses_icm_object_when_static_breaks(monkeypatch):
    obj = _BrokenStaticClassName()
    icm = types.SimpleNamespace(ClassName="PartOfSpeech")
    monkeypatch.setitem(
        sys.modules,
        "SIL.LCModel",
        types.SimpleNamespace(ICmObject=lambda _o: icm),
    )
    assert transfer._resolved_class_name(obj) == "PartOfSpeech"


def test_class_mismatch_detected_when_only_icm_object_exposes_class(monkeypatch):
    obj = _BrokenStaticClassName()
    icm = types.SimpleNamespace(ClassName="PhNCFeatures")
    monkeypatch.setitem(
        sys.modules,
        "SIL.LCModel",
        types.SimpleNamespace(ICmObject=lambda _o: icm),
    )
    monkeypatch.setattr(texts_mod, "_is_dotnet_object", lambda _o: True)

    target = _FakeTarget({TGT_GUID: obj})
    with pytest.raises(transfer.PlannedDestinationError) as exc:
        transfer.resolve_planned_destination(
            _identity_record(object_class="PhNCSegments"),
            target,
            creation_licensed=True,
        )
    msg = str(exc.value)
    assert "PhNCSegments" in msg
    assert "PhNCFeatures" in msg


def test_live_unreadable_class_is_refused(monkeypatch):
    obj = types.SimpleNamespace(Guid=TGT_GUID)

    def _boom(_o):
        raise OSError("host")

    monkeypatch.setitem(
        sys.modules,
        "SIL.LCModel",
        types.SimpleNamespace(ICmObject=_boom),
    )
    monkeypatch.setattr(texts_mod, "_is_dotnet_object", lambda _o: True)

    target = _FakeTarget({TGT_GUID: obj})
    with pytest.raises(transfer.PlannedDestinationError) as exc:
        transfer.resolve_planned_destination(
            _identity_record(),
            target,
            creation_licensed=True,
        )
    assert "could not be read" in str(exc.value)


def test_offline_fake_without_classname_still_resolves():
    obj = types.SimpleNamespace(Guid=TGT_GUID)
    target = _FakeTarget({TGT_GUID: obj})
    dest = transfer.resolve_planned_destination(
        _identity_record(), target, creation_licensed=True)
    assert dest.resolved is True
    assert dest.obj is obj