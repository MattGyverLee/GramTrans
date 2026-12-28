"""Issue #855: TagsOC Add must read back and report failures."""

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import texts
from gramtrans.Lib.verified_write import collection_contains
from gramtrans.Lib.models import GrammarCategory, SegmentPlan, SkipReason


class _SilentTagsOc:
    """Add returns without appending (silent LCM no-op shape)."""

    def Add(self, tag):
        return None

    def __iter__(self):
        return iter(())


class _OkTagsOc:
    def __init__(self):
        self.items = []

    def Add(self, tag):
        self.items.append(tag)

    def __iter__(self):
        return iter(self.items)


class _RaisesTagsOc:
    def Add(self, tag):
        raise RuntimeError("TagsOC.Add rejected")

    def __iter__(self):
        return iter(())


class _FakeTag:
    def __init__(self, guid="tag-guid-1"):
        self.guid = guid
        self.Guid = guid
        self.TagRA = None
        self.BeginSegmentRA = None
        self.EndSegmentRA = None


class _FakeTagFactory:
    def Create(self, *args, **kwargs):
        return _FakeTag()


def _install_module(name, module):
    original = sys.modules.get(name)
    sys.modules[name] = module
    return original


def _restore_module(name, original):
    if original is None:
        sys.modules.pop(name, None)
    else:
        sys.modules[name] = original


@pytest.fixture
def stub_text_tag_lcm():
    fake_lcm = types.ModuleType("SIL.LCModel")

    class IStText:
        def __init__(self, contents):
            self._tags_oc = contents.TagsOC

        @property
        def TagsOC(self):
            return self._tags_oc

    fake_lcm.IStText = IStText
    fake_lcm.ITextTagFactory = lambda raw: raw
    sys.modules.setdefault("SIL", types.ModuleType("SIL"))
    orig_lcm = _install_module("SIL.LCModel", fake_lcm)
    fake_system = types.ModuleType("System")
    fake_system.Guid = type(
        "FakeGuid", (), {"Parse": staticmethod(lambda s: s)}
    )
    orig_sys = _install_module("System", fake_system)
    yield
    _restore_module("SIL.LCModel", orig_lcm)
    _restore_module("System", orig_sys)


def _target_with_tags_oc(tags_oc):
    contents = SimpleNamespace(TagsOC=tags_oc)
    return SimpleNamespace(
        Texts=SimpleNamespace(GetContents=lambda _t: contents),
        GetFactory=lambda _iface: _FakeTagFactory(),
    )


def test_collection_contains_by_identity():
    tag = _FakeTag()
    oc = _OkTagsOc()
    oc.Add(tag)
    ok, err = collection_contains(oc, tag, "tag-guid-1")
    assert ok is True
    assert err is None


def test_collection_contains_by_guid():
    tag = _FakeTag("abc")
    oc = _SilentTagsOc()
    ok, err = collection_contains(oc, tag, "abc")
    assert ok is False
    assert err is None


def test_raw_create_silent_noop_returns_none(stub_text_tag_lcm):
    target = _target_with_tags_oc(_SilentTagsOc())
    failures = []
    out = texts._raw_create_text_tag(
        target, object(), object(), object(),
        src_tag_guid="tag-guid-1", _failure_out=failures)
    assert out is None
    assert failures[0].startswith("WRITE_FAILED:")
    assert "read-back" in failures[0]


def test_raw_create_add_exception_returns_none(stub_text_tag_lcm):
    target = _target_with_tags_oc(_RaisesTagsOc())
    failures = []
    out = texts._raw_create_text_tag(
        target, object(), object(), object(),
        src_tag_guid="tag-guid-1", _failure_out=failures)
    assert out is None
    assert "RuntimeError" in failures[0]


def test_raw_create_success_wires_collection(stub_text_tag_lcm):
    tags_oc = _OkTagsOc()
    target = _target_with_tags_oc(tags_oc)
    out = texts._raw_create_text_tag(
        target, object(), object(), object(), src_tag_guid="tag-guid-1")
    assert out is not None
    assert tags_oc.items == [out]
    assert out.TagRA is not None


def test_create_text_tag_write_failure_uses_exec_skips(stub_text_tag_lcm):
    target = _target_with_tags_oc(_SilentTagsOc())
    seg_plan = SegmentPlan(source_guid="seg-g", baseline="hello")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._create_text_tag(
        target, object(), object(), object(), None, seg_plan,
        dropped=None, ctx=ctx)

    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail