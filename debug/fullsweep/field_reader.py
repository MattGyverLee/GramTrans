"""Feature 035 -- Group E, plane 2: THE CLASS-AGNOSTIC FIELD READER
(T045i of specs/035-fullsweep-fidelity/tasks.md; research.md D-02a).

``census.census_fields`` takes a ``field_source(cls, guid) -> (model_fields,
values)`` callable. This module is the real one, and it replaces
``field_dispatch.build_field_source`` on the census path: that reader asked
flexicon's ``GetSyncableProperties`` what to read, so it could only ever see
what the transfer engine already claimed to carry -- the loss it was meant to
find was exactly what it could not see (D-02a).

THE RULE. Read EVERY stored (non-virtual) model field of the class, through the
LCM metadata cache (``IFwMetaDataCacheManaged.GetFields(clsid, True, All)``) and
``DomainDataByFlid``, dispatching on ``CellarPropertyType``. There is no
per-class accessor table, no ``flid < 200`` ceiling (the four base fields --
Guid 101, ClassID 102, OwningFlid 104, OwnOrd 105 -- are read like any other and
are EXCLUDED, if at all, by the roster, not by a heuristic), and no cast.

MEASURED INPUTS (reviews/cycle12-verification-probe.md, live, Ejagham Mini and
Mbugwe LizzieHC practice; nothing below is guessed past them):

* 16 CellarPropertyType values occur on the 80 in-scope classes. This module
  handles exactly those. ANY OTHER TYPE RAISES: there is no ``_SKIP`` set
  (``debug/probe_field_census_api.py`` has one, and it silently dropped
  ``StPara.StyleRules``). Numeric/Float/Image are absent from the roster, so
  they raise too rather than being guessed at.
* ``GenDate`` (``CmPerson.DateOfBirth`` / ``DateOfDeath``) RAISES through every
  ``DomainDataByFlid`` getter (``get_IntProp`` demands a virtual flid; there is
  no ``get_GenDateProp``). It is read through the object model instead,
  ``ICmPerson(obj).DateOfBirth``, which returns a ``GenDate`` struct. A reader
  that applied a generic exception policy to it would fail on every project
  with a CmPerson.
* ``Time`` raw values are LOCAL wall-clock milliseconds since 1601-01-01 (NOT
  UTC): machine-timezone and DST dependent. They are stored RAW and are never
  to be compared across machines; every Time field is on the
  expected-divergent roster for that reason.
* ``get_MultiStringAlt`` with a magic ws id (-1..-4) RAISES
  ``ArgumentOutOfRangeException``. Those ids appear only as ``GetFieldWs``
  metadata. Multistrings are therefore read with ``get_MultiStringProp`` and
  walked by ``GetStringFromIndex``, which yields only the alternatives actually
  STORED, each with its real writing-system handle -- no ws list is needed and
  none can be missed. (Enumerating ``WritingSystems.AllWritingSystems`` instead
  would miss content in a writing system the project does not list: measured on
  Ejagham Mini, that list is {en, etu}, while the manager knows seven, and
  ``StTxtPara.Contents`` has runs in ``etu-x-Eastern`` = handle 999000005.)
  A Length-0 ITsString and ``None`` both mean "alternative absent". No magic
  ws id was seen inside any string run (0 of 98,096 runs), so none is
  pre-resolved; if one ever appears inside a run it is kept as an explicit
  ``magic:<n>`` marker, never dropped or guessed. A positive handle missing
  from the project's own list is resolved through the writing-system factory
  (``GetStrFromWs``); only a handle THAT cannot resolve raises.
* Custom fields are keyed by (class, NAME) from the metadata cache -- flids
  differ per project (5016500 vs 5002500 ...), and the ``.fwdata`` text is
  missing custom fields the cache has.

VALUE SHAPES (what the comparison layer receives). Chosen so the existing
comparison rules read them without a per-class special case, but the RULE for a
field is chosen from its CellarPropertyType (``fieldplane.KIND_BY_CELLAR_TYPE``),
never inferred from the shape:

    Boolean              bool
    Integer / Time       int            (Time is raw local ms since 1601)
    Guid                 lowercase GUID string
    GenDate              None | {"Year","Month","Day","Precision","IsAD"}
    Binary               None | rendered text-properties string
    String               None | {language-tag: str}  (ONE alternative: the tag
                         of the string's first run, so a String moving from
                         one writing system to another is visible to the
                         writing-system rule rather than compared as bare text)
    Unicode              None | str     ("" and None both mean absent)
    MultiString/Unicode  {language-tag: str} over NON-EMPTY alternatives only
    OwningAtom/RefAtom   None | lowercase GUID   (hvo 0 -> None)
    OwningCollection /
    ReferenceCollection  frozenset of GUIDs          (compared as a set)
    OwningSequence /
    ReferenceSequence    list of GUIDs               (compared in order)

DERIVED KEY. ``OwnerPlacement`` (FR-060) is the one key that is not a stored
field: ``{"owner": owner GUID, "field": owning field NAME}``, or None when
unowned. It is declared in the class schema (``FieldInfo.derived``) so the
census's "an object's keys equal the class field set" check stays one rule, and
so the roster can name it. The raw OwningFlid integer is excluded; this is what
replaces it.

HOW IT IS COMPARED (T072). The owning field NAME is compared verbatim. The owner
is compared BY IDENTITY, not by GUID: ``identity.resolve_owner_identity`` asks
whether the two owners are the same object -- GUID-equal, or the declared
singleton (LangProject), or the occupant of the same atomic owning field of an
owner that is itself the same (LangProject -> LexDb -> a possibility list), or
matched by natural key through the run's identity-remap record -- over the
per-project owner index the gather builds from ``owner_structure`` below. A
genuinely different owner is a finding, and so is one that cannot be resolved.

OWNERPLACEMENT CAVEAT -- WHAT REMAINS (T072 narrowed QC cycle 13 P1-1 to this).
An owner whose class is on the natural-key identity roster (WfiWordform,
ReversalIndex, ReversalIndexEntry, PhPhoneme, PartOfSpeech, MoMorphType ...) and
whose GUID differs between the projects may be matched ONLY through the
identity-remap record (FR-085), and the live driver produces none
(``run_fullcopy_sweep.build_field_plane`` passes ``remap_record=None``). The
placement of every child of such an owner -- and of anything hanging off it by
an atomic chain -- is therefore REFUSED: counted and published as not-compared
(``identity.OWNER_REFUSED_NO_REMAP_RECORD``), neither a pass nor a finding. It
becomes a comparison the day the run records the natural-key matches. Until
then an OwnerPlacement FINDING is a real re-parenting or an unresolvable owner;
the natural-key false positive it used to include is now a refusal instead.

TEXT WITH RUN PROPERTIES. An ITsString whose runs carry nothing beyond the
alternative's own writing system reads as its plain text. Any other run
property -- a character style, bold, a hyperlink / object-data string
(``ktptObjData``) -- is rendered inline after that run as
``U+FDD0 [ key=value ; ... ]`` so the text still travels through the plain-text
rules but the property is COMPARED, VERBATIM. Item (d) of the T045d re-scope: an
object-data run that embeds the SOURCE project's name is a real defect in the
target and must show as a difference, not be normalized away. Writing-system
handles inside run properties (``ktptWs`` 1, ``ktptBaseWs`` 16) are translated
to language tags through the project's own handle map; an unresolvable positive
handle raises (a handle compared across projects compares two different writing
systems).

LCM ACCESS IS INJECTED, as everywhere in this package: ``FieldReader`` takes
the metadata cache, the data-access object and a few callables, and
``FieldReader.from_project`` builds the live one. The unit tests drive the
whole read path with fakes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping, Optional

from .census import CensusContractError

__all__ = [
    "FieldReaderError", "UnknownCellarTypeError", "FieldInfo", "ClassSchema",
    "FieldReader", "ts_to_value", "render_text_props",
    "CPT_BOOLEAN", "CPT_INTEGER", "CPT_TIME", "CPT_GUID", "CPT_GENDATE",
    "CPT_BINARY", "CPT_STRING", "CPT_MULTISTRING", "CPT_UNICODE",
    "CPT_MULTIUNICODE", "CPT_OWNING_ATOM", "CPT_REFERENCE_ATOM",
    "CPT_OWNING_COLLECTION", "CPT_REFERENCE_COLLECTION", "CPT_OWNING_SEQUENCE",
    "CPT_REFERENCE_SEQUENCE", "CPT_DERIVED_PLACEMENT", "DERIVED_PLACEMENT_FIELD",
    "CELLAR_TYPE_NAMES", "SCHEMA_TYPE_NAMES", "BASE_FIELDS", "string_to_value",
    "RUN_PROP_MARK",
]

# The 16 CellarPropertyType codes measured on the roster (probe item 2). The
# numeric values are LCM's own (verified live: Boolean=1 ... ReferenceSequence=28).
CPT_BOOLEAN = 1
CPT_INTEGER = 2
CPT_TIME = 5
CPT_GUID = 6
CPT_GENDATE = 8
CPT_BINARY = 9
CPT_STRING = 13
CPT_MULTISTRING = 14
CPT_UNICODE = 15
CPT_MULTIUNICODE = 16
CPT_OWNING_ATOM = 23
CPT_REFERENCE_ATOM = 24
CPT_OWNING_COLLECTION = 25
CPT_REFERENCE_COLLECTION = 26
CPT_OWNING_SEQUENCE = 27
CPT_REFERENCE_SEQUENCE = 28
#: Not an LCM type: the schema code of the derived ``OwnerPlacement`` key.
CPT_DERIVED_PLACEMENT = -1
DERIVED_PLACEMENT_FIELD = "OwnerPlacement"

#: code -> the CellarPropertyType member name. Its key set IS the set of types
#: this reader handles; anything outside it raises.
CELLAR_TYPE_NAMES: Mapping = {
    CPT_BOOLEAN: "Boolean",
    CPT_INTEGER: "Integer",
    CPT_TIME: "Time",
    CPT_GUID: "Guid",
    CPT_GENDATE: "GenDate",
    CPT_BINARY: "Binary",
    CPT_STRING: "String",
    CPT_MULTISTRING: "MultiString",
    CPT_UNICODE: "Unicode",
    CPT_MULTIUNICODE: "MultiUnicode",
    CPT_OWNING_ATOM: "OwningAtom",
    CPT_REFERENCE_ATOM: "ReferenceAtom",
    CPT_OWNING_COLLECTION: "OwningCollection",
    CPT_REFERENCE_COLLECTION: "ReferenceCollection",
    CPT_OWNING_SEQUENCE: "OwningSequence",
    CPT_REFERENCE_SEQUENCE: "ReferenceSequence",
}

#: The same, plus the derived key's pseudo-type. NOT the set of types read off
#: the metadata cache (that stays ``CELLAR_TYPE_NAMES``).
SCHEMA_TYPE_NAMES: Mapping = {**CELLAR_TYPE_NAMES,
                              CPT_DERIVED_PLACEMENT: "DerivedPlacement"}

#: The four CmObject base fields every class carries (flids 101/102/104/105).
#: They are READ like every other field; the roster excludes them.
BASE_FIELDS: tuple = ("Guid", "ClassID", "OwningFlid", "OwnOrd")

#: Separator for an inline run-property annotation. U+FDD0 is a Unicode
#: noncharacter: it cannot occur in real text, so an annotation is never
#: confusable with content.
RUN_PROP_MARK = "﷐"

#: ktptWs / ktptBaseWs -- the two integer text properties whose value is a
#: writing-system handle (FwTextPropType).
_WS_INT_PROPS = {1: "ws", 16: "baseWs"}


class FieldReaderError(CensusContractError):
    """The reader could not read a field as specified. A harness defect, never
    a measurement: the caller records the class as unreadable with this text
    (``fieldplane.gather_field_plane_side`` does)."""


class UnknownCellarTypeError(FieldReaderError):
    """A field's CellarPropertyType is outside the 16 the probe measured."""


