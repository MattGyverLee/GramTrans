"""Feature 029 (Sense Pictures) -- reproduce a copied sense's owned pictures.

Closes the 024-census `DROP_REPORTED` gap for `LexSense.PicturesOS`: when a
sense is copied by the STEMS/AFFIXES transfer, reproduce each owned `CmPicture`
(caption/description multistrings + layout scalars, in source order) **and**
copy its backing image asset into the target project's `LinkedFiles` picture
folder so the picture displays -- all under 024's never-silent guarantee.

Two public entry points, mirroring the 028
`owned.reproduce_moaffix_msenv_data` / `_plan_moaffix_msenv_decisions` pair:

- ``reproduce_sense_pictures(...)`` -- the Move leg (writes target + files).
- ``plan_sense_picture_decisions(...)`` -- its read-only Preview twin
  (Principle III): the same ADD/LINK decision + identical drop set, by
  construction, computed without writing anything or copying any file.

Structure decision (plan.md): this is a NEW module, separate from the
object-graph modules (`categories.py`/`owned.py`), because the novel concern
is **filesystem/asset** logic -- content hashing, `LinkedFiles` path
resolution, collision renaming, missing-file handling. That I/O is isolated
here so the whole feature is unit-testable host-free: the asset-copy seam is a
faked ``ctx.target_handle.Senses`` (a stubbed ``AddPicture``/``RenamePicture``)
plus real temp files for the hash/collision logic.

flexicon surface (live-confirmed via FLExToolsMCP on `Ejagham Mini`, R2/R3):
- ``project.Senses.AddPicture(sense, image_path, caption, wsHandle) -> ICmPicture``
  copies the image into the target LinkedFiles/Pictures folder and wires the
  ``CmFile`` in one call; raises ``FP_ParameterError`` if the file is absent
  (so the missing-binary case routes through the raw-factory fallback, R5) and
  sets only the caption (so layout scalars are set on the returned picture
  afterward, R2 sub-question c).
- ``project.Senses.RenamePicture(picture, new_filename) -> str`` for the
  de-duplicated collision copy (R3).
- ``project.GetLinkedFilesDir() -> str`` resolves each project's LinkedFiles
  root (source path resolution + target collision scan).

Module posture (contract G7): every per-picture / per-file failure is caught
and reported via a ``DroppedItemRecord`` -- this module MUST never raise.
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tempfile

_log = logging.getLogger("gramtrans.Lib.pictures")

if __package__:
    from .models import (
        dropped_identity as _dropped_identity,
        DroppedItemRecord, GrammarCategory, ReferenceAction,
        ReferenceDecisionRecord, Skip, SkipReason,
    )
    from . import references as _references
    from . import owned as _owned
    from .verified_write import (
        verified_add, verified_setattr, verified_setattr_or_raise,
        verified_set_string_or_raise,
    )
else:  # pragma: no cover - exercised only under the FlexTools sys.path convention
    from models import (  # type: ignore
        dropped_identity as _dropped_identity,
        DroppedItemRecord, GrammarCategory, ReferenceAction,
        ReferenceDecisionRecord, Skip, SkipReason,
    )
    import references as _references  # type: ignore
    import owned as _owned  # type: ignore
    from verified_write import (  # type: ignore
        verified_add, verified_setattr, verified_setattr_or_raise,
        verified_set_string_or_raise,
    )


# The five layout scalars carried verbatim (data-model.md / research R1). Enum
# and Int32 values copy directly (no WS mapping); `Caption`/`Description` are
# multistrings copied ws-mapped (see `_copy_picture_multistrings`).
_LAYOUT_SCALARS = (
    "LayoutPos", "LocationMin", "LocationMax", "LocationRangeType", "ScaleFactor",
)
_MULTISTRING_FIELDS = ("Caption", "Description")

_FIELD_NAME = "PicturesOS"
_OWNER_KIND = "LexSense"


# ============================================================================
# Casts (live host: the MCP-confirmed `requires_cast` for all 13 ICmPicture /
# 6 ICmFile props; host-free pass-through for the unit-test fakes -- same idiom
# as `owned._cast_moaffix_allomorph` / `transfer._cast_existing_to_*`).
# ============================================================================

def _cast_picture(obj):
    try:
        from SIL.LCModel import ICmPicture
        return ICmPicture(obj)
    except Exception:
        return obj


def _cast_file(obj):
    try:
        from SIL.LCModel import ICmFile
        return ICmFile(obj)
    except Exception:
        return obj


# ============================================================================
# Never-silent report helper (same dedup identity key as
# `categories._append_dropped_once` / `owned._append_dropped`).
# ============================================================================

def _dropped_key(record) -> tuple:
    return _dropped_identity(record)


def _append_dropped(dropped, record, ctx=None) -> None:
    """Append one drop record, or sink a run-report Skip when only exec_skips
    is wired (issue #404 / #138).

    Issue #743: precedence is ``context._dropped`` → ``context._exec_skips`` →
    local ``dropped`` (mirror ``_report_nc_segments_drop``) so throwaway
    ``dropped=[]`` cannot hide harness skips."""
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        key = _dropped_key(record)
        for existing in wired_dropped:
            if _dropped_key(existing) == key:
                return
        wired_dropped.append(record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        cat = getattr(ctx, "_closure_category", None) or GrammarCategory.STEMS
        guid_for_skip = (record.owner_guid or record.item_guid or "").lower()
        item_label = record.item_name or (
            str(record.item_guid)[:8] if record.item_guid else "?")
        exec_skips.append(Skip(
            category=cat,
            source_guid=guid_for_skip,
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=f"{record.field_name}: {item_label} — {record.reason}",
        ))
        return
    if dropped is not None:
        key = _dropped_key(record)
        for existing in dropped:
            if _dropped_key(existing) == key:
                return
        dropped.append(record)


# ============================================================================
# Small read helpers (host-free; SIL-optional).
# ============================================================================

def _source_handle(ctx):
    return getattr(ctx, "source_handle", None) if ctx is not None else None


def _target_handle(ctx):
    return getattr(ctx, "target_handle", None) if ctx is not None else None


def _guid_str(obj) -> str:
    try:
        return _references._guid_str(obj)
    except Exception:
        return ""


def _picture_owner_label(src_sense) -> str:
    try:
        return _references._item_label(src_sense) or ""
    except Exception:
        return ""


def _read_text(tss) -> str:
    """`.Text` off an ITsString (live) or a plain str (offline fakes), never
    the `***` empty placeholder."""
    text = getattr(tss, "Text", tss)
    if text is None or text == "***":
        return ""
    return text


def _best_multistring_text(multistr, source_handle) -> str:
    """Best non-empty alternative of a source multistring, read across the
    source project's writing-system handles. "" when none / unreadable."""
    if multistr is None:
        return ""
    try:
        for ws in source_handle.WritingSystems.GetAll():
            text = _read_text(multistr.get_String(ws.Handle))
            if text:
                return text
    except (AttributeError, TypeError):
        pass
    return ""


def _picture_label(src_pic, ctx) -> str:
    """Best-effort display label for a picture -- its caption, else "" (a
    `CmPicture` has no `.Name`)."""
    return _best_multistring_text(
        getattr(src_pic, "Caption", None), _source_handle(ctx))


def _report_picture_dropped(dropped, src_sense, src_pic, reason, ctx=None) -> None:
    _append_dropped(dropped, DroppedItemRecord(
        owner_kind=_OWNER_KIND,
        owner_guid=_guid_str(src_sense),
        owner_label=_picture_owner_label(src_sense),
        field_name=_FIELD_NAME,
        item_name=_picture_label(src_pic, ctx),
        item_guid=_guid_str(src_pic),
        reason=reason,
    ), ctx)


def _report_picture_write_failed(dropped, ctx, src_sense, src_pic,
                                 field_name, reason) -> None:
    """Route one verified-write WRITE_FAILED to dropped/exec_skips.

    Same owner/item identity as `_report_picture_dropped`, but a DISTINCT
    `field_name` per failed sub-write (`PicturesOS.LayoutPos`,
    `PicturesOS.InternalPath`, ...): the dedup identity is
    `(owner_guid, field_name, item_guid)`, so reusing plain `PicturesOS`
    would let a missing-binary/rename record for the same picture swallow
    the WRITE_FAILED (or vice versa). Category follows this module's
    convention via `_append_dropped`: `ctx._closure_category` or STEMS."""
    _append_dropped(dropped, DroppedItemRecord(
        owner_kind=_OWNER_KIND,
        owner_guid=_guid_str(src_sense),
        owner_label=_picture_owner_label(src_sense),
        field_name=field_name,
        item_name=_picture_label(src_pic, ctx),
        item_guid=_guid_str(src_pic),
        reason=reason,
    ), ctx)


# Per-picture report sink stashed on ctx by `_reproduce_one_picture`:
# (dropped, src_sense, src_pic). The raw-create helpers below take the sink
# as optional kwargs; when a caller does not pass them (the historical
# `_create_picture_raw(ctx, new_sense, path, ...)` shape), they fall back
# to this stash so the WRITE_FAILED still reaches the right owner/item.
_SINK_KEY = "_picture_write_sink"


def _resolve_picture_sink(ctx, dropped, src_sense, src_pic):
    stash = getattr(ctx, _SINK_KEY, None) if ctx is not None else None
    if stash is not None:
        s_dropped, s_sense, s_pic = stash
        if dropped is None:
            dropped = s_dropped
        if src_sense is None:
            src_sense = s_sense
        if src_pic is None:
            src_pic = s_pic
    return dropped, src_sense, src_pic


# ============================================================================
# Object-graph copy (US1): caption/description ws-mapped + layout scalars.
# ============================================================================

def _copy_picture_multistrings(src_pic, new_pic, ctx) -> None:
    """Copy `Caption`/`Description` across all writing systems, ws-mapped, via
    024's `categories._copy_multistrings_ws_mapped` (source->target handle
    translation). Lazy import to avoid a module load-order cycle."""
    source = _source_handle(ctx)
    target = _target_handle(ctx)
    if source is None or target is None:
        return
    ws_map = getattr(ctx, "_ws_map", None)
    if __package__:
        from . import categories as _categories
    else:  # pragma: no cover
        import categories as _categories  # type: ignore
    try:
        _categories._copy_multistrings_ws_mapped(
            src_pic, new_pic, _MULTISTRING_FIELDS,
            source=source, target=target, ws_map=ws_map)
    except (AttributeError, TypeError):
        pass


def _copy_layout_scalars(src_pic, new_pic, dropped=None, ctx=None,
                         src_sense=None) -> None:
    """Copy the five layout scalars (enum/Int32) verbatim -- cast both sides to
    `ICmPicture` on the live host (pass-through offline)."""
    dropped, src_sense, src_pic = _resolve_picture_sink(
        ctx, dropped, src_sense, src_pic)
    src = _cast_picture(src_pic)
    dst = _cast_picture(new_pic)
    for name in _LAYOUT_SCALARS:
        try:
            value = getattr(src, name)
        except (AttributeError, TypeError):
            continue
        # R6 scalar: same skip-this-scalar posture; a refused or
        # silently-unlanded set is logged + reported, not counted as copied.
        ok, detail = verified_setattr(
            dst, name, value, catch=(AttributeError, TypeError), log=_log)
        if not ok:
            _log.warning(
                "WRITE_FAILED: layout scalar %s not copied -- %s",
                name, detail)
            _report_picture_write_failed(
                dropped, ctx, src_sense, src_pic,
                f"{_FIELD_NAME}.{name}",
                f"WRITE_FAILED: layout scalar {name} not copied -- {detail}")


# ============================================================================
# Idempotency by structural fingerprint (US5, R4): a reproduced `CmPicture`
# carries no source GUID (AddPicture mints a fresh one), so identity is
# (image filename + content hash + caption), scoped to the owning target sense.
# ============================================================================

def _picture_fingerprint(filename, content_hash, caption) -> tuple:
    return (os.path.basename(filename or ""), content_hash or "", caption or "")


def _source_fingerprint(src_pic, source_path, ctx) -> tuple:
    src_file = getattr(src_pic, "PictureFileRA", None)
    internal = getattr(src_file, "InternalPath", None) if src_file else None
    return _picture_fingerprint(
        internal or source_path,
        _content_hash(source_path),
        _best_multistring_text(getattr(src_pic, "Caption", None),
                               _source_handle(ctx)))


def _target_fingerprint(tgt_pic, ctx) -> tuple:
    tgt_file = getattr(tgt_pic, "PictureFileRA", None)
    internal = getattr(tgt_file, "InternalPath", None) if tgt_file else None
    abspath = getattr(tgt_file, "AbsoluteInternalPath", None) if tgt_file else None
    return _picture_fingerprint(
        internal,
        _content_hash(abspath),
        _best_multistring_text(getattr(tgt_pic, "Caption", None),
                               _target_handle(ctx)))


def _target_has_fingerprint(new_sense, fingerprint, ctx) -> bool:
    """True iff a picture with `fingerprint` already exists on `new_sense`
    (idempotency skip -- SC-006). Never raises."""
    try:
        existing = list(getattr(new_sense, "PicturesOS", None) or [])
    except (AttributeError, TypeError):
        return False
    for tgt_pic in existing:
        try:
            if _target_fingerprint(tgt_pic, ctx) == fingerprint:
                return True
        except (AttributeError, TypeError):
            continue
    return False


_ASSET_CACHE_KEY = "_picture_asset_cache"


def _asset_cache(ctx) -> dict:
    """Per-run content-hash -> target-`CmFile` dedup cache (SC-005). Stored on
    `ctx` (mirrors `_copy_set`/`_ws_map`), so an image shared by K pictures is
    copied once and its `CmFile` reused."""
    if ctx is None:
        return {}
    cache = getattr(ctx, _ASSET_CACHE_KEY, None)
    if cache is None:
        cache = {}
        try:
            object.__setattr__(ctx, _ASSET_CACHE_KEY, cache)
        except (AttributeError, TypeError):
            pass
    return cache


_PLANNED_ASSET_HASHES_KEY = "__pictures_planned_asset_hashes__"


def _planned_asset_hashes(resolver_cache) -> set:
    """Preview twin of `_asset_cache`: the run-wide set of source-image content
    hashes already planned for a copy (issue #146). Stored in the Preview
    run's own resolver cache; a call-local set when none is supplied."""
    if not isinstance(resolver_cache, dict):
        return set()
    return resolver_cache.setdefault(_PLANNED_ASSET_HASHES_KEY, set())


def _target_pictures_dir(ctx) -> str:
    """The target project's `LinkedFiles/Pictures` folder, or "" when
    unresolvable. Never raises."""
    target = _target_handle(ctx)
    try:
        root = target.GetLinkedFilesDir()
    except (AttributeError, TypeError):
        return ""
    if not root:
        return ""
    return os.path.join(root, "Pictures")


def _identical_file_in_folder(source_path, folder) -> str:
    """Absolute path of a byte-identical file (content-hash match) in `folder`,
    else "". Read-only; never raises."""
    src_hash = _content_hash(source_path)
    if not src_hash or not folder or not os.path.isdir(folder):
        return ""
    try:
        for name in os.listdir(folder):
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate) and _content_hash(candidate) == src_hash:
                return candidate
    except OSError:
        pass
    return ""


