"""Scorciatoia globale via Carbon (non richiede il permesso Accessibilità)."""
import ctypes
from ctypes import byref, c_int32, c_uint32, c_void_p

_carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
CMD, KEY_H = 0x0100, 4

def _code(s):
    return int.from_bytes(s.encode(), "big")

class _Spec(ctypes.Structure):
    _fields_ = [("eventClass", c_uint32), ("eventKind", c_uint32)]

class _ID(ctypes.Structure):
    _fields_ = [("signature", c_uint32), ("id", c_uint32)]

_Handler = ctypes.CFUNCTYPE(c_int32, c_void_p, c_void_p, c_void_p)
_carbon.GetApplicationEventTarget.restype = c_void_p
_carbon.InstallEventHandler.argtypes = [c_void_p, _Handler, c_uint32, c_void_p, c_void_p, c_void_p]
_carbon.RegisterEventHotKey.argtypes = [c_uint32, c_uint32, _ID, c_void_p, c_uint32, c_void_p]
_carbon.UnregisterEventHotKey.argtypes = [c_void_p]

class HotKey:
    """Registrata solo mentre serve: set(True) la prende, set(False) la restituisce al sistema."""

    def __init__(self, callback, key=KEY_H, modifiers=CMD):
        self.key, self.modifiers, self.ref = key, modifiers, None
        self._handler = _Handler(lambda *_: (callback(), 0)[1])  # va tenuto vivo
        spec = _Spec(_code("keyb"), 5)  # kEventHotKeyPressed
        _carbon.InstallEventHandler(_carbon.GetApplicationEventTarget(), self._handler, 1, byref(spec), None, None)

    def set(self, active):
        if active and not self.ref:
            ref = c_void_p()
            status = _carbon.RegisterEventHotKey(self.key, self.modifiers, _ID(_code("kcd2"), 1),
                                                 _carbon.GetApplicationEventTarget(), 0, byref(ref))
            if status == 0:
                self.ref = ref
            else:
                print(f"[hotkey] registrazione fallita ({status})")
        elif not active and self.ref:
            _carbon.UnregisterEventHotKey(self.ref)
            self.ref = None
