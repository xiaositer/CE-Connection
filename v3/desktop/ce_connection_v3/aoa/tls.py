"""TLS server over an AOA byte stream using the standard library MemoryBIO."""
import socket
import ssl
import time
import threading
from collections import deque

from ..protocol.wire import NetworkError


class ControlWake(socket.timeout):
    """Interrupt an idle receive only, without touching the TLS state."""


class CipherReader:
    """One producer. Reserve a full read, charge delivered bytes until BIO consumes them."""
    def __init__(self, bulk, initial):
        self.bulk = bulk
        self.cv = threading.Condition()
        self.queue = deque()
        self.used = self.peak = self.delivered = initial
        self.stalls = 0
        self.error = None
        self.closed = False
        self.control_pending = False
        self.thread = threading.Thread(target=self._run, name='aoa-usb-reader', daemon=True)
        self.thread.start()

    def snapshot(self):
        with self.cv:
            return dict(cipher_bytes=self.used, cipher_peak_bytes=self.peak, cipher_stalls=self.stalls)

    def _run(self):
        try:
            while True:
                with self.cv:
                    if self.used > 262144-16384 or len(self.queue) >= 64:
                        self.stalls += 1
                        self.cv.wait_for(lambda: self.closed or (
                            self.used <= 262144-16384 and len(self.queue) < 64))
                    if self.closed:
                        return
                try:
                    chunk = self.bulk.read(timeout=.1)
                except socket.timeout:
                    continue
                if not chunk:
                    continue
                if len(chunk) > 16384:
                    raise NetworkError('limit')
                with self.cv:
                    if self.closed:
                        return
                    self.queue.append(chunk)
                    self.used += len(chunk)
                    self.peak = max(self.used, self.peak)
                    self.cv.notify_all()
        except Exception as exc:
            with self.cv:
                self.error = str(exc) if isinstance(exc, NetworkError) else 'usb_disconnected'
                self.cv.notify_all()

    def sync(self, pending):
        with self.cv:
            if pending != self.delivered:
                self.used -= self.delivered-pending
                self.delivered = pending
                self.cv.notify_all()

    def wake_control(self):
        with self.cv:
            self.control_pending = True
            self.cv.notify_all()

    def take(self, deadline, *, interruptible=True):
        with self.cv:
            if self.delivered > 262144-16384:
                raise NetworkError('limit')
            if not self.cv.wait_for(lambda: self.closed or self.queue or self.error or
                                    (interruptible and self.control_pending),
                                    max(0, deadline-time.monotonic())):
                raise socket.timeout()
            if self.closed:
                raise NetworkError('usb_cancelled')
            if not self.queue:
                if self.control_pending and not self.error:
                    self.control_pending = False
                    raise ControlWake()
                raise NetworkError(self.error)
            chunk = self.queue.popleft()
            self.delivered += len(chunk)
            self.cv.notify_all()
            return chunk

    def close(self):
        with self.cv:
            self.closed = True
            self.queue.clear()
            self.cv.notify_all()
        self.thread.join(.5)
        if self.thread.is_alive():
            raise NetworkError('close_timeout')


class BioTLS:
    def __init__(self, context, bulk):
        self.bulk = bulk
        self.incoming,self.outgoing = ssl.MemoryBIO(),ssl.MemoryBIO()
        self.ssl = context.wrap_bio(self.incoming,self.outgoing,server_side=True)
        self.timeout = .1
        self.reader = None
        self.write_failed = False

    def start_reader(self):
        self.reader = CipherReader(self.bulk, self.incoming.pending)

    def settimeout(self, seconds):
        self.timeout = seconds

    def _flush(self, deadline):
        if self.write_failed:
            raise NetworkError('usb_disconnected')
        if self.reader:
            self.reader.sync(self.incoming.pending)
        if self.outgoing.pending>262144:
            raise NetworkError('limit')
        while self.outgoing.pending:
            try:
                self.bulk.write(self.outgoing.read(min(16384,self.outgoing.pending)),deadline)
            except Exception:
                self.write_failed = True
                raise

    def _feed(self, deadline, *, interruptible=False):
        if self.reader:
            self.incoming.write(self.reader.take(deadline,interruptible=interruptible))
            return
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
                self._feed(deadline,interruptible=True)
            except ssl.SSLWantWriteError:
                self._flush(time.monotonic()+2)
            except ssl.SSLZeroReturnError:
                return b''

    def sendall(self, data):
        if self.write_failed:
            raise NetworkError('usb_disconnected')
        # Write complete protocol bytes without retaining an unbounded cipher buffer.
        deadline = time.monotonic()+min(self.timeout,2)
        offset = 0
        while offset<len(data):
            if time.monotonic()>=deadline:
                self.write_failed = True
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
        if self.reader:
            self.reader.close()
        # No blocking peer shutdown negotiation; bulk close remains authoritative.
        try:
            self.ssl.unwrap()
        except ssl.SSLError:
            pass
        finally:
            if not self.write_failed and not self.bulk.cancel.is_set():
                try:
                    self._flush(time.monotonic()+.5)
                except Exception:
                    pass
            self.incoming.write_eof()
            self.outgoing.read()
            self.ssl = None
