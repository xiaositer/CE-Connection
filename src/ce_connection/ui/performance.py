"""Bounded local statistics and validated START settings, no media or secrets."""
from dataclasses import dataclass


@dataclass(frozen=True)
class StreamSettings:
    max_size: int
    max_fps: int
    bit_rate: int

    def validate(self):
        for value,low,high in ((self.max_size,256,1920),(self.max_fps,1,60),(self.bit_rate,100000,20000000)):
            if type(value) is not int or not low <= value <= high:
                raise ValueError('Invalid stream settings')
        return self


@dataclass(frozen=True)
class DecoderPerformance:
    at_ns: int
    epoch: int
    generation: int
    consumed_au: int
    codec_frames: int
    converted_frames: int
    decode_calls: int
    decode_ns: int
    convert_ns: int
    overwritten_images: int


class RateWindow:
    """One previous snapshot only; never compares PTS or different clocks."""
    def __init__(self):
        self.previous = None

    def sample(self, snapshot, presented_calls, present_ns=0):
        previous,self.previous=self.previous,(snapshot,presented_calls,present_ns)
        if previous is None:
            return None
        old,old_presented,old_present_ns=previous
        dt=(snapshot.at_ns-old.at_ns)/1_000_000_000
        if dt <= 0 or (snapshot.epoch,snapshot.generation)!=(old.epoch,old.generation):
            return None
        values=(snapshot.codec_frames-old.codec_frames,presented_calls-old_presented,
                snapshot.decode_ns-old.decode_ns,snapshot.convert_ns-old.convert_ns,
                snapshot.decode_calls-old.decode_calls,snapshot.converted_frames-old.converted_frames,present_ns-old_present_ns)
        if any(value<0 for value in values):
            return None
        decoded,presented,decode_ns,convert_ns,calls,converted,display_ns=values
        return (decoded/dt,presented/dt,decode_ns/calls/1e6 if calls else 0.0,
                convert_ns/converted/1e6 if converted else 0.0,display_ns/presented/1e6 if presented else 0.0)


class NetworkRateWindow:
    """Uses only the frozen NetworkMetrics contract, with its own local clock."""
    def __init__(self):
        self.previous = None

    def sample(self, snapshot):
        old,self.previous=self.previous,snapshot
        if old is None:
            return None
        dt=(snapshot.sampled_at_ns-old.sampled_at_ns)/1_000_000_000
        if dt <= 0 or (snapshot.epoch,snapshot.generation)!=(old.epoch,old.generation):
            return None
        deltas=tuple(getattr(snapshot,key)-getattr(old,key) for key in
                     ('frames_received','frames_accepted','video_bytes_received','backpressure_events','idr_requests'))
        if any(value<0 for value in deltas):return None
        return deltas[0]/dt,deltas[1]/dt,deltas[2]*8/dt/1e6,deltas[3],deltas[4]
