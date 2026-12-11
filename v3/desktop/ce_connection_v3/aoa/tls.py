"""TLS server over an AOA byte stream using the standard library MemoryBIO."""
import socket
import ssl
import time

from ..protocol.wire import NetworkError


class BioTLS:
    def __init__(self, context, bulk):
        self.bulk = bulk
        self.incoming,self.outgoing = ssl.MemoryBIO(),ssl.MemoryBIO()
        self.ssl = context.wrap_bio(self.incoming,self.outgoing,server_side=True)
        self.timeout = .1

    def settimeout(self, seconds):
        self.timeout = seconds

    def _flush(self, deadline):
        if self.outgoing.pending>262144:
            raise NetworkError('limit')
        while self.outgoing.pending:
            self.bulk.write(self.outgoing.read(min(16384,self.outgoing.pending)),deadline)

    def _feed(self, deadline):
        while time.monotonic()<deadline:
            try:
                data = self.bulk.read(timeout=min(.1,max(.001,deadline-time.monotonic())))
            except socket.timeout:
                continue
            if data:
                self.incoming.write(data)
                if self.incoming.pending>262144:
                    raise NetworkError('limit')
                return
        raise socket.timeout()

    def do_handshake(self):
        deadline = time.monotonic()+5
        while True:
            if time.monotonic()>=deadline:
                raise NetworkError('tls')
            try:
                self.ssl.do_handshake()
                self._flush(deadline)
                return
            except ssl.SSLWantReadError:
                self._flush(deadline)
                self._feed(deadline)
            except ssl.SSLWantWriteError:
                self._flush(deadline)

    def recv(self, size):
        deadline = time.monotonic()+self.timeout
        while True:
            if time.monotonic()>=deadline:
                raise socket.timeout()
            try:
                data = self.ssl.read(min(size,65536))
                self._flush(time.monotonic()+2)
                return data
            except ssl.SSLWantReadError:
                self._flush(time.monotonic()+2)
                self._feed(deadline)
            except ssl.SSLWantWriteError:
                self._flush(time.monotonic()+2)
            except ssl.SSLZeroReturnError:
                return b''

    def sendall(self, data):
        # Write complete protocol bytes without retaining an unbounded cipher buffer.
        deadline = time.monotonic()+min(self.timeout,2)
        offset = 0
        while offset<len(data):
            if time.monotonic()>=deadline:
                raise NetworkError('usb_timeout')
            try:
                offset += self.ssl.write(memoryview(data)[offset:offset+16384])
                self._flush(deadline)
            except ssl.SSLWantReadError:
                self._flush(deadline)
                self._feed(deadline)
            except ssl.SSLWantWriteError:
                self._flush(deadline)

    def close(self):
        # No blocking peer shutdown negotiation; bulk close remains authoritative.
        try:
            self.ssl.unwrap()
        except ssl.SSLError:
            pass
        finally:
            if not self.bulk.cancel.is_set():
                try:
                    self._flush(time.monotonic()+.5)
                except Exception:
                    pass
            self.incoming.write_eof()
            self.outgoing.read()
            self.ssl = None