@dataclass(frozen=True)
class FieldInfo:
    """One stored field of one class, from the metadata cache."""

    name: str
    flid: int
    type_code: int
    is_custom: bool = False
    #: True only for the derived ``OwnerPlacement`` key (not a stored field).
    derived: bool = False

    @property
    def type_name(self) -> str:
        return SCHEMA_TYPE_NAMES[self.type_code]


@dataclass(frozen=True)
class ClassSchema:
    """Every stored, non-virtual field of one class, keyed by NAME."""

    cls: str
    fields: Mapping  # name -> FieldInfo, in MDC order

    @property
    def field_names(self) -> frozenset:
        return frozenset(self.fields)

    def field_types(self) -> dict:
        return {n: f.type_name for n, f in self.fields.items()}

    def custom_fields(self) -> tuple:
        return tuple(sorted(n for n, f in self.fields.items() if f.is_custom))


# ===========================================================================
# TEXT-PROPERTY AND ITsString RENDERING (pure; duck-typed over LCM objects)
# ===========================================================================

class _TagResolver:
    """``handle -> language tag``: the project's own map first, then an optional
    fallback (the writing-system factory) for a handle the project list omits.
    ``.get`` returns None for a handle neither can resolve."""

    def __init__(self, handle_to_tag: Mapping,
                 fallback: Optional[Callable[[int], Optional[str]]] = None) -> None:
        self._map = {int(k): str(v) for k, v in handle_to_tag.items()}
        self._fallback = fallback

    def get(self, handle: int) -> Optional[str]:
        hit = self._map.get(handle)
        if hit is None and self._fallback is not None:
            got = self._fallback(handle)
            if got:
                hit = self._map[handle] = str(got)
        return hit