def _target_identical_file(source_path, ctx) -> str:
    """Byte-identical file already in the target Pictures folder, else ""."""
    return _identical_file_in_folder(source_path, _target_pictures_dir(ctx))


def _dedup_name(folder, basename) -> str:
    """A `<stem>_N<ext>` filename not present in `folder` (US3 collision
    de-duplication)."""
    stem, ext = os.path.splitext(basename)
    i = 1
    while True:
        candidate = "%s_%d%s" % (stem, i, ext)
        if not folder or not os.path.exists(os.path.join(folder, candidate)):
            return candidate
        i += 1


def _rename_reason(basename, dedup_name) -> str:
    return ("target already has a different file named %r -- source image "
            "reproduced under the de-duplicated name %r (029-sense-pictures, "
            "R3; pre-existing target file left unchanged)"
            % (basename, dedup_name))


# ---- raw ICmPictureFactory / ICmFileFactory path (dedup reuse + US4 fallback)

def _get_service(ctx, iface_name):
    """Resolve an LCM factory by interface name via `target.GetService`. On a
    live host imports the real interface from `SIL.LCModel`; host-free tests
    serve a fake via `GetService("ICmPictureFactory")` (string key). None when
    unavailable. Never raises."""
    target = _target_handle(ctx)
    getsvc = getattr(target, "GetService", None)
    if getsvc is None:
        return None
    # Typed lookup first (the live host). A lookup that returns None did NOT
    # succeed -- the old code only fell back when the typed attempt RAISED, so
    # a resolver that answers unknown keys with None (every duck-typed fake,
    # and any tolerant locator) silently yielded no factory the moment
    # `SIL.LCModel` became importable in-process. Fall back on None too.
    iface = None
    try:
        import SIL.LCModel as _lcm
        iface = getattr(_lcm, iface_name, None)
    except Exception:  # noqa: BLE001 -- offline: no pythonnet
        iface = None
    if iface is not None:
        try:
            svc = getsvc(iface)
        except Exception:  # noqa: BLE001
            svc = None
        if svc is not None:
            return svc
    try:
        return getsvc(iface_name)
    except Exception:  # noqa: BLE001
        return None


