"""Issue #955 -- _guid_collision_problem must not skip the class guard when
ClassName is unreadable on a live (.NET) object."""
from __future__ import annotations

import pytest

from gramtrans.Lib import categories


def test_guid_collision_refuses_reuse_when_live_classname_unreadable(monkeypatch):
    existing = object()
    monkeypatch.setattr(categories, "_is_dotnet", lambda _obj: True)
    monkeypatch.setattr(categories, "_class_name_of", lambda _obj: None)
    monkeypatch.setattr(categories, "_guid_str_from", lambda _obj: "ctx-1")
    monkeypatch.setattr(categories, "_owner_of", lambda _obj: None)

    problem = categories._guid_collision_problem(
        existing,
        "PhSimpleContextNC",
        "ctx-1",
        owner_collection=[existing],
    )
    assert problem is not None
    assert "ClassName" in problem
    assert "PhSimpleContextNC" in problem


def test_guid_collision_tolerates_fake_without_classname(monkeypatch):
    existing = object()
    coll = [existing]
    monkeypatch.setattr(categories, "_is_dotnet", lambda _obj: False)
    monkeypatch.setattr(categories, "_class_name_of", lambda _obj: None)
    monkeypatch.setattr(categories, "_guid_str_from", lambda _obj: "ctx-1")
    monkeypatch.setattr(categories, "_owner_of", lambda _obj: None)

    assert categories._guid_collision_problem(
        existing, "PhSimpleContextNC", "ctx-1", owner_collection=coll) is None