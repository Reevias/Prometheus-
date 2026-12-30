"""M9 9.4: GPU load on built-in graphics (Intel, AMD) and any other GPU, read from Windows itself with ctypes only.

Where the numbers come from (all Windows' own):
- the name of the graphics adapter: DXGI (dxgi.dll, IDXGIFactory1::EnumAdapters1 → GetDesc1);
- how busy it is: the performance counter "GPU Engine → Utilization Percentage" (pdh.dll), the same one Task Manager
  uses. Per graphics chip, the busiest kind of work (3D, video decode, copy, ...) is shown, as Task Manager does;
- memory in use: "GPU Adapter Memory → Dedicated Usage + Shared Usage".
Nothing is guessed. A reading Windows can't give (old Windows, no counters, a driver without them) is None and the page
says "not available". The first reading after start-up is None: the counter is a rate and needs two samples.

The part that asks Windows is small and only runs on Windows; the part that turns counter names into one percentage
(`adapter_loads`) is plain Python and is tested everywhere. STATUS: the Windows calls are NOT VERIFIED on the owner's
laptop until its check (docs/m9/ANTIGRAVITY_PROMPTS.md, prompt 4); GitHub's Windows run only proves they don't crash.
"""
from __future__ import annotations

import re
import sys
import threading
from typing import Optional

_ENGINE = re.compile(r"luid_(0x[0-9a-fA-F]+)_(0x[0-9a-fA-F]+)_phys_\d+_eng_\d+_engtype_(\w+)")
_ADAPTER = re.compile(r"luid_(0x[0-9a-fA-F]+)_(0x[0-9a-fA-F]+)_phys_\d+")


def luid_key(high: str, low: str) -> str:
    return f"{int(high, 16):08x}{int(low, 16):08x}"


def adapter_loads(engines: dict[str, float]) -> dict[str, float]:
    """{counter instance name: percent} → {adapter luid: percent}. For each adapter, the busiest engine type
    (the sum of that type's engines across all programs), capped at 100, like Task Manager's per-engine view."""
    sums: dict[tuple[str, str], float] = {}
    for name, value in engines.items():
        m = _ENGINE.search(name)
        if not m or value is None or value < 0:
            continue
        key = (luid_key(m.group(1), m.group(2)), m.group(3).lower())
        sums[key] = sums.get(key, 0.0) + float(value)
    out: dict[str, float] = {}
    for (luid, _kind), total in sums.items():
        out[luid] = min(100.0, max(out.get(luid, 0.0), total))
    return {k: round(v, 1) for k, v in out.items()}


def adapter_memory(usage: dict[str, float]) -> dict[str, float]:
    """{counter instance: bytes} (dedicated and shared usage already added up per instance by the caller) → MB per luid."""
    out: dict[str, float] = {}
    for name, value in usage.items():
        m = _ADAPTER.search(name)
        if m and value is not None and value >= 0:
            key = luid_key(m.group(1), m.group(2))
            out[key] = out.get(key, 0.0) + float(value) / 1048576
    return {k: round(v, 1) for k, v in out.items()}


