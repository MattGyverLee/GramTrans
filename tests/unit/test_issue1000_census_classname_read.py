"""Issue #1000: census exact-class and owning-list reads when static ClassName is hidden."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from gramtrans.Lib import census


class _LiveShapedPossibility:
    """Live LCM shape: ICmObject would expose ClassName, static wrapper would not."""

    def __init__(self, class_name: str):
        self.class_name = class_name


class _LiveShapedList(_LiveShapedPossibility):
    pass


def test_exact_class_name_recovers_runtime_class_without_static_attr():
    obj = _LiveShapedPossibility("CmPossibility")
    assert census._exact_class_name(obj) == "CmPossibility"


def test_objects_in_class_does_not_fail_when_only_static_classname_hidden(monkeypatch):
    exact_fake = _LiveShapedPossibility("CmPossibility")
    # Subclass noise in subtree must be filtered out.
    other_fake = SimpleNamespace(ClassName="PartOfSpeech")

    class _Handle:
        def ObjectsIn(self, iface):  # noqa: ARG002
            return [exact_fake, other_fake]

    monkeypatch.setattr(census, "_repository_interface", lambda _cls: object())
    got = census.objects_in_class(_Handle(), "CmPossibility")
    assert got == [exact_fake]


def test_owning_list_label_stops_at_list_without_static_classname(monkeypatch):
    list_node = _LiveShapedList("CmPossibilityList")
    monkeypatch.setattr(
        census, "_owning_field_label", lambda _obj, _mdc: "LexDb.EntryTypes")
    assert census.owning_list_label(list_node, object()) == "LexDb.EntryTypes"