def _resolve_ws(handle: int, handle_to_tag: Mapping, where: str) -> str:
    if handle <= 0:
        # Magic ws id (-1..-4): never seen inside a run in the measured corpora.
        # Kept as an explicit marker rather than dropped or guessed.
        return "magic:%d" % handle
    tag = handle_to_tag.get(handle)
    if tag is None:
        raise FieldReaderError(
            "[T045i] writing-system handle %d in %s resolves to no language tag "
            "in its own project; a handle is per-project, so passing it "
            "through would compare two different writing systems" % (handle, where))
    return tag


#: ``FwTextPropType.ktptObjectData`` -- the str property an ORC run carries (a
#: link / embedded-object reference). Measured live (Ejagham Mini, CmCell
#: cc15dfa6-...): its payload is ONE kodt type char plus the target GUID as raw
#: bytes packed into UTF-16 code units, so it can contain a lone surrogate.
KTPT_OBJECT_DATA = 6


def _direct_str_prop(props, i: int) -> tuple:
    """``(value, tpt)`` by the plain call. ONLY for duck-typed fakes: on a real
    ``TsTextProps`` this call HARD-CRASHES the process (an uncatchable
    ``System.NullReferenceException`` inside ``Python.Runtime.MethodBinder``)
    whenever the value is not marshalable to a Python str (see
    ``lcm_str_prop``). The live reader never uses it."""
    val, tpt = props.GetStrProp(i)
    return val, int(tpt)


