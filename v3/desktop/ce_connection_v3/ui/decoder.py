"""Bounded offline H.264 worker, independent of the network wire protocol."""
import re
from collections import deque
import threading
import time
from .performance import DecoderPerformance


class StageTiming:
    """A single owner's cumulative and current-window aggregates."""
    def __init__(self, name):
        self.prefix = 'stage_' + name + '_'
        self.n = self.total = self.peak = 0
        self.win_n = self.win_total = self.win_peak = 0

    def add(self, ns):
        self.n += 1
        self.total += ns
        self.peak = max(ns, self.peak)
        self.win_n += 1
        self.win_total += ns
        self.win_peak = max(ns, self.win_peak)

    def snapshot(self, reset=False):
        p = self.prefix
        result = {p+'n': self.n, p+'sum_us': self.total//1000, p+'max_us': self.peak//1000,
                  p+'win_n': self.win_n, p+'win_sum_us': self.win_total//1000,
                  p+'win_max_us': self.win_peak//1000}
        if reset:
            self.win_n = self.win_total = self.win_peak = 0
        return result


class Decoder:
    def __init__(self, source=None, notify=None, source_ready=None):
        self.paused = False
        self.source = source
        self.notify = notify
        self.notification_pending = False
        self.consumed = self.decoded = 0
        self.codec_frames = self.decode_calls = 0
        self.decode_ns = self.convert_ns = self.overwritten_images = 0
        self.last_pts = self.last_generation = 0
        self.lock = threading.Lock()
        self.decode_stage = StageTiming('decode')
        self.convert_stage = StageTiming('convert')
        self.wake = source_ready if source_ready is not None else threading.Event()
        self.idle_wait = .005 if source is not None and source_ready is None else .1
        self.queue = deque()
        self.byte_count = 0
        self.epoch = 0
        self.image = None
        self.error = None
        self.closed = False
        self.thread = threading.Thread(target=self._run, daemon=True, name="ce-h264")
        self.thread.start()

    def reset(self):
        with self.lock:
            self.epoch += 1
            self.queue.clear()
            self.byte_count = 0
            self.image = None
            self.error = None

    def suspend(self):
        with self.lock:
            self.paused = True
        self.reset()

    def push(self, video):
        if self.source is not None:
            raise RuntimeError("push is not allowed with a continuous source")
        with self.lock:
            if self.closed:
                return
            if len(self.queue) >= 3 or self.byte_count + len(video.data) > 8 * 1024 * 1024:
                self.queue.clear()
                self.byte_count = 0
                self.image = None
                self.epoch += 1
                self.error = "queue_limit"
                return
            self.queue.append((self.epoch, video))
            self.byte_count += len(video.data)
        self.wake.set()

    def take(self):
        image,error=self.take_timed()
        return (image[:2] if image else None),error

    def stage_snapshot(self, reset=False):
        with self.lock:
            return self.decode_stage.snapshot(reset) | self.convert_stage.snapshot(reset)

    def take_timed(self):
        with self.lock:
            image, error = self.image, self.error
            self.image, self.error = None, None
            self.notification_pending = False
            return image, error

    def stats(self):
        with self.lock:
            return self.consumed, self.decoded, self.last_generation, self.last_pts

    def performance_snapshot(self):
        with self.lock:
            return DecoderPerformance(time.perf_counter_ns(), self.epoch, self.last_generation,
                self.consumed, self.codec_frames, self.decoded, self.decode_calls,
                self.decode_ns, self.convert_ns, self.overwritten_images)

    def _notify(self):
        with self.lock:
            emit = not self.closed and not self.notification_pending and self.notify is not None
            if emit:
                self.notification_pending = True
        if emit:
            self.notify()

    def close(self, timeout=.5):
        self.reset()
        with self.lock:
            self.closed = True
        self.wake.set()
        self.thread.join(timeout)
        return not self.thread.is_alive()

    def _run(self):
        codec = None
        current = None
        failure_code = "decoder_init"
        try:
            import av
            from PySide6.QtGui import QImage
            while True:
                with self.lock:
                    if self.closed:
                        return
                    item = self.queue.popleft() if self.queue else None
                    if item:
                        self.byte_count -= len(item[1].data)
                    if self.queue:
                        self.wake.set()
                if item is None and self.source is not None:
                    with self.lock:
                        epoch = self.epoch
                        paused = self.paused
                    video = None if paused else self.source()
                    if video is not None:
                        item = epoch, video
                if item is None:
                    self.wake.wait(self.idle_wait)
                    self.wake.clear()
                    continue
                epoch, video = item
                with self.lock:
                    if self.closed:
                        return
                    self.consumed += 1
                    self.last_generation = video.generation
                    self.last_pts = video.presentation_time_us
                failure_code = "decode_error"
                key = (epoch, video.generation)
                if key != current:
                    if not video.is_idr:
                        continue
                    if not any(nal and (nal[0] & 31) == 5 for nal in re.split(b"\\x00\\x00\\x00?\\x01", video.data)[1:]):
                        failure_code = "idr_missing"
                        raise ValueError("IDR flag without IDR NAL")
                    codec = av.CodecContext.create("h264", "r")
                    codec.thread_count = 1
                    current = key
                    config = video.config
                    csd = config.csd
                else:
                    csd = b""
                started = time.perf_counter_ns()
                packet = av.Packet(csd + video.data)
                received_ns = getattr(video,'received_ns',None)
                if type(received_ns) is int:
                    packet.pts = received_ns
                frames = codec.decode(packet)
                elapsed = time.perf_counter_ns() - started
                with self.lock:
                    self.decode_calls += 1
                    self.decode_stage.add(elapsed)
                    self.decode_ns += elapsed
                    self.codec_frames += len(frames)
                for frame in frames:
                    if (frame.width, frame.height) != (video.config.width, video.config.height):
                        failure_code = "dimension_mismatch"
                        raise ValueError("Decoded dimensions differ from config")
                    started = time.perf_counter_ns()
                    rgb = frame.reformat(format="rgb24")
                    plane = rgb.planes[0]
                    # Borrow only while rgb is live; the cropped copy owns its pixels.
                    image = QImage(memoryview(plane),rgb.width,rgb.height,plane.line_size,
                                   QImage.Format.Format_RGB888).copy(*video.config.content_rect)
                    elapsed = time.perf_counter_ns() - started
                    with self.lock:
                        if epoch == self.epoch and not self.closed:
                            self.convert_ns += elapsed
                            self.convert_stage.add(elapsed)
                            if self.image is not None:
                                self.overwritten_images += 1
                            self.image = (video.generation, image, frame.pts, frame.width, frame.height,
                                          time.perf_counter_ns())
                            self.decoded += 1
                    self._notify()
        except Exception:
            with self.lock:
                self.image = None
                self.error = failure_code
            self._notify()