def _append_owned_picture(new_sense, picture, dropped=None, ctx=None,
                          src_sense=None, src_pic=None) -> bool:
    """Own `picture` under `new_sense.PicturesOS`. Returns True iff the Add
    landed (or the plain-list append did); a WRITE_FAILED is logged +
    reported to dropped/exec_skips, never counted as landed. Never raises."""
    dropped, src_sense, src_pic = _resolve_picture_sink(
        ctx, dropped, src_sense, src_pic)
    coll = getattr(new_sense, "PicturesOS", None)
    if coll is None:
        _log.warning(
            "WRITE_FAILED: target sense has no PicturesOS; picture not owned")
        _report_picture_write_failed(
            dropped, ctx, src_sense, src_pic, f"{_FIELD_NAME}.Add",
            "WRITE_FAILED: target sense has no PicturesOS collection; "
            "picture not owned")
        return False
    try:
        ok, detail = verified_add(
            coll, picture, label="PicturesOS", catch=(TypeError,), log=_log)
    except AttributeError:
        # No LCM Add surface (plain list double): append, as before.
        try:
            coll.append(picture)
        except (AttributeError, TypeError) as exc:
            _log.warning("PicturesOS append failed for picture",
                         exc_info=True)
            _report_picture_write_failed(
                dropped, ctx, src_sense, src_pic, f"{_FIELD_NAME}.Add",
                f"WRITE_FAILED: PicturesOS append failed -- "
                f"{type(exc).__name__}: {exc}")
            return False
        return True
    if not ok:
        _log.warning(
            "PicturesOS Add did not land picture: WRITE_FAILED: %s", detail)
        _report_picture_write_failed(
            dropped, ctx, src_sense, src_pic, f"{_FIELD_NAME}.Add",
            f"WRITE_FAILED: PicturesOS Add did not land picture -- {detail}")
    return ok