def lcm_str_prop(props, i: int) -> tuple:
    """``(value, tpt)`` for str property *i* of a REAL ``TsTextProps``, without
    the crashing call.

    ROOT CAUSE (cycle 14, read-only on Ejagham Mini). ``CmCell.Contents`` is a
    plain String whose second run is an ORC (``Matches <U+FFFC>``). The run's
    ``ktptObjectData`` value holds binary GUID bytes as UTF-16 units and
    contains an unpaired surrogate, which pythonnet cannot decode. Called
    directly, ``props.GetStrProp(i)`` (``string GetStrProp(int, out int)``)
    dies with an uncatchable NullReferenceException; ``GetStrPropValue(tpt)``
    raises a catchable ``UnicodeDecodeError``. ``sda.get_StringProp`` is fine
    (the cycle-13 attribution to it was loose).

    FIX. Invoke ``GetStrProp`` through reflection, where the same failure is a
    catchable ``UnicodeDecodeError`` and the ``out`` tpt is still filled in.
    For ``ktptObjectData`` the value is rendered from the typed GUID API
    (``TsStringUtils.GetGuidFromProps``) as ``"odt<N>:<guid>"`` whether or not
    it was decodable, so one logical link never renders two ways. Any OTHER
    undecodable property raises: never skipped.
    """
    from System import Array, Int32, Object  # noqa: PLC0415 -- lazy CLR
    method = props.GetType().GetMethod("GetStrProp")
    args = Array[Object]([Int32(i), Int32(0)])
    value, failure = None, None
    try:
        value = method.Invoke(props, args)
    except UnicodeDecodeError as exc:
        failure = exc
    tpt = int(args[1])
    plain = "" if value is None else str(value)
    if tpt == KTPT_OBJECT_DATA:
        from SIL.LCModel.Core.Text import TsStringUtils  # noqa: PLC0415
        try:
            guid, odt = TsStringUtils.GetGuidFromProps(props, None)
            text = str(guid).lower()
        except Exception as exc:  # noqa: BLE001 -- explicit paths below
            if failure is None:
                return plain, tpt
            raise FieldReaderError(
                "[T045i] str property %d (ktptObjectData) is undecodable and "
                "carries no typed GUID: %s" % (i, exc)) from exc
        if text and text != "00000000-0000-0000-0000-000000000000":
            return "odt%d:%s" % (int(odt), text), tpt
    if failure is not None:
        raise FieldReaderError(
            "[T045i] text property %d of a run could not be decoded to a "
            "string and has no typed rendering (tpt %d): %s. Refusing to "
            "skip it." % (i, tpt, failure)) from failure
    return plain, tpt


def _props_items(props, handle_to_tag: Mapping, where: str, str_prop=None) -> dict:
    """``{key: value-string}`` for every int and str property of a
    ITsTextProps. Writing-system handles are translated to tags.

    ``str_prop(props, i) -> (value, tpt)`` reads one str property; the default
    is the plain call (fakes). The live reader passes ``lcm_str_prop``."""
    read_str = str_prop or _direct_str_prop
    out: dict = {}
    for i in range(int(props.IntPropCount)):
        val, tpt, var = props.GetIntProp(i)
        tpt, val, var = int(tpt), int(val), int(var)
        if tpt in _WS_INT_PROPS:
            # Handle -> the project's OWN tag only; NOT mapped source -> target.
            # See ``ts_to_value``'s WS-MAPPING CAVEAT.
            out[_WS_INT_PROPS[tpt]] = _resolve_ws(val, handle_to_tag, where)
        else:
            # The variation is part of the value: 10 millipoints and 10
            # relative units are different properties.
            out["i%d" % tpt] = str(val) if var == 0 else "%d@%d" % (val, var)
    for i in range(int(props.StrPropCount)):
        val, tpt = read_str(props, i)
        out["s%d" % int(tpt)] = "" if val is None else str(val)
    return out


def _format_props(items: Mapping) -> str:
    return RUN_PROP_MARK + "[" + ";".join(
        "%s=%s" % (k, items[k]) for k in sorted(items)) + "]"


