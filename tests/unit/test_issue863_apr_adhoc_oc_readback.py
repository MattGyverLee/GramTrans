"""Issue #863: _reproduce_one_apr read-backs AdhocCoProhibitionsOC Add (#132)."""
from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.models import SkipReason

from test_allomorph_hung_data import (
    _FakeAPRFactory,
    _FakeContext,
    _FakeProject,
    _FakeSourceAllomorph,
    _FakeSourceAPR,
)


class _SilentNoOpOC(list):
    """LCM-shaped collection whose Add returns without mutating membership."""

    def Add(self, _item):
        return None


class _WorkingOC(list):
    def Add(self, item):
        self.append(item)


def _target_with_oc(oc_collection):
    morph = SimpleNamespace(AdhocCoProhibitionsOC=oc_collection)
    lang = SimpleNamespace(
        PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[]),
        MorphologicalDataOA=morph,
    )
    proj = SimpleNamespace(
        Cache=SimpleNamespace(LangProject=lang),
        POS=SimpleNamespace(GetAll=lambda recursive=False: []),  # noqa: ARG005
        _factories={"IMoAlloAdhocProhibFactory": _FakeAPRFactory()},
    )
    proj.GetService = lambda name: proj._factories[name]
    return proj


def test_silent_add_no_op_reports_write_failed_via_exec_skips():
    allo_guid = "allo-a"
    apr_guid = "apr-1"
    allo = _FakeSourceAllomorph(allo_guid)
    src_apr = _FakeSourceAPR(
        apr_guid, first_allomorph=allo, rest_of_allos=[allo], allomorphs=[allo])
    source = _FakeProject(aprs=[src_apr])
    target = _target_with_oc(_SilentNoOpOC())
    exec_skips: list = []
    ctx = _FakeContext(source, target, copy_set={allo_guid: allo})
    ctx._exec_skips = exec_skips
    reproduced: set = set()

    owned._reproduce_one_apr(
        src_apr, apr_guid, owned._apr_member_fields(src_apr), ctx, "tag",
        ctx._copy_set, None, reproduced)

    assert list(target.Cache.LangProject.MorphologicalDataOA.AdhocCoProhibitionsOC) == []
    assert len(exec_skips) == 1
    assert exec_skips[0].reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in exec_skips[0].detail
    assert "AdhocCoProhibitionsOC" in exec_skips[0].detail


def test_successful_add_leaves_collection_populated():
    allo_guid = "allo-b"
    apr_guid = "apr-2"
    allo = _FakeSourceAllomorph(allo_guid)
    src_apr = _FakeSourceAPR(
        apr_guid, first_allomorph=allo, rest_of_allos=[allo], allomorphs=[allo])
    source = _FakeProject(aprs=[src_apr])
    oc = _WorkingOC()
    target = _target_with_oc(oc)
    ctx = _FakeContext(source, target, copy_set={allo_guid: allo})
    reproduced: set = set()

    owned._reproduce_one_apr(
        src_apr, apr_guid, owned._apr_member_fields(src_apr), ctx, "tag",
        ctx._copy_set, [], reproduced)

    assert len(oc) == 1
    assert oc[0].Guid == apr_guid