def _set_cmfile_internal_path(cmfile, internal_path, dropped=None, ctx=None,
                              src_sense=None, src_pic=None) -> None:
    if not internal_path:
        return
    dropped, src_sense, src_pic = _resolve_picture_sink(
        ctx, dropped, src_sense, src_pic)
    try:
        verified_setattr_or_raise(
            _cast_file(cmfile), "InternalPath", internal_path, log=_log)
    except Exception as exc:  # noqa: BLE001 -- G7 never-raise; a .NET NRE here is not
        # AttributeError/TypeError. The caller owns the file first (see
        # _create_picture_raw) so this should not fire, but stay defensive.
        _log.warning(
            "WRITE_FAILED: CmFile InternalPath not set -- %s", exc)
        _report_picture_write_failed(
            dropped, ctx, src_sense, src_pic,
            f"{_FIELD_NAME}.InternalPath",
            f"WRITE_FAILED: CmFile InternalPath not set -- {exc}")


def _own_file_in_pictures_folder(ctx, cmfile, dropped=None,
                                src_sense=None, src_pic=None) -> bool:
    """Best-effort: own a raw-created `CmFile` under the target's Local
    Pictures `CmFolder`, creating that folder if the project has none yet.

    In LibLCM a `CmFile` must live in a `CmFolder` before it can be set as a
    reference (else `SetPictureFileRA` raises `LcmObjectUninitializedException`
    on the unowned file -- same hazard as flexicon #226). A clean target has an
    EMPTY `LangProject.PicturesOC`, so `PicturesOC[0]` is not safe; get-or-create
    the "Local Pictures" folder exactly as flexicon MediaOperations does.
    No-op offline (fakes have no Cache).

    Returns True when the caller may wire `PictureFileRA` (file verified
    owned, or the offline no-op); False when ownership was attempted and
    did not land (R6: a silent Add no-op is logged + reported to
    dropped/exec_skips, and the caller must not assign the still-unowned
    file). Never raises (G7)."""
    dropped, src_sense, src_pic = _resolve_picture_sink(
        ctx, dropped, src_sense, src_pic)
    target = _target_handle(ctx)
    try:
        cache = target.Cache
        lp = cache.LangProject
    except Exception:
        return True  # offline no-op: proceed exactly as before
    owned = False
    try:
        folder = None
        for f in lp.PicturesOC:
            folder = f
            break
        if folder is None:
            from SIL.LCModel import ICmFolderFactory
            from SIL.LCModel.Core.Text import TsStringUtils
            ff = cache.ServiceLocator.GetService(ICmFolderFactory)
            # 033 EXEMPT (deliberate, do not "fix"): this "Local Pictures"
            # CmFolder is a TARGET-SIDE CONTAINER get-or-created to match
            # flexicon MediaOperations -- it is not a transferred object and
            # has no source counterpart whose GUID could be preserved. The
            # GUID invariant covers objects copied from the source.
            folder = ff.Create()
            ok, detail = verified_add(
                lp.PicturesOC, folder, label="PicturesOC",
                catch=Exception, log=_log)
            if not ok:
                _log.warning(
                    "WRITE_FAILED: Local Pictures folder not owned by "
                    "LangProject -- %s; CmFile left unwired", detail)
                _report_picture_write_failed(
                    dropped, ctx, src_sense, src_pic,
                    f"{_FIELD_NAME}.PicturesOC",
                    "WRITE_FAILED: Local Pictures folder not owned by "
                    f"LangProject -- {detail}; CmFile left unwired")
                return False
            ws = cache.DefaultAnalWs
            verified_set_string_or_raise(
                folder.Name, ws,
                TsStringUtils.MakeString("Local Pictures", ws),
                text="Local Pictures", label="CmFolder.Name", log=_log)
        ok, detail = verified_add(
            folder.FilesOC, cmfile, label="FilesOC",
            catch=Exception, log=_log)
        if not ok:
            _log.warning(
                "WRITE_FAILED: CmFile not owned by Pictures folder -- "
                "%s; PictureFileRA left unwired", detail)
            _report_picture_write_failed(
                dropped, ctx, src_sense, src_pic,
                f"{_FIELD_NAME}.FilesOC",
                "WRITE_FAILED: CmFile not owned by Pictures folder -- "
                f"{detail}; PictureFileRA left unwired")
            return False
        owned = True
    except Exception as exc:  # noqa: BLE001 -- G7 never-raise
        if not owned:
            _log.warning(
                "WRITE_FAILED: CmFile ownership failed before landing; "
                "PictureFileRA left unwired", exc_info=True)
            _report_picture_write_failed(
                dropped, ctx, src_sense, src_pic,
                f"{_FIELD_NAME}.FilesOC",
                "WRITE_FAILED: CmFile ownership failed before landing -- "
                f"{type(exc).__name__}: {exc}; PictureFileRA left unwired")
    return owned


