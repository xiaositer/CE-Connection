"""Offline input producer -> real session queue and CipherReader wait -> simulated HID."""
import socket
import threading
import time
from types import SimpleNamespace
from .test_hid_control import ControlQueue
from ..tls import CipherReader


def run():
    fixture=ControlQueue()
    fixture.setUp()
    session=fixture.s
    done=threading.Event()
    def read(timeout):
        done.wait(timeout)
        raise socket.timeout()
    reader=CipherReader(SimpleNamespace(read=read),0)
    session._socket=SimpleNamespace(reader=reader)
    pending=[]
    waits=[]
    times=[]
    def capture(report):
        now=time.perf_counter_ns()
        times.append(now)
        for _ in range(report[1]):
            waits.append((now-pending.pop(0))/1e6)
    session._hid.mouse.side_effect=capture
    def produce():
        for _ in range(240):
            time.sleep(.002)
            pending.append(time.perf_counter_ns())
            session.mouse_report(1,0)
    producer=threading.Thread(target=produce)
    producer.start()
    deadline=time.monotonic()+10
    try:
        while len(waits)<240 and time.monotonic()<deadline:
            session._control_tick()
            try:
                reader.take(time.monotonic()+.008)
            except socket.timeout:
                pass
        producer.join()
        assert len(waits)==240 and not pending
        print('reports',len(times),'wait_ms avg/p95/max',
              *(round(v,3) for v in (sum(waits)/240,sorted(waits)[227],max(waits))),
              'max_gap_ms',round(max((b-a)/1e6 for a,b in zip(times,times[1:])),3))
    finally:
        done.set()
        reader.close()


if __name__=='__main__':
    for _ in range(3):run()
