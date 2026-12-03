"""Export snapshots and background assembly using the available ComfyUI Python."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote
from video_export_worker import save_state
from api_errors import RequestBusyError
import video_projects

HERE = Path(__file__).resolve().parent
WORK = threading.Lock()
DELIVERY_LOCK = threading.Lock()
EXPORT_TEMP = tempfile.TemporaryDirectory(prefix='scenelab-exports-')
RUNTIME = None
RUNTIME_LOCK = threading.Lock()


def process_options():
    return {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}


def find_python():
    global RUNTIME
    with RUNTIME_LOCK:
        if RUNTIME and Path(RUNTIME).is_file():
            return RUNTIME
        configured = os.environ.get('SCENELAB_VIDEO_PYTHON', '').strip().strip('"')
        candidates = [configured] if configured else []
        candidates.append(sys.executable)
        root = HERE.parent.parent
        for parent in (root, root.parent):
            for relative in ('StabilityMatrix/Data/Packages/ComfyUI/venv/Scripts/python.exe',
                             'ComfyUI/venv/Scripts/python.exe', 'ComfyUI/.venv/Scripts/python.exe',
                             'ComfyUI_windows_portable/python_embeded/python.exe'):
                candidates.append(str(parent / relative))
        for candidate in dict.fromkeys(candidates):
            if not candidate or not Path(candidate).is_file():
                continue
            try:
                result = subprocess.run([candidate, '-c', "import av,numpy; av.codec.Codec('libx264','w'); av.codec.Codec('aac','w')"],
                                        capture_output=True, timeout=15, **process_options())
                if result.returncode == 0:
                    RUNTIME = candidate
                    return candidate
            except (OSError, subprocess.TimeoutExpired):
                continue
        raise ValueError('MP4書き出し用のPyAVが見つかりません。ComfyUIのPythonを環境変数SCENELAB_VIDEO_PYTHONで指定してください。詳しくは説明書の「ComfyUIと動画モデル」を参照してください。')


def folder(pid, eid):
    if not isinstance(eid, str) or not re.fullmatch(r'export_[a-f0-9]{32}', eid):
        raise ValueError('書き出しIDが不正です。')
    video_projects.project_dir(pid)  # Validate the project ID before resolving a temporary path.
    return Path(EXPORT_TEMP.name) / pid / eid


def state(pid, eid):
    target = folder(pid, eid)
    item = json.loads((target / 'state.json').read_bytes())
    if item['status'] == 'completed':
        if (target / '.ready').is_file():
            item['url'] = '/video-project-export-file?id=' + pid + '&export_id=' + eid
        else:
            item.update(status='running', stage='MP4の書き出しを仕上げています…')
    return item


def expire(target):
    with DELIVERY_LOCK:
        shutil.rmtree(target, ignore_errors=True)


def download(handler, pid, eid):
    target = folder(pid, eid)
    with DELIVERY_LOCK:
        item = state(pid, eid)
        if item['status'] != 'completed':
            raise RequestBusyError('MP4の書き出しが完了していません。')
        title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', item['project_title']).rstrip('. ')[:100] or 'SceneLab'
        filename = quote(title + '.mp4', safe='')
        import media_tools
        source=target/'output.mp4'
        cleaned=media_tools.clean_video_path(source) if media_tools.settings()['remove_metadata'] else source
        with cleaned.open('rb') as stream:
            handler.send_response(200)
            handler.send_header('Content-Type', 'video/mp4')
            handler.send_header('Content-Length', str(os.fstat(stream.fileno()).st_size))
            handler.send_header('Cache-Control', 'no-store')
            handler.send_header('Content-Disposition', f"attachment; filename=SceneLab.mp4; filename*=UTF-8''{filename}")
            handler.end_headers()
            shutil.copyfileobj(stream, handler.wfile, length=1024 * 1024)
            handler.wfile.flush()
        if cleaned!=source: cleaned.unlink(missing_ok=True)
        shutil.rmtree(target, ignore_errors=True)


def snapshot(pid):
    import video
    with video_projects.LOCK:
        project = video_projects.read(pid)
        inputs, cuts = [], []
        for cut in project['cuts']:
            vid = cut['adopted_video_id']
            if not vid:
                continue
            item = video_projects.video_item(vid)
            selected=video_projects.adopted_range(cut,item)
            cuts.append({'cut_id': cut['id'], 'cut_title': cut['title'], 'video_id': vid,'range':selected})
            inputs.append({'path': str(video.path_for(vid).resolve()), 'cut_title': cut['title'],'trim_start':selected['start'],'trim_end':selected['end']})
        if not cuts:
            raise ValueError('カットに動画を採用してから書き出してください。')
        first = video_projects.video_item(cuts[0]['video_id'])
        return {'project_id': pid, 'project_title': project['title'], 'cuts': cuts, 'inputs': inputs,
                'total_project_cuts': len(project['cuts']), 'width': first['width'], 'height': first['height'], 'fps': 24}


def launch(pid):
    if not WORK.acquire(blocking=False):
        raise RequestBusyError('別のMP4を書き出し中です。完了してから実行してください。')
    video_ids = ()
    target = None
    try:
        with video_projects.LOCK:
            spec = snapshot(pid)
            video_ids = tuple(cut['video_id'] for cut in spec['cuts'])
            video_projects.reserve_video_inputs(video_ids)
        python = find_python()
        eid = 'export_' + uuid.uuid4().hex
        target = folder(pid, eid)
        target.mkdir(parents=True)
        spec.update(id=eid, created_at=time.strftime('%Y-%m-%dT%H:%M:%S'))
        (target / 'spec.json').write_bytes(json.dumps(spec, ensure_ascii=False, indent=2).encode('utf-8'))
        item = {k: v for k, v in spec.items() if k != 'inputs'}
        item.update(status='running', stage='MP4書き出しを開始しています。', completed_cuts=0)
        (target / 'state.json').write_bytes(json.dumps(item, ensure_ascii=False).encode('utf-8'))
        threading.Thread(target=run, args=(python, target, video_ids), daemon=True).start()
        return item
    except Exception:
        if target is not None:
            expire(target)
        video_projects.release_video_inputs(video_ids)
        WORK.release()
        raise


def run(python, target, video_ids):
    try:
        with (target / 'worker.log').open('wb') as log:
            result = subprocess.run([python, str(HERE / 'video_export_worker.py'), str(target / 'spec.json')],
                                    stdout=log, stderr=log, timeout=1800, **process_options())
        if result.returncode:
            item = json.loads((target / 'state.json').read_bytes())
            if item['status'] != 'error':
                raise RuntimeError('動画の変換に失敗しました。worker.logを確認してください。')
        elif json.loads((target / 'state.json').read_bytes())['status'] != 'completed':
            raise RuntimeError('書き出しの完了を確認できませんでした。')
        else:
            (target / '.ready').touch()
    except Exception as exc:
        item = json.loads((target / 'state.json').read_bytes())
        item.update(status='error', stage='書き出しに失敗しました。', error=str(exc))
        save_state(target / 'state.json', item)
    finally:
        video_projects.release_video_inputs(video_ids)
        WORK.release()
        timer = threading.Timer(600, expire, args=(target,))
        timer.daemon = True
        timer.start()