def _create_picture_raw(ctx, new_sense, internal_path, existing_file=None,
                        src_pic_guid=None, src_file_guid=None,
                        dropped=None, src_sense=None, src_pic=None):
    """Raw `ICmPictureFactory` create -- wire the new `CmPicture` to
    `existing_file` (dedup reuse, no bytes) or to a fresh `CmFile` whose
    `InternalPath` is `internal_path` (missing-binary fallback, R5). Returns
    the picture, or None when the factory is unavailable. Never raises.

    GUID preservation (feature 033): both the `CmPicture` and its backing
    `CmFile` are TRANSFERRED objects, so each keeps its source GUID via
    `owned._create_owned_via_factory` -- a target object wearing the source
    GUID is recognisably the same object on a later run. Any fallback to a
    minted identity is logged there; it is never silent.

    Every sub-write failure (PicturesOS Add, folder/FilesOC ownership,
    InternalPath, PictureFileRA) is reported to dropped/exec_skips via the
    sink (`dropped`/`src_sense`/`src_pic`, or the ctx stash set by
    `_reproduce_one_picture`); control flow is otherwise unchanged -- the
    picture is still returned so the caller copies caption/layout onto it.
    """
    dropped, src_sense, src_pic = _resolve_picture_sink(
        ctx, dropped, src_sense, src_pic)
    pic_factory = _picture_factory(ctx)
    if pic_factory is None:
        return None
    picture = _owned._create_owned_via_factory(
        pic_factory, src_pic_guid, "CmPicture")
    if picture is None:
        return None
    _append_owned_picture(new_sense, picture, dropped=dropped, ctx=ctx,
                          src_sense=src_sense, src_pic=src_pic)
    cmfile = existing_file
    if cmfile is None:
        file_factory = _file_factory(ctx)
        if file_factory is not None:
            cmfile = _owned._create_owned_via_factory(
                file_factory, src_file_guid, "CmFile")
            if cmfile is not None:
                # Own the CmFile under the Pictures CmFolder BEFORE setting its
                # InternalPath: on a live host, setting InternalPath on an
                # unowned CmFile raises System.NullReferenceException (same
                # ordering hazard as flexicon #226). Ownership must come first.
                # R6: ownership that did not land (silent Add no-op, logged
                # there) must not proceed to InternalPath / PictureFileRA
                # assignment on the still-unowned file.
                if not _own_file_in_pictures_folder(
                        ctx, cmfile, dropped=dropped,
                        src_sense=src_sense, src_pic=src_pic):
                    cmfile = None
                else:
                    _set_cmfile_internal_path(
                        cmfile, internal_path, dropped=dropped, ctx=ctx,
                        src_sense=src_sense, src_pic=src_pic)
    if cmfile is not None:
        # R6 scalar: same never-raise posture; an unlanded wire is
        # logged + reported instead of the picture counting as file-backed.
        ok, detail = verified_setattr(
            _cast_picture(picture), "PictureFileRA", cmfile,
            catch=(AttributeError, TypeError), log=_log)
        if not ok:
            _log.warning(
                "WRITE_FAILED: PictureFileRA not wired -- %s", detail)
            _report_picture_write_failed(
                dropped, ctx, src_sense, src_pic,
                f"{_FIELD_NAME}.PictureFileRA",
                f"WRITE_FAILED: PictureFileRA not wired -- {detail}")
    return picture


