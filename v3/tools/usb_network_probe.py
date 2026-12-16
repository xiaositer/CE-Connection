"""One-shot Windows USB tethering reachability check. No firewall changes."""
import argparse
import ipaddress
import json
import re
import socket
import subprocess
import time


SNAPSHOT = r"""
$ErrorActionPreference='Stop'
$i=INDEX_VALUE
$a=Get-NetAdapter -InterfaceIndex $i
$n=Get-NetIPInterface -InterfaceIndex $i -AddressFamily IPv4
$c=Get-NetIPConfiguration -InterfaceIndex $i
$g=@($c.IPv4DefaultGateway | ForEach-Object { $_.NextHop })
if ($g.Count -ne 1) { throw 'gateway' }
$r=@(Find-NetRoute -RemoteIPAddress $g[0] | Where-Object { $_.DestinationPrefix })
if ($r.Count -ne 1) { throw 'route' }
@{
 index=$a.ifIndex
 description=$a.InterfaceDescription
 pnp=$a.PnPDeviceID
 up=($a.Status -eq 'Up')
 strong=($n.WeakHostReceive -eq 'Disabled' -and $n.WeakHostSend -eq 'Disabled')
 addresses=@($c.IPv4Address | ForEach-Object { "$($_.IPAddress)/$($_.PrefixLength)" })
 gateways=$g
 route=$r[0].InterfaceIndex
 nextHop=$r[0].NextHop
} | ConvertTo-Json -Compress
"""


def snapshot(index, timeout):
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         SNAPSHOT.replace("INDEX_VALUE", str(int(index)))],
        capture_output=True, timeout=timeout, check=True)
    return json.loads(result.stdout.decode("mbcs", errors="replace"))


def verify(index, host, data):
    if not (index > 0 and data["index"] == data["route"] == index
            and data["nextHop"] == "0.0.0.0" and data["up"] and data["strong"]
            and data["pnp"].upper().startswith("USB\\")
            and re.search(r"RNDIS|Remote NDIS", data["description"], re.I)):
        raise ValueError("adapter")
    address, = data["addresses"]
    gateway, = data["gateways"]
    local = ipaddress.IPv4Interface(address)
    peer = ipaddress.IPv4Address(gateway)
    net = local.network
    if not (str(local.ip) == host and peer != local.ip and peer in net
            and all(ip not in (net.network_address, net.broadcast_address)
                    for ip in (local.ip, peer))
            and any(net.subnet_of(ipaddress.IPv4Network(block))
                    for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))):
        raise ValueError("address")
    return str(peer)


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def valid_request(conn, deadline):
    buf = bytearray()
    while len(buf) < 8192:
        conn.settimeout(remaining(deadline))
        part = conn.recv(8192 - len(buf))
        if not part:
            break
        buf.extend(part)
        if b"\r\n\r\n" in buf:
            return buf.split(b"\r\n", 1)[0] in (b"GET / HTTP/1.0", b"GET / HTTP/1.1")
    return False


def probe(index, host, port):
    gateway = verify(index, host, snapshot(index, 15))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        server.bind((host, port))
        server.listen(2)
        deadline = time.monotonic() + 120
        print(f"http://{host}:{server.getsockname()[1]}/", flush=True)
        while True:
            server.settimeout(remaining(deadline))
            conn, addr = server.accept()
            with conn:
                if addr[0] != gateway:
                    continue
                try:
                    if not valid_request(conn, min(deadline, time.monotonic() + 3)):
                        continue
                except OSError:
                    continue
                if verify(index, host, snapshot(index, min(15, remaining(deadline)))) != gateway:
                    raise ValueError("gateway changed")
                conn.settimeout(remaining(deadline))
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                             b"Content-Length: 12\r\nCache-Control: no-store\r\n"
                             b"Connection: close\r\n\r\nCE v3 USB OK")
                return


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--if-index", type=int, required=True)
    cli.add_argument("--host", required=True)
    cli.add_argument("--port", type=int, default=0)
    args = cli.parse_args()
    try:
        probe(args.if_index, args.host, args.port)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError,
            subprocess.SubprocessError):
        cli.exit(1, "USB probe failed or timed out. Check adapter, route and address.\n")
    print("CE v3 USB OK")