def render_text_props(props, handle_to_tag: Mapping, where: str = "binary",
                      str_prop=None) -> Optional[str]:
    """A Binary field that holds ITsTextProps (``StTxtPara.StyleRules``), as the
    same inline form text runs use. ``None`` in, ``None`` out; an empty
    property set is also ``None`` (nothing stored)."""
    if props is None:
        return None
    items = _props_items(props, handle_to_tag, where, str_prop)
    return _format_props(items) if items else None


def ts_to_value(ts, handle_to_tag: Mapping, *, alt_tag: Optional[str] = None,
                where: str = "string", str_prop=None) -> Optional[str]:
    """An ITsString as the plain text the comparison rules read, with every
    non-trivial run property rendered inline (see the module docstring).

    ``alt_tag`` is the alternative's own language tag for a multistring slot;
    for a plain String field it is None and the string's own first-run writing
    system plays that role. A run whose only property is that writing system
    is plain text. ``None`` and a Length-0 string both mean ABSENT.

    WS-MAPPING CAVEAT (QC cycle 13 P1-2). Only the ALTERNATIVE-level tag
    (``alt_tag``) goes through the writing-system mapping. A run whose own
    ``ws=`` / ``baseWs=`` differs from that tag is annotated inline with the
    SOURCE project's tag, verbatim, bypassing the mapping (``_props_items``
    translates handles to tags per project, never source -> target). Harmless
    under ``WS_MODE_FULL`` (tag identity); under any other mode or a
    non-identity mapping it would compare the source's inline tag to the
    target's unmapped one. ``fieldplane.compare_field`` therefore REFUSES (a
    counted, published ``NOT_COMPARED_INLINE_WS`` refusal) such a value when
    the mapping is not full + identity.
    """
    if ts is None or int(ts.Length) == 0:
        return None
    runs = []
    for i in range(int(ts.RunCount)):
        text = str(ts.get_RunText(i))
        items = _props_items(ts.get_Properties(i), handle_to_tag, where, str_prop)
        runs.append((text, items))
    home = alt_tag
    if home is None:
        home = runs[0][1].get("ws")
    parts = []
    for text, items in runs:
        residual = dict(items)
        if residual.get("ws") == home:
            residual.pop("ws")
        parts.append(text + (_format_props(residual) if residual else ""))
    return "".join(parts)


def string_to_value(ts, handle_to_tag: Mapping, *, where: str = "string",
                    str_prop=None) -> Optional[dict]:
    """A String-typed field as a ONE-alternative multistring ``{tag: text}``,
    keyed by the language tag of the string's first run. ``None`` when absent.
    A string with no ws property on its first run is keyed ``""``."""
    if ts is None or int(ts.Length) == 0:
        return None
    first = _props_items(ts.get_Properties(0), handle_to_tag, where,
                         str_prop).get("ws", "")
    return {first: ts_to_value(ts, handle_to_tag, alt_tag=first, where=where,
                               str_prop=str_prop)}


# ===========================================================================
# THE READER
# ===========================================================================