def _picture_factory(ctx):
    return _get_service(ctx, "ICmPictureFactory")


def _file_factory(ctx):
    return _get_service(ctx, "ICmFileFactory")


def _add_picture_via_seam(ctx, new_sense, image_path):
    """Happy-path asset-copy + picture-creation seam:
    `target.Senses.AddPicture` creates the `CmPicture`, copies the image into
    the target LinkedFiles/Pictures folder, and wires the `CmFile` in one call.
    Caption is passed as None -- full caption fidelity comes from the
    subsequent ws-mapped multistring copy. Returns the new picture, or None on
    any failure (caller reports)."""
    target = _target_handle(ctx)
    senses = getattr(target, "Senses", None)
    if senses is None:
        return None
    try:
        return senses.AddPicture(new_sense, image_path, None, None)
    except Exception:
        return None


# ============================================================================
# Private asset-copy seam (T005 stubs; filled in by US2-US5).
# ============================================================================

def _content_hash(path) -> str:
    """SHA-256 of the file at `path`, or "" when it cannot be read (missing /
    unreadable). Never raises."""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except (OSError, TypeError):
        return ""


def _intended_internal_path(src_cmfile, source_path) -> str:
    """The portable target `InternalPath` for a picture's image -- the source
    `CmFile.InternalPath` (portable, relative) when set, else
    `Pictures/<basename>`. Used by the missing-binary fallback (R5)."""
    internal = getattr(src_cmfile, "InternalPath", None) if src_cmfile else None
    if internal:
        return internal
    base = os.path.basename(source_path or "")
    return os.path.join("Pictures", base) if base else ""


def _source_status(source_path) -> str:
    """Classify a resolved source image path, read-only (parity between Move and
    Preview by construction, R5/R6):
    - "unresolved" -- no path (no `CmFile` / empty path);
    - "missing"    -- path set but not on disk;
    - "unreadable" -- on disk but cannot be read as a file (content hash "");
    - "ok"         -- on disk and readable.
    """
    if not source_path:
        return "unresolved"
    if not os.path.exists(source_path):
        return "missing"
    if _content_hash(source_path) == "":
        return "unreadable"
    return "ok"


def _missing_reason(intended_path) -> str:
    return ("source image missing on disk -- CmPicture + CmFile wired at the "
            "intended path %r, no bytes copied (029-sense-pictures, R5)"
            % (intended_path or "",))


def _unreadable_reason(source_path) -> str:
    return ("source image unreadable or target folder unwritable (%r) -- "
            "picture not reproduced (029-sense-pictures, R5)"
            % (source_path or "<unresolved>",))


def _source_image_path(src_cmfile, source_handle):
    """Resolve the absolute source image path for a picture's `CmFile` --
    `AbsoluteInternalPath` when set, else `source LinkedFilesRootDir` joined
    with `InternalPath`. Returns "" when unresolvable. Never raises."""
    if src_cmfile is None:
        return ""
    try:
        abspath = getattr(src_cmfile, "AbsoluteInternalPath", None)
        if abspath:
            return abspath
        internal = getattr(src_cmfile, "InternalPath", None)
        if not internal:
            return ""
        root = ""
        try:
            root = source_handle.GetLinkedFilesDir()
        except (AttributeError, TypeError):
            root = ""
        return os.path.join(root, internal) if root else internal
    except (AttributeError, TypeError):
        return ""


def _resolve_target_collision(source_path, target_folder):
    """Decide the non-destructive destination for `source_path` in
    `target_folder` (US3, R3). Read-only; never raises. Returns a 3-tuple:
    - ("reuse", basename, existing_abs) -- a byte-identical file is already
      present; reuse it (no copy);
    - ("rename", dedup_name, None)      -- a same-name/different-content file is
      present; copy the source under `dedup_name` (never overwrite);
    - ("copy", basename, None)          -- no collision; copy under `basename`.
    """
    basename = os.path.basename(source_path or "")
    if not basename:
        return ("copy", basename, None)
    identical = _identical_file_in_folder(source_path, target_folder)
    if identical:
        return ("reuse", basename, identical)
    if target_folder and os.path.isfile(os.path.join(target_folder, basename)):
        return ("rename", _dedup_name(target_folder, basename), None)
    return ("copy", basename, None)


def _copy_asset_renamed(ctx, new_sense, source_path, dedup_name):
    """Copy `source_path` into the target Pictures folder under `dedup_name`
    (never clobbering the same-name pre-existing file) by staging a copy with
    the de-duplicated basename and handing that to `AddPicture` (which keeps the
    basename). Returns the new picture, or None on failure. Never raises."""
    staging_dir = None
    try:
        staging_dir = tempfile.mkdtemp(prefix="gt029_")
        staging = os.path.join(staging_dir, dedup_name)
        shutil.copy2(source_path, staging)
        return _add_picture_via_seam(ctx, new_sense, staging)
    except Exception:
        return None
    finally:
        if staging_dir:
            shutil.rmtree(staging_dir, ignore_errors=True)


