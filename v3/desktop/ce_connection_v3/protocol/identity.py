"""Preflight failure classification. Never include filesystem or crypto exception text."""
from pathlib import Path
import ssl
import uuid
from .certificates import verify_private_permissions
from .security import certificate_sha256
from .wire import NetworkError


def prepare_context(certificate, private_key):
    try:
        cert,key = Path(certificate),Path(private_key)
        if not cert.is_file() or not key.is_file() or not (cert.parent/'server-id').is_file():
            raise NetworkError('identity_files')
        verify_private_permissions(cert.parent,[cert,key])
    except NetworkError:
        raise
    except Exception:
        raise NetworkError('identity_permissions') from None
    try:
        pem = cert.read_text(encoding='ascii')
        identity = (cert.parent/'server-id').read_text(encoding='ascii').strip()
    except (OSError,UnicodeError):
        raise NetworkError('identity_files') from None
    try:
        if str(uuid.UUID(identity))!=identity:
            raise ValueError()
    except (ValueError,TypeError):
        raise NetworkError('identity_id') from None
    try:
        der = ssl.PEM_cert_to_DER_cert(pem)
        fingerprint = certificate_sha256(der)
    except (ValueError,TypeError):
        raise NetworkError('identity_certificate') from None
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.options |= ssl.OP_NO_COMPRESSION | ssl.OP_NO_TICKET
        context.num_tickets = 0
    except Exception:
        raise NetworkError('tls_context') from None
    try:
        context.load_cert_chain(str(cert),str(key))
    except (OSError,ValueError):
        raise NetworkError('identity_certificate') from None
    return context,fingerprint,identity
