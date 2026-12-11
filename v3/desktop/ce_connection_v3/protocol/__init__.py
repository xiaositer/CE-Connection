"""v3 bounded protocol and identity helpers; importing does not perform I/O."""
from .wire import NetworkError
from .certificates import ensure_identity
from .pairing import QrPairingInfo, build_pairing_payload, parse_pairing_payload

# Session models live with their state machine. Lazy exports avoid import cycles.
def __getattr__(name):
    if name in {'VideoConfig','EncodedVideo','NetworkEvent','NetworkMetrics','PairingInfo','NetworkPeer'}:
        from ..aoa import session
        return getattr(session,name)
    raise AttributeError(name)
