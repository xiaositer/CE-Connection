"""Persistent self-signed identity generation; cryptography is project-local."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import os
import uuid
import subprocess
import json
import stat


def verify_private_permissions(directory: Path, files=()):
    """Fail closed, never repair permissions on a caller's existing directory."""
    paths = [Path(directory), *map(Path, files)]
    for path in paths:
        if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
            raise ValueError('Identity must not use reparse points')
    if os.name == 'nt':
        script = r'''
$ErrorActionPreference='Stop'
$allowed=@([Security.Principal.WindowsIdentity]::GetCurrent().User.Value,'S-1-5-18')
$paths=([Console]::In.ReadToEnd() | ConvertFrom-Json)
foreach($path in $paths) {
    $acl=if([IO.Directory]::Exists($path)) { [IO.Directory]::GetAccessControl($path) } else { [IO.File]::GetAccessControl($path) }
    $owner=$acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    if($owner -notin $allowed) { throw 'Unsafe identity owner' }
    $raw=New-Object Security.AccessControl.RawSecurityDescriptor($acl.GetSecurityDescriptorBinaryForm(),0)
    if($null -eq $raw.DiscretionaryAcl) { throw 'Null DACL' }
    $rules=@($acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if(-not $rules.Count) { throw 'Empty permission rules' }
    foreach($rule in $rules) {
        if($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Value -notin $allowed -and [int64]$rule.FileSystemRights -ne 0) {
            throw 'Additional identity permission principal'
        }
    }
}
'''
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                                input=json.dumps([str(p.resolve()) for p in paths]), text=True,
                                capture_output=True, timeout=15)
        if result.returncode:
            raise ValueError('Unsafe identity ACL; use a new dedicated private directory')
    else:
        for path in paths:
            info = path.stat()
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise ValueError('Unsafe identity permissions')


def ensure_identity(directory: Path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    directory = Path(directory)
    if directory.exists():
        verify_private_permissions(directory)
    else:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        if os.name == 'nt':
            script = r'''
$ErrorActionPreference='Stop'
$path=[Console]::In.ReadToEnd()
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetOwner((New-Object Security.Principal.SecurityIdentifier($sid)))
$acl.SetAccessRuleProtection($true,$false)
foreach($id in @($sid,'S-1-5-18')) {
    $rule=New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($id)),'FullControl','ContainerInherit,ObjectInherit','None','Allow')
    $acl.AddAccessRule($rule)
}
[IO.Directory]::SetAccessControl($path,$acl)
'''
            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                           input=str(directory.resolve()), text=True, capture_output=True,
                           check=True, timeout=15)
        verify_private_permissions(directory)
    names = [directory / name for name in ('server.pem', 'private.key', 'server-id')]
    if any(p.exists() for p in names):
        if not all(p.is_file() for p in names):
            raise ValueError('Incomplete identity; refusing overwrite')
        verify_private_permissions(directory, names)
        existing = x509.load_pem_x509_certificate(names[0].read_bytes())
        if not existing.not_valid_before_utc <= datetime.now(timezone.utc) < existing.not_valid_after_utc:
            raise ValueError('Identity expired or not yet valid')
        return tuple(names)
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'CE-Connection')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    contents = [cert.public_bytes(serialization.Encoding.PEM),
                key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()), str(uuid.uuid4()).encode()]
    # Exclusive creation inside a verified private directory.
    for path, data in zip(names, contents):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
    verify_private_permissions(directory, names)
    return tuple(names)
