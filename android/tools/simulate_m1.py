"""Host-only Android network code / Windows backend simulation; no device or ADB."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from ce_connection.network import ListenOptions, NetworkSession, ensure_identity


def select_identity_directory(value=None):
    """Select only a dedicated direct child; do not create or repair anything here."""
    tools = ROOT / 'android/.tools'
    if tools.is_symlink() or tools.is_junction():
        raise ValueError('Identity tools directory must not be a reparse point')
    directory = Path(os.path.abspath(ROOT / value)) if value else tools / ('jvm-identity-' + uuid.uuid4().hex)
    if directory.parent != tools or not directory.name.startswith('jvm-identity-'):
        raise ValueError('IdentityDirectory must be a direct child android/.tools/jvm-identity-<name>')
    if directory.is_symlink() or directory.is_junction():
        raise ValueError('IdentityDirectory must not be a reparse point')
    if directory.exists() and not directory.is_dir():
        raise ValueError('IdentityDirectory must be a directory')
    return directory


def run(mode, identity_directory):
    # Core creates a new private identity, or strictly verifies an existing one.
    # Never repair existing ACLs, replace a rejected identity, or retry insecurely.
    cert, key, _ = ensure_identity(identity_directory)
    session = NetworkSession(ListenOptions('127.0.0.1', cert, key, 27189))
    pairing = session.start_listening()
    libs = ROOT / 'android/.tools'
    classpath = ';'.join(str(p) for p in (
        libs / 'simulation-classes', libs / 'json.jar',
        libs / 'gradle-8.9/lib/kotlin-stdlib-1.9.23.jar',
        libs / 'android-sdk/platforms/android-34/android.jar'))
    process = subprocess.Popen([
        str(libs / 'jdk-17/bin/java.exe'), '-cp', classpath,
        'com.ceconnection.capture.M1JvmCheckKt',
        str(ROOT / 'docs/protocol-v2-golden.json'), mode],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    # Credentials stay off argv and logs.
    process.stdin.write(json.dumps(dict(port=pairing.port, pin=('0' * 64 if mode == 'badpin' else pairing.certificate_sha256), token=pairing.token)) + '\n')
    process.stdin.flush()
    started = received = stop_sent = False
    received_at = None
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and process.poll() is None:
            if mode != 'badpin' and session.state == 'paired' and not started:
                session.request_start()
                started = True
            video = session.take_video()
            if video:
                assert video.is_idr and video.generation == 1
                received = True
                received_at = time.monotonic()
            # Keep the production client alive across a heartbeat interval before STOP.
            if received_at is not None and not stop_sent and time.monotonic() - received_at >= 3:
                session.request_stop()
                stop_sent = True
            time.sleep(.01)
        output, error = process.communicate(timeout=2)
        assert process.returncode == 0, error
        assert 'WIRE_CHECKS_OK' in output
        if mode == 'badpin':
            assert 'PIN_REJECTED' in output and not received
        else:
            assert received and 'TLS_SIMULATION_OK' in output
        print(f'{mode}: PASS (JVM production transport; structural AU only)')
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()
        session.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--identity-directory', default=os.environ.get('CE_ANDROID_JVM_IDENTITY_DIRECTORY'))
    arguments = parser.parse_args()
    identity = select_identity_directory(arguments.identity_directory)
    print(f'Identity directory: {identity}', flush=True)
    run('badpin', identity)
    run('normal', identity)