class WindowsGPU:
    """Reads the counters. One persistent query, because a rate counter needs two samples."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ok = sys.platform == "win32"
        self._query = None
        self._engine = None
        self._dedicated = None
        self._shared = None
        self._primed = False
        self._names: dict[str, str] | None = None

    # ---- the Windows calls (only reached on Windows) -------------------------------------------------------------
    def _open(self) -> bool:
        import ctypes
        from ctypes import wintypes  # noqa: F401

        pdh = ctypes.WinDLL("pdh.dll")
        self._pdh = pdh
        q = ctypes.c_void_p()
        if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0:
            return False
        self._query = q

        def add(path: str):
            h = ctypes.c_void_p()
            return h if pdh.PdhAddEnglishCounterW(q, path, 0, ctypes.byref(h)) == 0 else None

        self._engine = add(r"\GPU Engine(*)\Utilization Percentage")
        self._dedicated = add(r"\GPU Adapter Memory(*)\Dedicated Usage")
        self._shared = add(r"\GPU Adapter Memory(*)\Shared Usage")
        return self._engine is not None

    def _array(self, counter) -> dict[str, float]:
        import ctypes

        pdh = self._pdh
        PDH_FMT_DOUBLE, PDH_MORE_DATA = 0x200, 0x800007D2
        size, count = ctypes.c_ulong(0), ctypes.c_ulong(0)
        rc = pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
        if (rc & 0xFFFFFFFF) != PDH_MORE_DATA or not size.value:
            return {}
        buf = (ctypes.c_char * size.value)()

        class Value(ctypes.Structure):
            _fields_ = [("CStatus", ctypes.c_ulong), ("double", ctypes.c_double)]

        class Item(ctypes.Structure):
            _fields_ = [("name", ctypes.c_wchar_p), ("value", Value)]

        rc = pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf)
        if rc != 0:
            return {}
        items = ctypes.cast(buf, ctypes.POINTER(Item))
        return {items[i].name: items[i].value.double for i in range(count.value)
                if items[i].name and items[i].value.CStatus in (0, 0x00000000)}

    def _adapter_names(self) -> dict[str, str]:
        """{luid: adapter name} from DXGI, read once."""
        if self._names is not None:
            return self._names
        import ctypes
        from ctypes import wintypes

        names: dict[str, str] = {}
        try:
            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

            class LUID(ctypes.Structure):
                _fields_ = [("low", wintypes.DWORD), ("high", ctypes.c_long)]

            class DESC1(ctypes.Structure):
                _fields_ = [("Description", ctypes.c_wchar * 128), ("VendorId", ctypes.c_uint), ("DeviceId", ctypes.c_uint),
                            ("SubSysId", ctypes.c_uint), ("Revision", ctypes.c_uint),
                            ("DedicatedVideoMemory", ctypes.c_size_t), ("DedicatedSystemMemory", ctypes.c_size_t),
                            ("SharedSystemMemory", ctypes.c_size_t), ("AdapterLuid", LUID), ("Flags", ctypes.c_uint)]

            iid = GUID(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
            create = ctypes.WinDLL("dxgi.dll").CreateDXGIFactory1
            create.argtypes = [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
            create.restype = ctypes.c_long
            factory = ctypes.c_void_p()
            if create(ctypes.byref(iid), ctypes.byref(factory)) != 0:
                self._names = names
                return names
            PROTO = ctypes.WINFUNCTYPE

            def method(obj, index, restype, *argtypes):
                vtable = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
                return PROTO(restype, ctypes.c_void_p, *argtypes)(vtable[index])

            enum = method(factory, 12, ctypes.c_long, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))   # EnumAdapters1
            i = 0
            while i < 16:
                adapter = ctypes.c_void_p()
                if enum(factory, i, ctypes.byref(adapter)) != 0:
                    break
                desc = DESC1()
                get_desc = method(adapter, 10, ctypes.c_long, ctypes.POINTER(DESC1))                    # GetDesc1
                if get_desc(adapter, ctypes.byref(desc)) == 0 and not (desc.Flags & 2):                 # skip "Microsoft Basic Render"
                    luid = f"{desc.AdapterLuid.high & 0xFFFFFFFF:08x}{desc.AdapterLuid.low:08x}"
                    names[luid] = desc.Description.strip()
                method(adapter, 2, ctypes.c_ulong)(adapter)                                               # Release
                i += 1
            method(factory, 2, ctypes.c_ulong)(factory)
        except Exception:                                                                                  # noqa: BLE001
            pass
        self._names = names
        return names

    # ---- the reading ---------------------------------------------------------------------------------------------
    def read(self) -> Optional[dict]:
        """{"model": str, "percent": float, "memory_used_mb": float | None} for the busiest real adapter, or None."""
        if not self._ok:
            return None
        with self._lock:
            try:
                if self._query is None and not self._open():
                    self._ok = False
                    return None
                self._pdh.PdhCollectQueryData(self._query)
                if not self._primed:
                    self._primed = True
                    return None                                   # needs a second sample to be a rate
                loads = adapter_loads(self._array(self._engine))
                names = self._adapter_names()
                real = {k: v for k, v in loads.items() if k in names} if names else loads
                if not real:
                    return None
                luid = max(real, key=real.get)
                used = None
                if self._dedicated is not None and self._shared is not None:
                    mem = adapter_memory(self._array(self._dedicated))
                    sh = adapter_memory(self._array(self._shared))
                    if luid in mem or luid in sh:
                        used = round(mem.get(luid, 0.0) + sh.get(luid, 0.0), 1)
                return {"model": names.get(luid, "Graphics"), "percent": real[luid], "memory_used_mb": used}
            except Exception:                                                                              # noqa: BLE001
                return None
