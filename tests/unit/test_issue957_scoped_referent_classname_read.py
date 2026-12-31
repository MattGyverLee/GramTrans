"""Issue #957: natural-key referent accepted when ClassName is unreadable."""
from __future__ import annotations

import pytest

from gramtrans.Lib import categories


class _Obj:
    def __init__(self, guid, class_name="PhPhoneme"):
        self.Guid = guid
        self.ClassName = class_name


class _Plan:
    def __init__(self):
        self.identity_remap = {}


class _Ctx:
    def __init__(self):
        self._run_plan = _Plan()
        self.source_handle = object()
        self.target_handle = object()


SRC_GUID = "11111111-1111-1111-1111-111111111111"
DEST_GUID = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def natural_key_finds(monkeypatch):
    def _install(dest_obj):
        monkeypatch.setattr(
            categories,
            "_process_referent_by_natural_key",
            lambda context, src_obj, object_class: dest_obj,
        )

    return _install


def test_natural_key_hit_accepted_when_class_name_unreadable(
        natural_key_finds, monkeypatch):
    """Unreadable ClassName must not discard a roster natural-key match."""
    dest = _Obj(DEST_GUID)
    natural_key_finds(dest)
    monkeypatch.setattr(categories, "_class_name_of", lambda obj: None)
    monkeypatch.setattr(categories, "_is_dotnet", lambda obj: True)
    monkeypatch.setattr(
        categories,
        "_cast_lcm",
        lambda obj, iface: object() if iface == "IPhPhoneme" else obj,
    )

    found, basis = categories._resolve_scoped_referent(
        _Ctx(), _Obj(SRC_GUID), {DEST_GUID: dest}, "PhPhoneme")

    assert found is dest
    assert basis == "natural_key"


def test_wrong_class_still_refused_when_class_name_readable(natural_key_finds):
    natural_key_finds(_Obj(DEST_GUID, class_name="PhNCSegments"))

    found, basis = categories._resolve_scoped_referent(
        _Ctx(), _Obj(SRC_GUID), {}, "PhPhoneme")

    assert found is None
    assert basis == ""