# ============================================================================
# Move leg (T005 skeleton; grown by US1-US5).
# ============================================================================

def reproduce_sense_pictures(src_sense, new_sense, ctx, tag, resolver_cache,
                             dropped) -> None:
    """Move leg -- reproduce every `CmPicture` in `src_sense.PicturesOS` onto
    `new_sense`, in source order, copying each backing image asset into the
    target LinkedFiles folder (contract entry point; guarantees G1-G7).

    T005 skeleton: empty/absent source `PicturesOS` returns with no effect
    (G2); the per-picture reproduce/asset legs land in US1-US5. MUST never
    raise -- every per-picture failure is caught and reported."""
    try:
        src_pictures = list(getattr(src_sense, _FIELD_NAME, None) or [])
    except (AttributeError, TypeError):
        return
    if not src_pictures:
        return
    for src_pic in src_pictures:
        try:
            _reproduce_one_picture(
                src_pic, src_sense, new_sense, ctx, tag, resolver_cache, dropped)
        except Exception:  # noqa: BLE001 -- module posture G7: never raise
            _report_picture_dropped(
                dropped, src_sense, src_pic,
                "unexpected error reproducing picture (029)", ctx)


def _reproduce_one_picture(src_pic, src_sense, new_sense, ctx, tag,
                           resolver_cache, dropped) -> None:
    """Reproduce a single `CmPicture` onto `new_sense`: create it (+ copy the
    backing asset via the seam), then copy caption/description ws-mapped and
    the layout scalars. US1 covers the object graph; the asset copy / reuse /
    rename / missing-binary legs layer in via US2-US5.

    Stashes the per-picture report sink on ctx (restored after) so the
    raw-create helpers can route WRITE_FAILED to dropped/exec_skips under
    this picture's owner/item identity without changing their call shape."""
    prev_sink = getattr(ctx, _SINK_KEY, None) if ctx is not None else None
    stashed = False
    if ctx is not None:
        try:
            object.__setattr__(ctx, _SINK_KEY, (dropped, src_sense, src_pic))
            stashed = True
        except (AttributeError, TypeError):
            pass
    try:
        _reproduce_one_picture_inner(
            src_pic, src_sense, new_sense, ctx, tag, resolver_cache, dropped)
    finally:
        if stashed:
            try:
                object.__setattr__(ctx, _SINK_KEY, prev_sink)
            except (AttributeError, TypeError):
                pass


def _reproduce_one_picture_inner(src_pic, src_sense, new_sense, ctx, tag,
                                 resolver_cache, dropped) -> None:
    src_file = getattr(src_pic, "PictureFileRA", None)
    source_path = _source_image_path(src_file, _source_handle(ctx))
    # 033: the source identities the raw-factory legs must preserve.
    src_pic_guid = _guid_str(src_pic)
    src_file_guid = _guid_str(src_file) if src_file is not None else ""

    # US5 idempotency (SC-006): a structurally-identical picture already on the
    # target sense (image identity + caption) is not re-created on re-run.
    if _target_has_fingerprint(
            new_sense, _source_fingerprint(src_pic, source_path, ctx), ctx):
        return

    # Issue #283: apply Preview's planned record. A planned refusal
    # stands verbatim even if the source file has since become readable;
    # a planned CREATE/LINK whose source is now unreadable is a stale
    # plan. Asset collision/rename naming remains Move-time filesystem
    # execution (content), as with every other leg.
    planned = _references.planned_record_for(
        ctx, _guid_str(src_sense), _FIELD_NAME, src_pic)
    status = _source_status(source_path)
    if planned is not None and planned.action == ReferenceAction.REPORT_DROPPED:
        _report_picture_dropped(
            dropped, src_sense, src_pic,
            planned.reason or _unreadable_reason(source_path), ctx)
        return
    if (planned is not None
            and planned.action in (ReferenceAction.CREATE, ReferenceAction.LINK)
            and status in ("unreadable", "unresolved")):
        _report_picture_dropped(
            dropped, src_sense, src_pic,
            f"planned {planned.action.value} source unreadable at Move "
            f"time; not created (stale plan -- re-run Preview): "
            f"{_unreadable_reason(source_path)}", ctx)
        return

    if status == "missing":
        # US4 (R5): reproduce the object graph + wire a `CmFile` at the intended
        # target path (no bytes) so the picture self-heals once the linguist
        # supplies the file; report the missing binary (never silent).
        intended = _intended_internal_path(src_file, source_path)
        new_pic = _create_picture_raw(
            ctx, new_sense, intended, existing_file=None,
            src_pic_guid=src_pic_guid, src_file_guid=src_file_guid)
        _report_picture_dropped(
            dropped, src_sense, src_pic, _missing_reason(intended), ctx)
        if new_pic is None:
            return
        _copy_picture_multistrings(src_pic, new_pic, ctx)
        _copy_layout_scalars(src_pic, new_pic, dropped=dropped, ctx=ctx,
                             src_sense=src_sense)
        return

    if status in ("unreadable", "unresolved"):
        # US4 (R5): unreadable source / unresolvable path -> report, no partial
        # write, no picture.
        _report_picture_dropped(
            dropped, src_sense, src_pic, _unreadable_reason(source_path), ctx)
        return

    # status == "ok": the source image is on disk and readable.
    source_hash = _content_hash(source_path)
    cache = _asset_cache(ctx)
    if source_hash and source_hash in cache:
        # US2 dedup (SC-005): the image was already copied this run -- reuse the
        # cached target `CmFile`, create the picture with no second file copy.
        new_pic = _create_picture_raw(
            ctx, new_sense, None, existing_file=cache[source_hash],
            src_pic_guid=src_pic_guid)
    else:
        # US3 collision resolution ahead of the copy (R3, non-destructive).
        target_folder = _target_pictures_dir(ctx)
        action, name, existing = _resolve_target_collision(
            source_path, target_folder)
        if action == "reuse":
            # A byte-identical file is already in the target folder -- wire a
            # `CmFile` at THAT file's intended path, no re-copy.
            intended = os.path.join("Pictures", os.path.basename(existing))
            new_pic = _create_picture_raw(
                ctx, new_sense, intended, existing_file=None,
                src_pic_guid=src_pic_guid, src_file_guid=src_file_guid)
        elif action == "rename":
            # A same-name/different-content file is present -- copy under a
            # de-duplicated name (never overwrite) and report the rename.
            new_pic = _copy_asset_renamed(ctx, new_sense, source_path, name)
            if new_pic is not None:
                _report_picture_dropped(
                    dropped, src_sense, src_pic,
                    _rename_reason(os.path.basename(source_path), name), ctx)
        else:  # "copy" -- no collision
            new_pic = _add_picture_via_seam(ctx, new_sense, source_path)
        if new_pic is not None and source_hash:
            wired = getattr(new_pic, "PictureFileRA", None)
            if wired is not None:
                cache[source_hash] = wired
    if new_pic is None:
        # A readable source that still failed to copy -> unwritable target (or
        # another write-time failure). Report; no partial write.
        _report_picture_dropped(
            dropped, src_sense, src_pic, _unreadable_reason(source_path), ctx)
        return
    _copy_picture_multistrings(src_pic, new_pic, ctx)
    _copy_layout_scalars(src_pic, new_pic, dropped=dropped, ctx=ctx,
                         src_sense=src_sense)


