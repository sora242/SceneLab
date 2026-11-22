"""CPU-only MP4 assembly. Run with a Python environment providing PyAV and NumPy."""
import json
import os
import sys
import time
from fractions import Fraction
from pathlib import Path


def save_state(path, state):
    state['updated_at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(json.dumps(state, ensure_ascii=False, indent=2).encode('utf-8'))
    for attempt in range(25):
        try:
            tmp.replace(path)
            return
        except PermissionError as exc:
            if getattr(exc, 'winerror', None) not in (5, 32) or attempt == 24:
                raise
            time.sleep(0.02)


def render(spec, output, state_path):
    import av
    import numpy as np
    width, height = int(spec['width']), int(spec['height'])
    if width < 2 or height < 2 or width > 4096 or height > 4096 or width % 2 or height % 2:
        raise ValueError('出力サイズが不正です。')
    partial = output.with_suffix('.partial.mp4')
    state = {k: v for k, v in spec.items() if k not in ('inputs',)}
    state.update(status='running', stage='書き出しを準備しています。', completed_cuts=0)
    save_state(state_path, state)
    started = time.monotonic()
    video_cursor = audio_cursor = 0
    try:
        with av.open(str(partial), 'w', format='mp4', options={'movflags': '+faststart'}) as container:
            vout = container.add_stream('libx264', rate=24)
            vout.width, vout.height, vout.pix_fmt = width, height, 'yuv420p'
            vout.codec_context.thread_count = max(1, min(8, (os.cpu_count() or 2)//2))
            vout.options = {'crf': '18', 'preset': 'veryfast'}
            aout = container.add_stream('aac', rate=48000)
            aout.layout, aout.bit_rate = 'stereo', 192000

            def emit_video(frame):
                nonlocal video_cursor
                if frame.width * height == frame.height * width:
                    result = frame.reformat(width=width, height=height, format='yuv420p')
                else:
                    scale = min(width/frame.width, height/frame.height)
                    w, h = max(2, int(frame.width*scale)//2*2), max(2, int(frame.height*scale)//2*2)
                    pixels = frame.reformat(width=w, height=h, format='rgb24').to_ndarray()
                    canvas = np.zeros((height, width, 3), dtype=np.uint8)
                    x, y = (width-w)//2, (height-h)//2
                    canvas[y:y+h, x:x+w] = pixels
                    result = av.VideoFrame.from_ndarray(canvas, format='rgb24').reformat(format='yuv420p')
                result.pts, result.time_base = video_cursor, Fraction(1, 24)
                for packet in vout.encode(result):
                    container.mux(packet)
                video_cursor += 1

            for number, item in enumerate(spec['inputs'], 1):
                state.update(stage=f'カット {number} / {len(spec["inputs"])} を変換中', completed_cuts=number-1)
                save_state(state_path, state)
                trim_start=float(item.get('trim_start',0));trim_end=float(item.get('trim_end',120))
                if not 0<=trim_start<trim_end<=120: raise ValueError('採用区間が不正です。')
                clip_start = video_cursor
                with av.open(item['path']) as source:
                    if not source.streams.video:
                        raise ValueError('映像のない動画です: ' + item['cut_title'])
                    stream = source.streams.video[0]
                    rate = float(stream.average_rate or 24)
                    first_time = last_time = None
                    previous = None
                    clip_cursor = 0
                    for frame in source.decode(video=0):
                        timestamp = float(frame.time) if frame.time is not None else (0 if last_time is None else last_time + 1/rate)
                        if first_time is None:
                            first_time = timestamp
                        relative = max(0, timestamp-first_time)
                        if relative > 120:
                            raise ValueError('1カットは120秒以下にしてください。')
                        if previous is not None:
                            while trim_start+clip_cursor/24 < min(relative,trim_end)-0.000001:
                                emit_video(previous)
                                clip_cursor += 1
                        if relative>=trim_end: break
                        previous, last_time = frame, timestamp
                    if previous is None:
                        raise ValueError('動画のフレームを読み取れません: ' + item['cut_title'])
                    end = last_time-first_time+1/rate
                    while trim_start+clip_cursor/24 < min(end,trim_end)-0.000001:
                        emit_video(previous)
                        clip_cursor += 1
                # Match each clip's audio exactly to its resampled video length. Keep the
                # encoder open across cuts so AAC padding is only added at the file ends.
                sample_count = (video_cursor-clip_start)*2000
                if not sample_count: raise ValueError('採用区間に映像がありません。')
                audio = np.zeros((2, sample_count), dtype=np.float32)
                filled = 0
                audio_skip=round(trim_start*48000)
                with av.open(item['path']) as source:
                    if source.streams.audio:
                        resampler = av.AudioResampler(format='fltp', layout='stereo', rate=48000)
                        for frame in source.decode(audio=0):
                            for result in resampler.resample(frame):
                                samples = result.to_ndarray()
                                skip=min(audio_skip,samples.shape[1]);audio_skip-=skip;samples=samples[:,skip:]
                                count = min(samples.shape[1], sample_count-filled)
                                if count > 0:
                                    audio[:, filled:filled+count] = samples[:, :count]
                                    filled += count
                            if filled >= sample_count:
                                break
                        if filled < sample_count:
                            for result in resampler.resample(None):
                                samples = result.to_ndarray()
                                skip=min(audio_skip,samples.shape[1]);audio_skip-=skip;samples=samples[:,skip:]
                                count = min(samples.shape[1], sample_count-filled)
                                if count > 0:
                                    audio[:, filled:filled+count] = samples[:, :count]
                                    filled += count
                for offset in range(0, sample_count, 4096):
                    frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(audio[:, offset:offset+4096]), format='fltp', layout='stereo')
                    frame.sample_rate, frame.time_base, frame.pts = 48000, Fraction(1, 48000), audio_cursor
                    audio_cursor += frame.samples
                    for packet in aout.encode(frame):
                        container.mux(packet)
                state.update(completed_cuts=number, frames=video_cursor)
                save_state(state_path, state)
            for packet in vout.encode(None):
                container.mux(packet)
            for packet in aout.encode(None):
                container.mux(packet)
        partial.replace(output)
        state.update(status='completed', stage='MP4を書き出しました。', frames=video_cursor, duration=video_cursor/24,
                     elapsed_seconds=round(time.monotonic()-started, 3), bytes=output.stat().st_size)
        save_state(state_path, state)
    except Exception as exc:
        partial.unlink(missing_ok=True)
        state.update(status='error', stage='書き出しに失敗しました。', error=str(exc))
        save_state(state_path, state)
        raise


if __name__ == '__main__':
    spec_path = Path(sys.argv[1]).resolve()
    spec = json.loads(spec_path.read_bytes())
    render(spec, spec_path.parent / 'output.mp4', spec_path.parent / 'state.json')
