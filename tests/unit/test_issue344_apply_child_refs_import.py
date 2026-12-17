"""Issue #344: lazy `categories` import failure must not swallow a resolved ref."""
from __future__ import annotations

import builtins
import sys
import types

from gramtrans.Lib import owned
from gramtrans.Lib.models import ReferenceAction, ReferenceDecision


class _FakePossibility:
    def __init__(self, guid, name="Vernacular"):
        self.Guid = guid
        self.guid = guid
        self.Name = name


class _Example:
    ClassName = "LexExampleSentence"


def test_apply_child_refs_records_drop_when_categories_import_fails(
        monkeypatch) -> None:
    pub = _FakePossibility("eeeeeeee-0000-0000-0000-eeeeeeeeeeee")
    src_child = _Example()
    src_child.Guid = "ex-1"
    src_child.guid = "ex-1"
    src_child.DoNotPublishInRC = [pub]
    new_child = types.SimpleNamespace(DoNotPublishInRC=[])
    ctx = types.SimpleNamespace(
        target_handle=object(), source_handle=object(), _ws_map=None,
    )
    spec = owned._EXAMPLE_REF_SPECS[1]
    dropped: list = []

    real_import = builtins.__import__

    def _block_categories_import(name, globals=None, locals=None,
                                   fromlist=(), level=0):
        if name == "gramtrans.Lib.categories" or (
                fromlist and "categories" in fromlist
                and name in ("gramtrans.Lib", "gramtrans", "")):
            raise ImportError("simulated categories missing")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _block_categories_import)
    # Ensure the lazy import inside _apply_child_refs cannot reuse a cached module.
    sys.modules.pop("gramtrans.Lib.categories", None)

    def _fake_decide(*_args, **_kwargs):
        return ReferenceDecision(
            action=ReferenceAction.LINK,
            target_item=pub,
            source_item=pub,
        )

    monkeypatch.setattr(owned._references, "decide_reference", _fake_decide)
    monkeypatch.setattr(
        owned._references, "apply_reference",
        lambda *a, **k: pub,
    )
    owned._apply_child_refs(
        (spec,), src_child, new_child, ctx, None, {}, dropped,
    )
    assert list(new_child.DoNotPublishInRC) == []
    assert len(dropped) == 1
    assert dropped[0].field_name == "DoNotPublishInRC"
    assert "categories import failed" in dropped[0].reason