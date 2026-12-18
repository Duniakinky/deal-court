# Shared fixtures for DealCourt direct-mode tests.
# The `direct_vm`, `direct_deploy`, `direct_alice`, `direct_bob`,
# `direct_charlie`, `direct_owner`, `direct_accounts` fixtures come from
# the `genlayer-test` pytest plugin (see requirements-dev.txt).
# Nothing else is needed here yet; mock helpers live in the test files.

# --- Compatibility shim for genlayer-test 0.30.2 vs the pinned SDK ---
# ROOT CAUSE (proven 18 Dec 2026, Phase 2):
#   gltest's sdk_compat helpers assume the contract SDK exposes top-level
#   submodules `genlayer.calldata` and `genlayer.types`:
#       from genlayer import calldata        # sdk_compat.import_calldata
#       from genlayer import types as ...    # sdk_compat.import_types
#   The SDK pinned by the contract header (py-lib-genlayer-std
#   11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v) has NO such
#   modules — the real ones live one level deeper:
#       genlayer.py.calldata, genlayer.py.types
#   Verified directly: `from genlayer import calldata` raises ImportError,
#   `from genlayer.py import calldata` succeeds.
#
#   Consequence: gltest.direct.loader._inject_message_to_fd0 catches the
#   ImportError and returns silently WITHOUT injecting the message context
#   into fd 0. The contract's first `gl` access then makes the SDK read an
#   empty stdin as calldata and every test fails at deploy time with:
#       ImportError: Failed to load contract: unexpected end of memory
#   (genlayer.py.calldata.DecodingError — the stdin buffer is empty).
#
# FIX: rebind the helpers in every gltest module that imported them
# (sdk_compat, loader, vm, wasi_mock — each did `from .sdk_compat import
# ...`, so patching sdk_compat alone would NOT propagate) to versions
# that fall back to `genlayer.py.*`. The imports stay lazy (inside the
# functions) because the SDK path is only added to sys.path per-deploy
# by setup_sdk_paths, i.e. after this file is loaded.
#
# This touches ONLY the local test harness. The contract, the pinned SDK
# header and the installed gltest package are unchanged. If a future
# gltest/SDK release ships the top-level submodules, the try-branch wins
# and the fallback is never used.

import gltest.direct.loader as _loader
import gltest.direct.sdk_compat as _compat
import gltest.direct.vm as _vm
import gltest.direct.wasi_mock as _wasi


def _import_calldata():
    try:
        from genlayer import calldata

        return calldata
    except ImportError:
        from genlayer.py import calldata

        return calldata


def _import_types():
    try:
        from genlayer import types as sdk_types

        return sdk_types
    except ImportError:
        from genlayer.py import types as sdk_types

        return sdk_types


def _import_address():
    return _import_types().Address


def _import_address_u256():
    sdk_types = _import_types()
    return sdk_types.Address, sdk_types.u256


def _import_lazy():
    return _import_types().Lazy


for _module in (_compat, _loader, _vm, _wasi):
    if hasattr(_module, "import_calldata"):
        _module.import_calldata = _import_calldata
    if hasattr(_module, "import_types"):
        _module.import_types = _import_types
    if hasattr(_module, "import_address"):
        _module.import_address = _import_address
    if hasattr(_module, "import_address_u256"):
        _module.import_address_u256 = _import_address_u256
    if hasattr(_module, "import_lazy"):
        _module.import_lazy = _import_lazy


# --- Second half of the same mismatch: contract allocation ---
# gltest.direct.loader._allocate_contract's working path does:
#     from genlayer.storage import ROOT_SLOT_ID
#     from genlayer.storage._internal.generate import (
#         ORIGINAL_INIT_ATTR, _BuilderCtx, _storage_build)
#     td = _storage_build(_BuilderCtx.empty(), contract_cls)
# Against the pinned SDK BOTH imports fail — and worse, generate.py has
# no `_BuilderCtx` at all (the loader was written for a newer SDK where
# _storage_build takes (builder_ctx, cls); the pinned one takes
# (cls, generics_map)). The ImportError is swallowed and the loader falls
# through to plain `contract_cls(...)`, which never sets `__type_desc__`,
# so the first storage write in `__init__` dies with:
#     AttributeError: 'DealCourt' object has no attribute '__type_desc__'
#
# FIX: replace loader._allocate_contract with an equivalent built on the
# pinned SDK's own API — exactly what genlayer.py.storage.inmem_allocate
# does, except the instance lives in the VM's storage manager (not a fresh
# InmemManager) so later calls see the same state. The imports stay lazy
# (inside the function) because the SDK path is only added to sys.path
# per-deploy by setup_sdk_paths.


def _allocate_contract_fixed(contract_cls, vm, *args, **kwargs):
    from genlayer.py.storage import ROOT_SLOT_ID
    from genlayer.py.storage._internal.generate import (
        ORIGINAL_INIT_ATTR,
        _storage_build,
    )

    td = _storage_build(contract_cls, {})
    slot = vm._storage.get_store_slot(ROOT_SLOT_ID)
    instance = td.get(slot, 0)

    init = getattr(td, "cls", None)
    if init is None:
        init = getattr(contract_cls, "__init__", None)
    else:
        init = getattr(init, "__init__", None)
    if init is not None:
        if hasattr(init, ORIGINAL_INIT_ATTR):
            init = getattr(init, ORIGINAL_INIT_ATTR)
        init(instance, *args, **kwargs)
    return instance