class FieldReader:
    """Read every stored field of any class from one open project.

    Construct directly with injected callables (tests), or via
    ``from_project`` (live). ``mdc`` is an ``IFwMetaDataCacheManaged``; ``sda``
    the ``DomainDataByFlid``.

    * ``type_filter_all`` -- ``int(CellarPropertyTypeFilter.All)``.
    * ``handle_to_tag`` -- ``{handle: language tag}`` for the project's writing
      systems; ``resolve_handle(handle) -> tag | None`` is the fallback for a
      handle outside it.
    * ``guid_of_hvo(hvo) -> str`` and ``hvo_of_guid(guid) -> int``.
    * ``read_gendate(hvo, field_name)`` -- the object-model GenDate read.
    """

    def __init__(self, mdc, sda, *, type_filter_all: int,
                 handle_to_tag: Mapping,
                 guid_of_hvo: Callable[[int], str],
                 hvo_of_guid: Callable[[str], int],
                 read_gendate: Callable[[int, str], Optional[dict]],
                 resolve_handle: Optional[Callable[[int], Optional[str]]] = None,
                 str_prop: Optional[Callable] = None,
                 ) -> None:
        self._mdc = mdc
        self._sda = sda
        self._filter_all = int(type_filter_all)
        self._handle_to_tag = _TagResolver(handle_to_tag, resolve_handle)
        self._guid_of_hvo = guid_of_hvo
        self._hvo_of_guid = hvo_of_guid
        self._read_gendate = read_gendate
        #: reads one run str property -- ``lcm_str_prop`` live (never the
        #: crashing direct call), the plain call only for injected fakes.
        self._str_prop = str_prop
        self._schemas: dict = {}
        self._guid_memo: dict = {}
        #: owning flid -> (field name, type name), for ``owner_structure``.
        self._owning_field_memo: dict = {}
        self._owning_flid_ok = False
        self.reads = 0

    # -- construction --------------------------------------------------------

    @classmethod
    def from_project(cls, proj) -> "FieldReader":
        """The live reader over an ALREADY-OPEN ``flexicon.FLExProject``. Opens
        nothing and calls nothing that writes: metadata reads and typed
        ``DomainDataByFlid`` reads only."""
        import System  # noqa: PLC0415 -- lazy: no CLR at module load
        import SIL.LCModel as lcm  # noqa: PLC0415
        from SIL.LCModel.Infrastructure import IFwMetaDataCacheManaged  # noqa: PLC0415
        from SIL.LCModel.Core.Cellar import CellarPropertyTypeFilter  # noqa: PLC0415

        mdc = IFwMetaDataCacheManaged(proj.Cache.MetaDataCacheAccessor)
        sda = proj.Cache.DomainDataByFlid
        repo = proj.project.ServiceLocator.GetService(lcm.ICmObjectRepository)
        wsm = proj.Cache.ServiceLocator.WritingSystemManager
        handle_to_tag = {int(w.Handle): str(w.Id) for w in wsm.WritingSystems}
        wsf = proj.Cache.WritingSystemFactory

        def resolve_handle(handle: int):
            try:
                return str(wsf.GetStrFromWs(int(handle)) or "") or None
            except Exception:  # noqa: BLE001 -- unresolvable -> the caller raises
                return None

        def guid_of_hvo(hvo: int) -> str:
            return str(repo.GetObject(int(hvo)).Guid).lower()

        def hvo_of_guid(guid: str) -> int:
            return int(repo.GetObject(System.Guid(str(guid))).Hvo)

        def read_gendate(hvo: int, field_name: str):
            obj = repo.GetObject(int(hvo))
            iface = getattr(lcm, "I" + obj.ClassName)
            gd = getattr(iface(obj), field_name)
            return _gendate_value(gd)

        return cls(mdc, sda, type_filter_all=int(CellarPropertyTypeFilter.All),
                   handle_to_tag=handle_to_tag, guid_of_hvo=guid_of_hvo,
                   hvo_of_guid=hvo_of_guid, read_gendate=read_gendate,
                   resolve_handle=resolve_handle, str_prop=lcm_str_prop)

    # -- schema --------------------------------------------------------------

    def schema(self, cls: str) -> ClassSchema:
        """Every stored non-virtual field of *cls*, cached per class. An
        unknown class, or one that enumerates to nothing, raises (FR-051: an
        unenumerable class is not an empty one)."""
        hit = self._schemas.get(cls)
        if hit is not None:
            return hit
        mdc = self._mdc
        try:
            clid = int(mdc.GetClassId(cls))
        except Exception as exc:  # noqa: BLE001 -- exact LCM exception varies
            raise FieldReaderError(
                "[FR-051] the metadata cache has no class %r: %s" % (cls, exc)) from exc
        if not clid:
            raise FieldReaderError(
                "[FR-051] GetClassId(%r) returned a falsy class id" % (cls,))
        fields: dict = {}
        for flid in mdc.GetFields(clid, True, self._filter_all):
            flid = int(flid)
            if mdc.get_IsVirtual(flid):
                continue
            name = str(mdc.GetFieldName(flid))
            code = int(mdc.GetFieldType(flid))
            if code not in CELLAR_TYPE_NAMES:
                raise UnknownCellarTypeError(
                    "[T045i] %s.%s (flid %d) has CellarPropertyType %d, outside "
                    "the 16 types this reader was measured against (%s). It is "
                    "NOT skipped: a silently dropped field is a silently "
                    "unmeasured one" % (cls, name, flid, code,
                                        ", ".join(sorted(CELLAR_TYPE_NAMES.values()))))
            if name in fields:
                raise FieldReaderError(
                    "[T045i] %s declares field name %r twice" % (cls, name))
            fields[name] = FieldInfo(name=name, flid=flid, type_code=code,
                                     is_custom=bool(mdc.IsCustom(flid)))
        if not fields:
            raise FieldReaderError(
                "[FR-051] no stored fields could be enumerated for class %r; "
                "the census refuses to report coverage it did not measure" % (cls,))
        if DERIVED_PLACEMENT_FIELD in fields:
            raise FieldReaderError(
                "[T045i] %s already has a stored field named %r, which this "
                "reader reserves for the derived placement key"
                % (cls, DERIVED_PLACEMENT_FIELD))
        fields[DERIVED_PLACEMENT_FIELD] = FieldInfo(
            name=DERIVED_PLACEMENT_FIELD, flid=0, type_code=CPT_DERIVED_PLACEMENT,
            derived=True)
        schema = ClassSchema(cls=cls, fields=fields)
        self._schemas[cls] = schema
        return schema

    # -- values --------------------------------------------------------------

    def _guid(self, hvo: int) -> Optional[str]:
        if not hvo:
            return None
        hit = self._guid_memo.get(hvo)
        if hit is None:
            hit = self._guid_of_hvo(hvo)
            self._guid_memo[hvo] = hit
        return hit

    def _read(self, hvo: int, cls: str, f: FieldInfo):
        sda = self._sda
        code = f.type_code
        where = "%s.%s" % (cls, f.name)
        if code == CPT_DERIVED_PLACEMENT:
            owner, owning_field = self._placement(hvo, cls)
            if owner is None:
                return None
            return {"owner": owner, "field": owning_field}
        if code == CPT_BOOLEAN:
            return bool(sda.get_BooleanProp(hvo, f.flid))
        if code == CPT_INTEGER:
            return int(sda.get_IntProp(hvo, f.flid))
        if code == CPT_TIME:
            return int(sda.get_TimeProp(hvo, f.flid))
        if code == CPT_GUID:
            return str(sda.get_GuidProp(hvo, f.flid)).lower()
        if code == CPT_GENDATE:
            return self._read_gendate(hvo, f.name)
        if code == CPT_BINARY:
            raw = sda.get_UnknownProp(hvo, f.flid)
            if raw is not None and not hasattr(raw, "IntPropCount"):
                raise FieldReaderError(
                    "[T045i] %s is Binary but its payload (%s) is not an "
                    "ITsTextProps, the only binary content measured on the "
                    "roster; refusing to guess a decoding"
                    % (where, type(raw).__name__))
            return render_text_props(raw, self._handle_to_tag, where,
                                     self._str_prop)
        if code == CPT_STRING:
            return string_to_value(sda.get_StringProp(hvo, f.flid),
                                   self._handle_to_tag, where=where,
                                   str_prop=self._str_prop)
        if code == CPT_UNICODE:
            val = sda.get_UnicodeProp(hvo, f.flid)
            return None if val is None or str(val) == "" else str(val)
        if code in (CPT_MULTISTRING, CPT_MULTIUNICODE):
            out: dict = {}
            ms = sda.get_MultiStringProp(hvo, f.flid)
            for i in range(int(ms.StringCount)):
                ts, handle = ms.GetStringFromIndex(i)
                tag = _resolve_ws(int(handle), self._handle_to_tag, where)
                text = ts_to_value(ts, self._handle_to_tag, alt_tag=tag, where=where,
                                   str_prop=self._str_prop)
                if text is not None:
                    out[tag] = text
            return out
        if code in (CPT_OWNING_ATOM, CPT_REFERENCE_ATOM):
            return self._guid(int(sda.get_ObjectProp(hvo, f.flid)))
        if code in (CPT_OWNING_COLLECTION, CPT_REFERENCE_COLLECTION,
                    CPT_OWNING_SEQUENCE, CPT_REFERENCE_SEQUENCE):
            n = int(sda.get_VecSize(hvo, f.flid))
            guids = [self._guid(int(sda.get_VecItem(hvo, f.flid, i)))
                     for i in range(n)]
            if code in (CPT_OWNING_COLLECTION, CPT_REFERENCE_COLLECTION):
                return frozenset(guids)
            return guids
        raise UnknownCellarTypeError(  # unreachable: schema() already refused
            "[T045i] %s: no reader for CellarPropertyType %d" % (where, code))

    def read_object(self, cls: str, guid: str) -> dict:
        """``{field name: value}`` for EVERY stored field of *cls* -- the key set
        is exactly ``schema(cls).field_names``, whether or not the object has a
        value for a field (an absent value is ``None``/empty, never a missing
        key). Any read failure is re-raised naming class, field and guid."""
        schema = self.schema(cls)
        hvo = self._hvo_of_guid(guid)
        out: dict = {}
        for name, f in schema.fields.items():
            try:
                out[name] = self._read(hvo, cls, f)
            except FieldReaderError:
                raise
            except Exception as exc:  # noqa: BLE001 -- attributable, never silent
                raise FieldReaderError(
                    "[T045i] reading %s.%s (%s, flid %d) of %s raised %s: %s"
                    % (cls, name, f.type_name, f.flid, guid,
                       type(exc).__name__, exc)) from exc
            self.reads += 1
        return out

    def read_fields(self, cls: str, guid: str, names) -> dict:
        """``{field name: value}`` for ONLY the named stored fields of *cls*.

        T073: the template-furniture extraction reads a handful of fields of
        7,938 CmDomainQ and 1,785 CmSemanticDomain objects; ``read_object``
        would read every field of each. Same reads, same failure behaviour
        (re-raised naming class, field and guid), and counted in ``reads``.
        A name the class does not store raises ``FieldReaderError`` -- it is
        never returned as an absent value."""
        schema = self.schema(cls)
        hvo = self._hvo_of_guid(guid)
        out: dict = {}
        for name in names:
            f = schema.fields.get(name)
            if f is None or f.derived:
                raise FieldReaderError(
                    "[T073] %s has no stored field %r (stored: %s)"
                    % (cls, name, ", ".join(sorted(schema.fields))))
            try:
                out[name] = self._read(hvo, cls, f)
            except FieldReaderError:
                raise
            except Exception as exc:  # noqa: BLE001 -- attributable, never silent
                raise FieldReaderError(
                    "[T073] reading %s.%s (%s, flid %d) of %s raised %s: %s"
                    % (cls, name, f.type_name, f.flid, guid,
                       type(exc).__name__, exc)) from exc
            self.reads += 1
        return out

    def field_source(self, cls: str, guid: str) -> tuple:
        """The ``(model_fields, values)`` pair ``census.census_fields`` takes.
        ``model_fields`` is the class's full stored field set."""
        return self.schema(cls).field_names, self.read_object(cls, guid)

    #: ``CmObject.Owner`` -- the one structural flid the base-field list does not
    #: carry (Owner is an atomic reference, not a stored scalar). Measured live:
    #: ``get_ObjectProp(hvo, 103)`` returns the owner's hvo, 0 when unowned.
    _OWNER_FLID = 103

    def _placement(self, hvo: int, cls: str) -> tuple:
        owner = int(self._sda.get_ObjectProp(hvo, self._OWNER_FLID))
        if not owner:
            return None, None
        flid = int(self._sda.get_IntProp(
            hvo, self.schema(cls).fields["OwningFlid"].flid))
        return self._guid(owner), str(self._mdc.GetFieldName(flid))

    def owner_placement(self, cls: str, guid: str) -> tuple:
        """``(owner GUID, owning field NAME)`` -- ``(None, None)`` if unowned."""
        return self._placement(self._hvo_of_guid(guid), cls)

    #: ``CmObject.OwningFlid`` -- the base field every class carries (module
    #: docstring: Guid 101, ClassID 102, OwningFlid 104, OwnOrd 105). Used by
    #: ``owner_structure`` only, and only after ``_check_owning_flid`` has
    #: confirmed the metadata cache names it so.
    _OWNING_FLID_FLID = 104

    def _check_owning_flid(self) -> None:
        """Confirm, once, that flid 104 IS ``OwningFlid`` in this project's
        metadata cache. ``owner_structure`` must not go through ``schema(cls)``
        to find it (see there), so the constant is verified rather than
        trusted; a cache that disagrees raises, and the caller then records
        the object as unread -- never a guessed owner."""
        if self._owning_flid_ok:
            return
        name = str(self._mdc.GetFieldName(self._OWNING_FLID_FLID))
        if name != "OwningFlid":
            raise FieldReaderError(
                "[T072] flid %d is %r in this metadata cache, not 'OwningFlid'; "
                "refusing to read an owning field through it"
                % (self._OWNING_FLID_FLID, name))
        self._owning_flid_ok = True

    def owner_structure(self, cls: str, guid: str) -> tuple:
        """``(owner GUID, owning field NAME, owning field TYPE name)`` -- all
        ``None`` if unowned. The type name is the ``CellarPropertyType`` member
        (``"OwningAtom"`` ...), or ``None`` for a type outside the 16 this
        reader was measured against (the caller can then establish nothing
        from it, which is the honest outcome).

        STRUCTURE ONLY (T072; rule R7). This is what ``fieldplane``'s owner
        index is built from, for EVERY object of the project -- including the
        OUT-of-scope classes (LangProject, LexDb ...) an in-scope object hangs
        off. R7 says an OUT class is "listed, not compared": none of its stored
        payload fields is read here. Two structural facts are read, both of
        the base ``CmObject`` -- the owner (flid 103) and the owning flid --
        and the owning field's name and type are metadata. It deliberately
        does NOT call ``schema(cls)``: that enumerates the class's payload
        fields and RAISES on a class holding a type outside the measured 16,
        which an OUT class may. It is not counted in ``reads`` (the count of
        stored-field reads) for the same reason. *cls* is accepted for
        symmetry with ``owner_placement`` and for the caller's diagnostics.
        """
        self._check_owning_flid()
        hvo = self._hvo_of_guid(guid)
        owner = int(self._sda.get_ObjectProp(hvo, self._OWNER_FLID))
        if not owner:
            return None, None, None
        flid = int(self._sda.get_IntProp(hvo, self._OWNING_FLID_FLID))
        hit = self._owning_field_memo.get(flid)
        if hit is None:
            hit = (str(self._mdc.GetFieldName(flid)),
                   CELLAR_TYPE_NAMES.get(int(self._mdc.GetFieldType(flid))))
            self._owning_field_memo[flid] = hit
        return (self._guid(owner),) + hit


def _gendate_value(gd) -> Optional[dict]:
    """A ``SIL.LCModel.Core.Text.GenDate`` struct as a plain dict, ``None`` when
    empty. ``Precision`` is rendered by NAME, not ordinal (FR-078: the raw enum
    ordinal is not portable across host versions)."""
    if gd.IsEmpty:
        return None
    return {"Year": int(gd.Year), "Month": int(gd.Month), "Day": int(gd.Day),
            "Precision": str(gd.Precision), "IsAD": bool(gd.IsAD)}
