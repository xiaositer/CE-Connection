"""Offline synthetic H.264 decoding feasibility probe; never opens a network socket."""
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import tempfile


def main():
    import av
    from PySide6.QtGui import QImage

    output = Path(tempfile.mkdtemp(prefix="ce-h264-probe-"))
    encoder = av.CodecContext.create("libx264", "w")
    encoder.width, encoder.height = 128, 72
    encoder.pix_fmt = "yuv420p"
    encoder.time_base = Fraction(1, 30)
    encoder.options = {"preset": "ultrafast", "tune": "zerolatency", "crf": "18"}
    packets = []
    for index in range(12):
        frame = av.VideoFrame(128, 72, "rgb24")
        plane = frame.planes[0]
        data = bytearray(plane.buffer_size)
        for y in range(72):
            for x in range(128):
                offset = y * plane.line_size + x * 3
                data[offset:offset + 3] = bytes(((x + index * 17) % 256, y * 3, index * 20))
        plane.update(data)
        frame.pts = index
        packets.extend(encoder.encode(frame))
    packets.extend(encoder.encode(None))
    stream = b"".join(bytes(packet) for packet in packets)
    (output / "synthetic.h264").write_bytes(stream)
    decoder = av.CodecContext.create("h264", "r")
    frames = []
    # Intentionally cut across NAL and packet boundaries, including SPS/PPS.
    for offset in range(0, len(stream), 137):
        for packet in decoder.parse(stream[offset:offset + 137]):
            frames.extend(decoder.decode(packet))
    for packet in decoder.parse():
        frames.extend(decoder.decode(packet))
    frames.extend(decoder.decode(None))
    hashes = []
    for frame in frames:
        rgb = frame.reformat(format="rgb24")
        image = QImage(bytes(rgb.planes[0]), rgb.width, rgb.height,
                       rgb.planes[0].line_size, QImage.Format.Format_RGB888).copy()
        assert not image.isNull()
        assert (image.width(), image.height()) == (128, 72)
        hashes.append(hashlib.sha256(bytes(image.constBits())).hexdigest())
    assert len(frames) == 12, len(frames)
    assert len(set(hashes)) == 12, "Expected temporally distinct decoded frames"
    assert image.save(str(output / "last-frame.png"))
    result = {"source": "locally generated 12 changing RGB patterns, libx264 Annex B; no phone",
              "av_version": av.__version__, "libraries": av.library_versions,
              "input_bytes": len(stream), "input_sha256": hashlib.sha256(stream).hexdigest(),
              "decoded_frames": len(frames), "unique_rgb_hashes": len(set(hashes)),
              "dimensions": [128, 72], "last_rgb_sha256": hashes[-1],
              "output_directory": str(output), "result": "offline decode only; not screen mirroring"}
    (output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