# ============================================================================
# Preview twin -- read-only (T005 skeleton; grown by US1-US5).
# ============================================================================

def _decide_picture(src_pic, ctx, seen_hashes):
    """The ONE picture decision (#283), shared by both twins.

    Returns `(action, reason, source_path)`: CREATE (copy asset, or
    missing-binary object graph), LINK (asset already planned/copied this
    run or byte-identical in target folder), or REPORT_DROPPED
    (unreadable/unresolved source -- no picture). `reason` is the drop
    reason Preview records and Move re-emits (missing-binary / rename /
    unreadable); "" for a plain CREATE/LINK. `seen_hashes` is the
    run-wide planned/copied asset set; a CREATE registers its hash."""
    src_file = getattr(src_pic, "PictureFileRA", None)
    source_path = _source_image_path(src_file, _source_handle(ctx))
    status = _source_status(source_path)
    if status == "missing":
        intended = _intended_internal_path(src_file, source_path)
        return ReferenceAction.CREATE, _missing_reason(intended), source_path
    if status in ("unreadable", "unresolved"):
        return (ReferenceAction.REPORT_DROPPED,
                _unreadable_reason(source_path), source_path)
    source_hash = _content_hash(source_path)
    if source_hash and source_hash in seen_hashes:
        return ReferenceAction.LINK, "", source_path
    target_folder = _target_pictures_dir(ctx)
    col_action, name, _existing = _resolve_target_collision(
        source_path, target_folder)
    if col_action == "reuse":
        return ReferenceAction.LINK, "", source_path
    if source_hash:
        seen_hashes.add(source_hash)
    reason = (_rename_reason(os.path.basename(source_path), name)
              if col_action == "rename" else "")
    return ReferenceAction.CREATE, reason, source_path


def plan_sense_picture_decisions(src_sense, ctx, resolver_cache, dropped) -> list:
    """Read-only Preview leg of `reproduce_sense_pictures` (#283): record
    the ONE `_decide_picture` decision per picture (CREATE/LINK/
    REPORT_DROPPED with reason) plus the identical drop set. Move applies
    these records. NOTE (US5): Preview plans from the SOURCE sense only,
    so it cannot consult the target sense's existing pictures for the
    idempotency SKIP the Move leg applies on re-run; Move's fingerprint
    skip is the re-run no-op. Never writes; never raises."""
    records: list = []
    try:
        src_pictures = list(getattr(src_sense, _FIELD_NAME, None) or [])
    except (AttributeError, TypeError):
        return records
    if not src_pictures:
        return records
    owner_guid = _guid_str(src_sense)
    # Issue #146: Move's asset cache spans the whole run, so an image
    # shared by pictures on DIFFERENT senses is copied once; the planned
    # set lives in the run's (Preview-only) resolver cache.
    seen_hashes = _planned_asset_hashes(resolver_cache)
    for src_pic in src_pictures:
        try:
            action, reason, _source_path = _decide_picture(
                src_pic, ctx, seen_hashes)
            if reason:
                _report_picture_dropped(
                    dropped, src_sense, src_pic, reason, ctx)
            records.append(ReferenceDecisionRecord(
                owner_kind=_OWNER_KIND,
                owner_guid=owner_guid,
                field_name=_FIELD_NAME,
                action=action,
                item_name=_picture_label(src_pic, ctx),
                item_guid=_guid_str(src_pic),
                reason=reason,
            ))
        except Exception:  # noqa: BLE001 -- read-only twin; never raise
            _report_picture_dropped(
                dropped, src_sense, src_pic,
                "unexpected error planning picture decision (029)", ctx)
    return records
