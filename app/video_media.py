"""Validated, scene-owned silent video guide/reference imports."""
import base64
import json
import math
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
import video_export


def asset_path(pid, asset):
    import re, video_projects
    if not isinstance(asset, str) or not re.fullmatch(r'clip_[a-f0-9]{32}', asset):
        raise ValueError('動画素材IDが不正です。')
    return video_projects.project_dir(pid) / (asset + '.mp4')


def number(value, label, low, high):
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(label + 'が不正です。')
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(label + 'の範囲を確認してください。')
    return result


def video_file_data(body):
    value = body.get('video_data', '')
    if not isinstance(value, str) or ',' not in value or len(value) > 140_000_000:
        raise ValueError('動画は100MB以下で指定してください。')
    raw = base64.b64decode(value.split(',', 1)[1], validate=True)
    if not raw or len(raw) > 100_000_000:
        raise ValueError('動画は100MB以下で指定してください。')
    return raw


def import_saved_video(body, created):
    import video
    label = str(body.get('label') or '')
    if Path(label).suffix.lower() != '.mp4':
        raise ValueError('MP4ファイルを選択してください。')
    raw = video_file_data(body)
    vid = 'vid_' + uuid.uuid4().hex
    video.DATA.mkdir(parents=True, exist_ok=True)
    target = video.path_for(vid)
    thumbnail = video.path_for(vid, '.start.png')
    metadata = video.path_for(vid, '.json')
    created.extend((target, thumbnail, metadata))
    target.write_bytes(raw)
    worker = Path(__file__).with_name('video_media_worker.py')
    result = subprocess.run([video_export.find_python(), str(worker), '--inspect-mp4', str(target), str(thumbnail)],
                            capture_output=True, timeout=120, **video_export.process_options())
    if result.returncode or not thumbnail.is_file():
        raise ValueError('MP4を読み込めませんでした。ファイル形式を確認してください。')
    settings = json.loads(result.stdout)
    item = {**settings, 'id': vid, 'url': '/video-file?id=' + vid, 'label': label[:200],
            'prompt': '', 'created_at': time.strftime('%Y-%m-%dT%H:%M:%S')}
    metadata.write_bytes(json.dumps(item, ensure_ascii=False).encode('utf-8'))
    return vid


def clip_source_path(pid, asset):
    return asset_path(pid, asset).with_suffix('.source.mp4')


def import_clip(pid, body, reference=False, *, existing=None):
    import video
    import video_projects
    start = number(body.get('start', 0), '切り出し開始秒', 0, 86400)
    duration = number(body.get('duration', 2), '切り出す秒数', 2 if reference else 5/24, 15)
    frames = round(duration * 24)
    if not reference:
        frames -= (frames - 5) % 17
    vid = body.get('video_id') if existing is None else None
    original = video.path_for(vid) if vid else None
    offset = 0
    source_asset = None
    if existing is not None:
        source_asset = existing.get('source_asset')
        if source_asset:
            original = clip_source_path(pid, source_asset)
            offset = existing.get('source_offset', 0)
        else:
            original = asset_path(pid, existing['asset'])
            offset = existing.get('start', 0)
    if start < offset:
        raise ValueError('使用区間が元の動画素材の範囲を超えています。')
    video_ids = (vid,) if vid else ()
    video_projects.reserve_video_inputs(video_ids)
    try:
        with tempfile.TemporaryDirectory(prefix='scenelab_clip_') as temp:
            source = Path(temp) / 'input.mp4'
            if original:
                if not original.is_file():
                    raise ValueError('保存済み動画が見つかりません。')
                source = original
            else:
                source.write_bytes(video_file_data(body))
            asset = 'clip_' + uuid.uuid4().hex
            target = asset_path(pid, asset)
            thumbnail = target.with_suffix('.png')
            saved_source = clip_source_path(pid, asset) if source_asset is None else None
            python = video_export.find_python()
            command = [python, str(Path(__file__).with_name('video_media_worker.py')), str(source), str(target), str(thumbnail), str(start - offset), str(frames)]
            try:
                result = subprocess.run(command, capture_output=True, timeout=120, **video_export.process_options())
                if result.returncode:
                    raise ValueError('動画区間を読み込めませんでした。指定区間が動画内に収まっているか確認してください。')
                meta = json.loads(result.stdout)
                if saved_source is not None:
                    shutil.copyfile(source, saved_source)
                return {
                    'asset': asset, 'frames': meta['frames'], 'duration': meta['frames']/24, 'start': start,
                    'end': round(start + duration, 6), 'source_asset': source_asset or asset,
                    'source_offset': offset, 'source_duration': meta.get('source_duration') or duration,
                    'label': str((existing or {}).get('label') or body.get('label') or vid or '動画ファイル')[:100],
                }
            except Exception:
                target.unlink(missing_ok=True)
                thumbnail.unlink(missing_ok=True)
                if saved_source is not None:
                    saved_source.unlink(missing_ok=True)
                raise
    finally:
        video_projects.release_video_inputs(video_ids)


FRAME_CACHE_LOCK = threading.Lock()


def first_frame_path(vid):
    return cached_frame_path(vid, first=True)


def last_frame_path(vid):
    return cached_frame_path(vid, first=False)


def write_frame_thumbnail(source, target, *, first=True):
    worker = Path(__file__).with_name('video_media_worker.py')
    result = subprocess.run(
        [video_export.find_python(), str(worker), '--first' if first else '--last', str(source), str(target)],
        capture_output=True, timeout=120, **video_export.process_options(),
    )
    if result.returncode or not target.is_file():
        raise ValueError('動画の先頭フレームを読み込めませんでした。' if first else '動画の最終フレームを読み込めませんでした。')


def cached_frame_path(vid, *, first):
    import video
    source = video.path_for(vid)
    target = video.path_for(vid, '.start.png' if first else '.end.png')
    if not source.is_file():
        raise ValueError('保存済み動画が見つかりません。')
    if target.is_file():
        return target
    with FRAME_CACHE_LOCK:
        if target.is_file():
            return target
        temp = target.with_suffix('.tmp.png')
        try:
            write_frame_thumbnail(source, temp, first=first)
            temp.replace(target)
            return target
        finally:
            temp.unlink(missing_ok=True)
