"""Issue #313: an example's CmTranslation must keep its source GUID.

GramTrans copies `LexExampleSentence.TranslationsOC` only through flexicon's
`ExampleOperations.GetSyncableProperties` -> `ApplySyncableProperties`
(see the note in `Lib/owned.py`), so the GUID survives only if BOTH halves
carry it (flexicon #985, in the first release after 4.13.1). This runs that
carry it (flexicon #985, in the first release after 4.13.1). This runs that
real flexicon pair over fake LCM objects. It makes no assumption about the key
name or helper flexicon uses: it only checks the GUID that reaches the factory.
The round trip runs in a subprocess because it loads the SIL assemblies, and
other unit tests depend on those being absent from the pytest process. It skips
where FieldWorks is not installed (hosted CI).
"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

TR_GUIDS = [
    "aaaaaaaa-0000-0000-0000-000000000001",
    "aaaaaaaa-0000-0000-0000-000000000002",
]

_ROUND_TRIP = r'''
import contextlib, json, sys
from types import SimpleNamespace as NS
try:
    import flexicon
    from flexicon.code.Lexicon.ExampleOperations import ExampleOperations
    from SIL.LCModel.Core.Text import TsStringUtils
except Exception as exc:
    print("RESULT " + json.dumps({"skip": "%s: %s" % (type(exc).__name__, exc)}))
    sys.exit(0)
print("LOADED", flush=True)

TYPE = NS(Guid="11111111-1111-1111-1111-111111111111")

class Multi(dict):
    def get_String(self, ws):
        return self.get(ws) or TsStringUtils.MakeString("", ws)
    def set_String(self, ws, tss):
        self[ws] = tss

class Owning(list):
    Clear = list.clear
    def Add(self, obj):
        if obj not in self:
            self.append(obj)

class Factory:
    """ICmTranslationFactory: Create(owner, type) / Create(owner, type, guid)."""
    def Create(self, owner, type_obj, guid=None):
        new = NS(Guid=guid, TypeRA=type_obj, Translation=Multi())
        owner.TranslationsOC.Add(new)
        return new

def ops():
    project = NS(
        writeEnabled=True,
        WritingSystems=NS(GetAll=lambda: [NS(Id="en", Handle=7)]),
        lp=NS(TranslationTagsOA=NS(PossibilitiesOS=[TYPE])),
        project=NS(ServiceLocator=NS(GetService=lambda _t: Factory()),
                   DefaultAnalWs=7),
        GetDefaultAnalysisWSHandle=lambda: 7,
    )
    made = ExampleOperations(project)
    made._TransactionCM = lambda label: contextlib.nullcontext()
    return made

source = NS(TranslationsOC=[
    NS(Guid=g, TypeRA=TYPE,
       Translation=Multi({7: TsStringUtils.MakeString("text %d" % i, 7)}))
    for i, g in enumerate(json.loads(sys.argv[1]))])
target = NS(TranslationsOC=Owning())
ops().ApplySyncableProperties(target, ops().GetSyncableProperties(source))
print("RESULT " + json.dumps({"rows": [
    [None if t.Guid is None else str(t.Guid).lower(), t.Translation[7].Text]
    for t in target.TranslationsOC]}))
'''


@pytest.fixture(scope="module")
def round_tripped():
    """[(guid or None, text), ...] of the translations created on the target."""
    proc = subprocess.run(
        [sys.executable, "-c", _ROUND_TRIP, json.dumps(TR_GUIDS)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120)
    if "LOADED" not in proc.stdout and "RESULT " not in proc.stdout:
        pytest.skip("flexicon/FieldWorks not loadable: " + proc.stderr[-300:])
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")]
    assert proc.returncode == 0 and lines, proc.stderr[-2000:]
    result = json.loads(lines[-1][len("RESULT "):])
    if "skip" in result:
        pytest.skip("flexicon/FieldWorks not loadable: " + result["skip"])
    return result["rows"]


def test_translation_content_round_trips(round_tripped):
    assert [text for _guid, text in round_tripped] == ["text 0", "text 1"]


def test_translation_guids_round_trip(round_tripped):
    assert [guid for guid, _text in round_tripped] == TR_GUIDS