_loader._allocate_contract = _allocate_contract_fixed


# --- Third part of the mismatch: per-call sender/value refresh ---
# After deploy, every `direct_vm.sender = ...` / `direct_vm.value = ...`
# calls VMContext._refresh_gl_message(), which (a) early-returns unless
# 'genlayer.message' is in sys.modules — a module that does not exist in
# this SDK — and (b) delegates to sdk_compat.sync_message_context(),
# which writes to that same nonexistent module, so it is a silent no-op.
# The real message lives elsewhere in the pinned SDK:
#   * `genlayer.gl.message_raw` — the mutable dict decoded from fd 0
#     at import (genlayer/_internal/msg.py)
#   * `genlayer.gl.message` — an IMMUTABLE MessageType NamedTuple built
#     ONCE at import from message_raw (genlayer/gl/__init__.py:143-149)
# So the contract always saw the deploy-time sender/value (value 0) and
# create_deal died with "[EXPECTED] must send GEN with this transaction".
#
# FIX: replace VMContext._refresh_gl_message with one that updates the
# real message_raw dict and REBUILDS the gl.message NamedTuple snapshot,
# so gl.message.* reads see the new sender/value. `gl.message` resolves
# through a live getattr on the genlayer.gl module (genlayer/__init__.py
# GL.__getattr__), so the rebuilt snapshot is visible to the contract.

from gltest.direct.vm import VMContext as _VMContext


def _refresh_gl_message_fixed(self) -> None:
    import sys

    gl_mod = sys.modules.get("genlayer.gl")
    if gl_mod is None:
        return
    raw = getattr(gl_mod, "message_raw", None)
    if not isinstance(raw, dict):
        return

    Address, u256 = _import_address_u256()

    sender = self.sender
    if sender is not None and not isinstance(sender, Address):
        if isinstance(sender, bytes):
            sender = Address(sender)
        elif hasattr(sender, "as_bytes"):
            sender = Address(sender.as_bytes)

    origin = self.origin
    if origin is not None and not isinstance(origin, Address):
        if isinstance(origin, bytes):
            origin = Address(origin)
        elif hasattr(origin, "as_bytes"):
            origin = Address(origin.as_bytes)

    raw["sender_address"] = sender
    raw["origin_address"] = origin
    raw["value"] = u256(self._value)
    raw["chain_id"] = u256(self._chain_id)
    raw["datetime"] = self._datetime

    MessageType = getattr(gl_mod, "MessageType", None)
    if MessageType is not None:
        gl_mod.message = MessageType(
            contract_address=raw["contract_address"],
            sender_address=raw["sender_address"],
            origin_address=raw["origin_address"],
            value=u256(raw["value"]),
            chain_id=u256(raw["chain_id"]),
        )


_VMContext._refresh_gl_message = _refresh_gl_message_fixed


# --- Fourth part: address fixtures are created before the first deploy ---
# The fixtures direct_alice/direct_bob (and direct_vm's default sender)
# are instantiated BEFORE the test body runs its first deploy — and the
# SDK path is only added to sys.path during deploy (setup_sdk_paths in
# load_contract_class). So loader.create_address()'s import_address()
# raises ImportError and it silently falls back to returning RAW BYTES.
# The test then passes str(direct_bob) — "b'\\x81\\xb6...'" — to
# create_deal, and Address() tries base64-decoding that garbage:
#     binascii.Error: Incorrect padding
# (In a full-suite run only the FIRST test would hit this, because the
# SDK path stays on sys.path after the first deploy; a single-test run
# hits it every time.)
#
# FIX: patch create_address (in loader AND in pytest_plugin, which bound
# the name directly via `from .loader import create_address`) so that on
# ImportError it reuses an already-extracted SDK from the gltest cache
# (no network, no version re-resolution) and retries. If no cached SDK
# exists it keeps the original bytes fallback.

import hashlib as _hashlib

_orig_create_address = _loader.create_address


def _create_address_fixed(seed: str):
    addr_bytes = _hashlib.sha256(seed.encode()).digest()[:20]
    try:
        Address = _import_address()
        return Address(addr_bytes)
    except ImportError:
        pass
    import sys
    from pathlib import Path as _Path

    _std_cache = (
        _Path.home()
        / ".cache"
        / "gltest-direct"
        / "extracted"
        / "local"
        / "py-lib-genlayer-std"
    )
    if _std_cache.is_dir():
        for _sdk_dir in sorted(_std_cache.iterdir()):
            if (_sdk_dir / "genlayer").is_dir() and str(_sdk_dir) not in sys.path:
                sys.path.insert(0, str(_sdk_dir))
        try:
            Address = _import_address()
            return Address(addr_bytes)
        except ImportError:
            pass
    return addr_bytes


_loader.create_address = _create_address_fixed
try:
    from gltest.direct import pytest_plugin as _pytest_plugin

    _pytest_plugin.create_address = _create_address_fixed
except ImportError:
    pass
