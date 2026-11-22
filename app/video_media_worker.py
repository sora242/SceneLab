"""CPU-only PyAV importer, run in the existing video export runtime."""
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
import av


def main():
    source, target, thumbnail, start, count = sys.argv[1:]
    start, count = float(start), int(count)
    with av.open(source) as src:
        stream = src.streams.video[0]
        if stream.width > 8192 or stream.height > 8192:
            raise ValueError('Video dimensions exceed 8192')
        source_duration = float(stream.duration * stream.time_base) if stream.duration is not None else float(src.duration or 0) / 1_000_000
        origin = float(stream.start_time * stream.time_base) if stream.start_time is not None else 0
        src.seek(int((start + origin) / stream.time_base), stream=stream, backward=True)
        scale = min(1, 1344 / max(stream.width, stream.height))
        width, height = max(2, int(stream.width*scale)//2*2), max(2, int(stream.height*scale)//2*2)
        with av.open(target, 'w') as dst:
            out = dst.add_stream('libx264', rate=24)
            out.width, out.height, out.pix_fmt = width, height, 'yuv420p'
            out.options = {'crf': '16', 'preset': 'fast'}
            previous = None
            written = 0
            last_time = 0
            def emit(frame):
                nonlocal written
                rgb = frame.reformat(width=width, height=height, format='rgb24')
                if written == 0:
                    with av.open(thumbnail, 'w', format='image2') as png:
                        encoder = png.add_stream('png', rate=1)
                        encoder.width, encoder.height, encoder.pix_fmt = width, height, 'rgb24'
                        for packet in encoder.encode(rgb): png.mux(packet)
                        for packet in encoder.encode(): png.mux(packet)
                rgb.pts, rgb.time_base = written, Fraction(1,24)
                for packet in out.encode(rgb): dst.mux(packet)
                written += 1
            for frame in src.decode(stream):
                if frame.time is None: continue
                now = float(frame.time) - origin
                last_time = now + 1 / float(stream.average_rate or 24)
                if previous is None:
                    previous = frame
                while written < count and start + written/24 <= now + 1e-6:
                    emit(frame if abs(start + written/24 - now) < 1e-6 else previous)
                previous = frame
                if written >= count: break
            while previous is not None and written < count and start + written/24 < last_time - 1e-6:
                emit(previous)
            if written != count:
                raise ValueError('Requested interval exceeds video duration')
            for packet in out.encode(): dst.mux(packet)
    print(json.dumps({'frames':written, 'source_duration':source_duration or last_time}))

def edge_frame(source, target, *, first):
    edge = None
    with av.open(source) as src:
        stream = src.streams.video[0]
        if max(stream.width, stream.height) > 8192:
            raise ValueError('Video dimensions exceed 8192')
        for frame in src.decode(stream):
            edge = frame
            if first:
                break
        if edge is None:
            raise ValueError('No video frames')
        write_png(edge, target)


def write_png(frame, target):
    with av.open(target, 'w', format='image2') as dst:
        out = dst.add_stream('png', rate=1)
        out.width, out.height, out.pix_fmt = frame.width, frame.height, 'rgb24'
        for packet in out.encode(frame.reformat(format='rgb24')):
            dst.mux(packet)
        for packet in out.encode():
            dst.mux(packet)


def inspect_mp4(source, thumbnail):
    with av.open(source) as src:
        if 'mp4' not in src.format.name.split(',') or not src.streams.video:
            raise ValueError('Expected an MP4 video')
        stream = src.streams.video[0]
        if not 0 < min(stream.width, stream.height) <= max(stream.width, stream.height) <= 8192:
            raise ValueError('Video dimensions exceed 8192')
        duration = float(stream.duration * stream.time_base) if stream.duration is not None else float(src.duration or 0) / 1_000_000
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError('Video duration is unavailable')
        first = next(src.decode(stream), None)
        if first is None:
            raise ValueError('No video frames')
        write_png(first, thumbnail)
        print(json.dumps({'width': stream.width, 'height': stream.height, 'actual_duration': duration}))


if __name__ == '__main__':
    if sys.argv[1] in ('--first', '--last'): edge_frame(sys.argv[2], sys.argv[3], first=sys.argv[1] == '--first')
    elif sys.argv[1] == '--inspect-mp4': inspect_mp4(sys.argv[2], sys.argv[3])
    else: main()
