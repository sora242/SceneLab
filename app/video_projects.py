"""Persistent shot planning and video selection for local animation projects."""
import json
import re
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from api_errors import RequestBusyError
from storage_paths import DATA_DIR

DATA = DATA_DIR / 'video_projects'
MAX_SCENES = 50
LOCK = threading.RLock()
VIDEO_INPUT_LOCK = threading.Lock()
VIDEO_INPUTS = {}
SETTING_KEYS = ('width', 'height', 'duration', 'steps', 'seed', 'generation_mode', 'turbo_variant', 'frame_fit', 'sampler_name', 'scheduler')


def reserve_video_inputs(video_ids):
    with VIDEO_INPUT_LOCK:
        for vid in video_ids:
            VIDEO_INPUTS[vid] = VIDEO_INPUTS.get(vid, 0) + 1


def release_video_inputs(video_ids):
    with VIDEO_INPUT_LOCK:
        for vid in video_ids:
            count = VIDEO_INPUTS[vid] - 1
            if count:
                VIDEO_INPUTS[vid] = count
            else:
                del VIDEO_INPUTS[vid]


def check_candidate_removal(vid):
    with VIDEO_INPUT_LOCK:
        if isinstance(vid, str) and vid in VIDEO_INPUTS:
            raise RequestBusyError('この動画は書き出しまたは切り出しに使用中です。処理の完了後に削除してください。')


def project_dir(pid):
    if not isinstance(pid, str) or not re.fullmatch(r'project_[a-f0-9]{32}', pid):
        raise ValueError('作品IDが不正です。')
    return DATA / pid


def read(pid):
    return json.loads((project_dir(pid) / 'project.json').read_text(encoding='utf-8'))


def write(project):
    folder = project_dir(project['id'])
    folder.mkdir(parents=True, exist_ok=True)
    project['updated_at'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    tmp = folder / 'project.json.tmp'
    tmp.write_bytes(json.dumps(project, ensure_ascii=False, indent=2).encode('utf-8'))
    tmp.replace(folder / 'project.json')


def cut_by_id(project, cid):
    for cut in project['cuts']:
        if cut['id'] == cid:
            return cut
    raise ValueError('シーンが見つかりません。')


def image_path(pid, asset):
    if not isinstance(asset, str) or not re.fullmatch(r'source_[a-f0-9]{32}', asset):
        raise ValueError('元絵IDが不正です。')
    return project_dir(pid) / (asset + '.png')


def source(pid, cid=None):
    with LOCK:
        project = read(pid)
        asset = cut_by_id(project, cid)['source_id']
        if not asset:
            raise ValueError('このシーンの開始画像を選択してください。')
        return image_path(pid, asset).read_bytes()


def text(value, maximum, label):
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError(label + 'の文字数を確認してください。')
    return value


def cut_settings(values):
    import video
    mode = values.get('generation_mode', 'i2v')
    profile = video.mode_config(mode, values.get('turbo_variant'))
    defaults = {'width': 640, 'height': 640, 'duration': 4, 'steps': profile['steps'], 'seed': '', 'generation_mode': mode, 'turbo_variant': profile['variant'], 'frame_fit':'contain', 'sampler_name':'', 'scheduler':''}
    cfg = video.settings({**{k: values.get(k, defaults[k]) for k in SETTING_KEYS}, 'prompt': values.get('prompt') or 'Subtle motion.'})
    return {**{k: cfg[k] for k in SETTING_KEYS}, 'seed': '' if values.get('seed', '') in ('', None) else cfg['seed']}


def new_cut(number, values=None):
    return {'id': 'cut_' + uuid.uuid4().hex, 'title': f'シーン {number}', 'notes': '', 'prompt': '',
            'motion_request': '', 'prompt_shot_count': '', 'llm_prompt_source': None, 'source_id': None, 'last_source_id': None, 'reference_videos': [], 'guides': [], 'references': [], 'scene_context': '', 'prompt_override': '',
            'takes': [], 'adopted_video_id': None, **cut_settings(values or {})}


def prompt_inputs(cut):
    import video_prompt
    mode = cut['generation_mode']
    inputs = {
        'mode': mode,
        'request': cut.get('motion_request', ''),
        'duration': cut['duration'],
        'shots': cut.get('prompt_shot_count') or '',
    }
    if mode in ('i2v', 'fl2v', 'guide'):
        inputs['frame_fit'] = cut.get('frame_fit', 'contain')
    if mode in ('i2v', 'fl2v'):
        inputs.update(source_id=cut.get('source_id'), first_description=cut.get('first_frame_description', ''))
    if mode == 'fl2v':
        inputs.update(last_source_id=cut.get('last_source_id'), last_description=cut.get('last_frame_description', ''))
    if mode == 'reference' and (cut.get('references') or cut.get('reference_videos')):
        inputs['references'] = video_prompt.reference_signature(cut)
    if mode == 'guide':
        inputs['guides'] = video_prompt.guide_signature(cut)
    return inputs


def prompt_status(cut):
    import video
    if not (cut.get('prompt') or '').strip():
        return 'missing'
    saved = cut.get('prompt_inputs')
    stale = saved != prompt_inputs(cut) if saved is not None else bool(video.prompt_warnings(cut))
    return 'stale' if stale else 'ready'


def public(project):
    import video
    result = json.loads(json.dumps(project))
    result['scene_limit'] = MAX_SCENES
    result['video_items'] = {}
    for cut in result['cuts']:
        cut['prompt_status'] = prompt_status(cut)
        cut.pop('prompt_inputs', None)
        for ref in cut.get('references', []):
            ref['url'] = '/video-project-image?id=' + project['id'] + '&asset=' + ref['project_source']['asset']
        cut['last_source_url'] = '/video-project-image?id=' + project['id'] + '&asset=' + cut['last_source_id'] if cut.get('last_source_id') else None
        for clip in cut.get('reference_videos', []) + [g for g in video.guides_from(cut) if g['kind']=='video']:
            clip['url'] = '/video-project-clip?id='+project['id']+'&asset='+clip['asset']
        cut['guides']=video.guides_from(cut)
        for guide in cut['guides']:
            if guide['kind']=='image': guide['url']='/video-project-image?id='+project['id']+'&asset='+guide['source']['project_source']['asset']
        if cut.get('guide'): cut['guide']=cut['guides'][0]
        cut['source_url'] = '/video-project-image?id=' + project['id'] + '&asset=' + cut['source_id'] if cut['source_id'] else None
        for vid in cut['takes']:
            try:
                item = json.loads(video.path_for(vid, '.json').read_bytes())
                if video.path_for(vid).is_file():
                    result['video_items'][vid] = item
            except (OSError, ValueError):
                continue
    return result


def get(pid):
    with LOCK:
        return public(read(pid))


def listing():
    with LOCK:
        result = []
        if DATA.exists():
            for folder in DATA.glob('project_*'):
                try:
                    p = read(folder.name)
                    result.append({k: p[k] for k in ('id', 'title', 'updated_at')})
                except (OSError, ValueError, KeyError):
                    continue
        return sorted(result, key=lambda p: p['updated_at'], reverse=True)


def create(body, bridge):
    import video
    title = text(body.get('title', ''), 100, 'テーマ名').strip()
    if not title:
        raise ValueError('テーマ名を入力してください。')
    values = body.get('settings') or {}
    if not isinstance(values, dict):
        raise ValueError('生成設定が不正です。')
    cuts = [new_cut(1, values)]
    with LOCK:
        pid = 'project_' + uuid.uuid4().hex
        project = {'id': pid, 'title': title, 'created_at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'cuts': cuts}
        project_dir(pid).mkdir(parents=True)
        write(project)
        return public(project)


def video_item(vid):
    import video
    if not video.path_for(vid).is_file():
        raise ValueError('動画ファイルが見つかりません。')
    return json.loads(video.path_for(vid, '.json').read_bytes())


def adopted_range(cut,item):
    import math
    duration=float(item.get('actual_duration') or (item.get('frames',0)/24) or 120)
    saved=cut.get('take_ranges',{}).get(item['id'],{})
    start=float(saved.get('start',0));end=float(saved.get('end',duration))
    if not all(math.isfinite(v) for v in (start,end,duration)) or not 0<=start<end<=duration+0.000001:
        raise ValueError('採用区間は動画内で、開始より終了を後にしてください。')
    return {'start':start,'end':end}


def video_sidecar_files(vid):
    import video
    source = video.path_for(vid)
    return [
        path for path in source.parent.glob(vid + '.*')
        if path.is_file() and re.fullmatch(
            r'\.(?:png|(?:start|end|last|reference_\d+)\.png|guide_\d+\.(?:png|mp4)|refvideo_\d+\.mp4)',
            path.name[len(vid):],
        )
    ]


def copy_video_files(vid, copy_id, item, created):
    import video
    files = [video.path_for(vid), *video_sidecar_files(vid)]
    for path in files:
        target = video.path_for(copy_id, path.name[len(vid):])
        created.append(target)
        shutil.copyfile(path, target)
    metadata = video.path_for(copy_id, '.json')
    created.append(metadata)
    metadata.write_bytes(json.dumps({
        **item, 'id': copy_id, 'url': '/video-file?id=' + copy_id, 'copied_from_video_id': vid,
    }, ensure_ascii=False).encode('utf-8'))


def attach(pid, cid, vid, adopt=False, copy_saved=False, upload=None):
    with LOCK:
        project = read(pid)
        cut = cut_by_id(project, cid)
        created = []
        try:
            if upload is not None:
                import video_media
                vid = video_media.import_saved_video(upload, created)
            else:
                item = video_item(vid)
            if copy_saved and vid not in cut['takes']:
                for candidate in cut['takes']:
                    try:
                        if video_item(candidate).get('copied_from_video_id') == vid:
                            vid = candidate
                            break
                    except (OSError, ValueError):
                        continue
                else:
                    copy_id = 'vid_' + uuid.uuid4().hex
                    copy_video_files(vid, copy_id, item, created)
                    vid = copy_id
            if vid not in cut['takes']:
                cut['takes'].append(vid)
            if adopt or not cut['adopted_video_id']:
                cut['adopted_video_id'] = vid
            write(project)
        except Exception:
            for path in created:
                path.unlink(missing_ok=True)
            raise
        return public(project)


def restore_take_materials(pid, item, created):
    import video
    import video_media

    vid = item['id']
    mode = item.get('generation_mode')
    snapshot = item.get('material_snapshot') or {}

    def stored_image(source, *suffixes):
        options = [video.path_for(vid, suffix) for suffix in suffixes]
        if source and source.get('project_id') and source.get('asset'):
            options.insert(0, image_path(source['project_id'], source['asset']))
        original = next((path for path in options if path.is_file()), None)
        if original is None:
            raise ValueError('履歴に必要な画像素材がありません。')
        asset = 'source_' + uuid.uuid4().hex
        target = image_path(pid, asset)
        created.append(target)
        shutil.copyfile(original, target)
        return asset

    def stored_clip(clip, suffix):
        original = video_media.asset_path(clip['project_id'], clip['asset']) if clip.get('project_id') and clip.get('asset') else None
        source = original if original is not None and original.is_file() else video.path_for(vid, suffix)
        if not source.is_file():
            raise ValueError('履歴に必要な動画素材がありません。')
        asset = 'clip_' + uuid.uuid4().hex
        target = video_media.asset_path(pid, asset)
        thumbnail = target.with_suffix('.png')
        created.extend((target, thumbnail))
        shutil.copyfile(source, target)
        prior_thumbnail = source.with_suffix('.png')
        if prior_thumbnail.is_file():
            shutil.copyfile(prior_thumbnail, thumbnail)
        else:
            video_media.write_frame_thumbnail(target, thumbnail)
        restored = {**clip, 'project_id': pid, 'asset': asset}
        if clip.get('source_asset') and clip.get('project_id'):
            original_source = video_media.clip_source_path(clip['project_id'], clip['source_asset'])
            if original_source.is_file():
                target_source = video_media.clip_source_path(pid, asset)
                created.append(target_source)
                shutil.copyfile(original_source, target_source)
                restored['source_asset'] = asset
                return restored
        for key in ('source_asset', 'source_duration', 'source_offset', 'end'):
            restored.pop(key, None)
        return restored

    materials = {
        'generation_mode': mode, 'source_id': None, 'last_source_id': None,
        'references': [], 'reference_videos': [], 'guides': [],
        'first_frame_description': '', 'last_frame_description': '',
        'frame_fit': item.get('frame_fit', 'contain'),
    }
    if mode in ('i2v', 'fl2v'):
        first = {'project_id': item.get('project_id'), 'asset': snapshot.get('source_id')}
        materials['source_id'] = stored_image(first, '.reference_1.png', '.png')
        descriptions = item.get('llm_prompt_source') or {}
        for key in ('first_frame_description', 'last_frame_description'):
            materials[key] = snapshot.get(key, descriptions.get(key, ''))
        if mode == 'fl2v':
            last = snapshot.get('last_source') or item.get('last_source') or {}
            materials['last_source_id'] = stored_image(last.get('project_source'), '.last.png')
    elif mode == 'reference':
        refs = snapshot.get('references') or item.get('references') or []
        count = max(len(refs), item.get('reference_count') or 0, len(item.get('reference_files') or []))
        clips = snapshot.get('reference_videos') or item.get('reference_videos') or []
        if not count and not clips:
            raise ValueError('履歴に参照素材がありません。')
        for index in range(count):
            ref = refs[index] if index < len(refs) else {'role': 'character', 'description': '', 'retention': ''}
            asset = stored_image(ref.get('project_source'), f'.reference_{index+1}.png')
            materials['references'].append({**ref, 'project_source': {'project_id': pid, 'asset': asset}})
        materials['reference_videos'] = [stored_clip(clip, f'.refvideo_{index}.mp4') for index, clip in enumerate(clips, 1)]
        materials['scene_context'] = item.get('scene_context', '')
    elif mode == 'guide':
        guides = snapshot.get('guides') or video.guides_from(item)
        if not guides:
            raise ValueError('履歴にガイド素材がありません。')
        for index, guide in enumerate(guides):
            if guide['kind'] == 'video':
                restored = stored_clip(guide, f'.guide_{index}.mp4')
            else:
                source = guide.get('source', {}).get('project_source')
                asset = stored_image(source, f'.guide_{index}.png')
                restored = {**guide, 'source': {'project_source': {'project_id': pid, 'asset': asset}}}
            materials['guides'].append({**restored, 'id': 'guide_' + uuid.uuid4().hex})
    else:
        raise ValueError('この候補には再利用できる素材履歴がありません。')
    return materials


def reuse_take_prompt(project, cut, body):
    vid = body.get('video_id')
    if vid not in cut['takes']:
        raise ValueError('このシーンの動画候補が見つかりません。')
    item = video_item(vid)
    prompt = text(item.get('prompt', ''), 12000, 'H3プロンプト')
    if not prompt.strip():
        raise ValueError('この候補にはH3プロンプトの履歴がありません。')
    import video

    prompt_source = item.get('llm_prompt_source') or {}
    request = item.get('motion_request')
    if request is None:
        request = prompt_source.get('request')
    shots = item.get('prompt_shot_count')
    if shots is None:
        shots = prompt_source.get('shot_count')
    created = []
    try:
        if body.get('include_materials') is True:
            materials = restore_take_materials(project['id'], item, created)
            if materials['generation_mode'] != cut['generation_mode']:
                cut.update(sampler_name='', scheduler='')
            cut.update(materials)
            cut.pop('guide', None)
        if request is not None:
            cut['motion_request'] = text(request, 12000, '動作指示')
        if shots is not None:
            cut['prompt_shot_count'] = '' if shots == '' else video.integer(shots, 1, 30, 'ショット数')
        cut.update(prompt=prompt, llm_prompt_source=None, prompt_warnings=[])
        cut['prompt_inputs'] = prompt_inputs(cut)
        write(project)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def prepare_generation(pid, cid, cfg, raw, original_seed=''):
    with LOCK:
        project = read(pid)
        cut = cut_by_id(project, cid)
        if cfg['generation_mode'] in ('i2v', 'fl2v'):
            asset = cut.get('source_id')
            current = image_path(pid, asset) if asset else None
            if current is None or not current.is_file() or current.read_bytes() != raw:
                asset = 'source_' + uuid.uuid4().hex
                image_path(pid, asset).write_bytes(raw)
                cut['source_id'] = asset
        cut.update({k: cfg[k] for k in SETTING_KEYS})
        cut['prompt'] = cfg.get('user_prompt', cfg['prompt'])
        cut['seed'] = '' if original_seed in ('', None) else cfg['seed']
        write(project)


MATERIAL_ACTIONS = frozenset({
    'source', 'clear_source', 'last_source', 'media', 'remove_media', 'references',
    'reference_video_description', 'guide_description', 'guide_position', 'material_fields',
    'move_material', 'replace_guide_image', 'clip_range', 'replace_clip',
})


def change_material(pid, cut, body, bridge):
    import video
    action = body['action']
    if action == 'last_source':
        raw = video.source_bytes(body.get('source', {}), bridge)
        asset = 'source_' + uuid.uuid4().hex
        image_path(pid, asset).write_bytes(raw)
        cut['last_source_id'] = asset
    elif action == 'media':
        import video_media
        kind = body.get('kind')
        if kind in ('guide_video', 'guide_image'):
            frame_idx = video.integer(body.get('frame_idx', 0), -9999, 9999, 'ガイド位置')
            description = text(body.get('description', ''), 4000, 'ガイドの補足説明')
        if kind == 'reference_video':
            clips = cut.get('reference_videos', [])
            if len(clips) >= 3: raise ValueError('参照動画は最大3本です。')
            description=text(body.get('description',''),4000,'参照動画の補足説明')
            clip = video_media.import_clip(pid, body, reference=True)
            clip['description']=description
            if sum(c['frames'] for c in clips) + clip['frames'] > 360:
                video_media.asset_path(pid, clip['asset']).unlink(missing_ok=True)
                video_media.asset_path(pid, clip['asset']).with_suffix('.png').unlink(missing_ok=True)
                raise ValueError('参照動画の合計は15秒以下です。')
            cut['reference_videos'] = clips + [{**clip, 'project_id': pid}]
        elif kind == 'guide_video':
            guides=video.guides_from(cut)
            if sum(g['kind']=='video' for g in guides)>=3: raise ValueError('動画ガイドは最大3本です。')
            clip = video_media.import_clip(pid, body)
            guide={**clip,'id':'guide_'+uuid.uuid4().hex,'project_id':pid,'kind':'video','frame_idx':frame_idx,'description':description}
            try: video.guides_from({'guides':guides+[guide]})
            except ValueError:
                video_media.asset_path(pid,clip['asset']).unlink(missing_ok=True)
                video_media.asset_path(pid,clip['asset']).with_suffix('.png').unlink(missing_ok=True)
                raise
            cut['guides']=guides+[guide];cut.pop('guide',None)
        elif kind == 'guide_image':
            guides=video.guides_from(cut)
            if sum(g['kind']=='image' for g in guides)>=9: raise ValueError('画像ガイドは最大9枚です。')
            raw = video.source_bytes(body.get('source', {}), bridge)
            asset = 'source_' + uuid.uuid4().hex
            image_path(pid, asset).write_bytes(raw)
            cut['guides']=guides+[{'id':'guide_'+uuid.uuid4().hex,'kind':'image','frame_idx':frame_idx,'description':description,'source':{'project_source':{'project_id':pid,'asset':asset}}}];cut.pop('guide',None)
        else: raise ValueError('動画素材の用途が不正です。')
    elif action == 'remove_media':
        if body.get('kind') == 'reference_video':
            cut['reference_videos'] = [c for c in cut.get('reference_videos', []) if c['asset'] != body.get('asset')]
        elif body.get('kind') == 'last_source': cut['last_source_id'] = None
        elif body.get('kind') == 'guide':
            cut['guides']=[g for g in video.guides_from(cut) if g.get('id',g.get('asset','legacy'))!=body.get('guide_id')];cut.pop('guide',None)
        else: raise ValueError('動画素材の用途が不正です。')
    elif action == 'move_material':
        kind = body.get('kind')
        if kind in ('references', 'reference_videos'):
            items = cut.get(kind, [])
            positions = list(range(len(items)))
        elif kind in ('guide_image', 'guide_video'):
            items = video.guides_from(cut)
            media_kind = kind.removeprefix('guide_')
            positions = [index for index, item in enumerate(items) if item['kind'] == media_kind]
            cut['guides'] = items
            cut.pop('guide', None)
        else:
            raise ValueError('並べ替える素材の種類が不正です。')
        index = video.integer(body.get('index'), 0, 8, '素材の位置')
        direction = body.get('direction')
        if direction not in (-1, 1) or not (0 <= index < len(positions) and 0 <= index + direction < len(positions)):
            raise ValueError('素材の移動先が不正です。')
        first, second = positions[index], positions[index + direction]
        items[first], items[second] = items[second], items[first]
    elif action == 'replace_guide_image':
        guides = video.guides_from(cut)
        guide = next((g for g in guides if g['kind'] == 'image' and g.get('id', g.get('asset', 'legacy')) == body.get('guide_id')), None)
        if guide is None:
            raise ValueError('対象の画像ガイドが見つかりません。')
        raw = video.source_bytes(body.get('source', {}), bridge)
        asset = 'source_' + uuid.uuid4().hex
        image_path(pid, asset).write_bytes(raw)
        guide['source'] = {'project_source': {'project_id': pid, 'asset': asset}}
        cut['guides'] = guides
        cut.pop('guide', None)
    elif action in ('clip_range', 'replace_clip'):
        import video_media

        reference = body.get('kind') == 'reference_video'
        if not reference and body.get('kind') != 'guide_video':
            raise ValueError('動画素材の用途が不正です。')
        items = cut.get('reference_videos', []) if reference else video.guides_from(cut)
        position = next((index for index, item in enumerate(items)
                         if item.get('asset') == body.get('asset') and (reference or item.get('kind') == 'video')), None)
        if position is None:
            raise ValueError('対象の動画素材が見つかりません。')
        original = items[position]
        description = text(body.get('description', original.get('description', '')), 4000, '補足説明')
        clip = video_media.import_clip(pid, body, reference=reference, existing=original if action == 'clip_range' else None)
        updated = list(items)
        updated[position] = {**original, **clip, 'description': description}
        if reference:
            if sum(item['frames'] for item in updated) > 360:
                raise ValueError('参照動画の合計は15秒以下です。')
            cut['reference_videos'] = updated
        else:
            video.guides_from({'guides': updated})
            cut['guides'] = updated
            cut.pop('guide', None)
    elif action == 'reference_video_description':
        clip=next((item for item in cut.get('reference_videos',[]) if item['asset']==body.get('asset')),None)
        if clip is None: raise ValueError('参照動画が見つかりません。')
        clip['description']=text(body.get('description',''),4000,'参照動画の補足説明')
    elif action == 'guide_description':
        guide=next((g for g in video.guides_from(cut) if g.get('id',g.get('asset','legacy'))==body.get('guide_id')),None)
        if guide is None: raise ValueError('対象のガイドが見つかりません。')
        guide['description']=text(body.get('description',''),4000,'ガイドの補足説明')
    elif action == 'guide_position':
        guides=video.guides_from(cut)
        guide=next((g for g in guides if g.get('id',g.get('asset','legacy'))==body.get('guide_id')),None)
        if guide is None: raise ValueError('対象のガイドが見つかりません。')
        guide['frame_idx']=video.integer(body.get('frame_idx'),-9999,9999,'ガイド位置')
        cut['guides']=guides;cut.pop('guide',None)
    elif action == 'references':
        refs = body.get('references', [])
        metadata = video.reference_metadata({'references': refs}) if refs else []
        existing = {ref['project_source']['asset'] for ref in cut.get('references', [])}
        stored = []
        additions = []
        total = 0
        for ref, meta in zip(refs, metadata):
            source = ref.get('project_source')
            asset = source.get('asset') if isinstance(source, dict) else None
            if isinstance(asset, str) and asset in existing and source.get('project_id') == pid:
                total += image_path(pid, asset).stat().st_size
            else:
                raw = video.source_bytes(ref, bridge)
                total += len(raw)
                asset = 'source_' + uuid.uuid4().hex
                additions.append((asset, raw))
            if total > 60_000_000:
                raise ValueError('参照画像の合計は60MB以下にしてください。')
            stored.append({**meta, 'project_source': {'project_id': pid, 'asset': asset}})
        for asset, raw in additions:
            image_path(pid, asset).write_bytes(raw)
        cut['references'] = stored
        cut['scene_context'] = text(body.get('scene_context', ''), 12000, 'これまでのシーン')
        cut['prompt_override'] = text(body.get('prompt_override', ''), 50000, '送信全文')
    elif action == 'source':
        raw = video.source_bytes(body.get('source', {}), bridge)
        asset = 'source_' + uuid.uuid4().hex
        image_path(pid, asset).write_bytes(raw)
        cut['source_id'] = asset
    elif action == 'clear_source':
        cut['source_id'] = None
    elif action == 'material_fields':
        for key in ('first_frame_description', 'last_frame_description'):
            if key in body:
                cut[key] = text(body[key], 4000, key)
        if 'frame_fit' in body:
            cut.update(cut_settings({**cut, 'frame_fit': body['frame_fit']}))


def save_materials(project, cut, operations, bridge):
    if not isinstance(operations, list) or not 1 <= len(operations) <= 100:
        raise ValueError('素材の変更内容が不正です。')
    pid = project['id']
    folder = project_dir(pid)
    asset_files = lambda: set(folder.glob('source_*.png')) | set(folder.glob('clip_*.*'))
    before = asset_files()
    try:
        for operation in operations:
            if not isinstance(operation, dict) or operation.get('action') not in MATERIAL_ACTIONS:
                raise ValueError('素材の変更内容が不正です。')
            change_material(pid, cut, operation, bridge)
        write(project)
    except Exception:
        for path in asset_files() - before:
            path.unlink(missing_ok=True)
        raise


def duplicate_scene(project, cut):
    import video

    folder = project_dir(project['id'])
    created = []
    videos = {vid: 'vid_' + uuid.uuid4().hex for vid in scene_video_ids(cut)}
    assets = {}

    def remap(value):
        if isinstance(value, list):
            return [remap(item) for item in value]
        if isinstance(value, dict):
            return {remap(key): remap(item) for key, item in value.items()}
        if not isinstance(value, str):
            return value
        if value in videos:
            return videos[value]
        if re.fullmatch(r'(?:source|clip)_[a-f0-9]{32}', value):
            if value not in assets:
                prefix = value.split('_', 1)[0]
                candidates = ('.png',) if prefix == 'source' else ('.mp4', '.png', '.source.mp4')
                replacement = prefix + '_' + uuid.uuid4().hex
                assets[value] = replacement
                for suffix in candidates:
                    source = folder / (value + suffix)
                    if source.is_file():
                        target = folder / (replacement + suffix)
                        created.append(target)
                        shutil.copyfile(source, target)
            return assets[value]
        base, separator, suffix = value.partition('.')
        if separator and base in videos:
            return videos[base] + separator + suffix
        return value

    try:
        added = remap(cut)
        added['id'] = 'cut_' + uuid.uuid4().hex
        for vid, copy_id in videos.items():
            metadata = remap(video_item(vid))
            copy_video_files(vid, copy_id, metadata, created)
        if prompt_status(cut) == 'ready':
            added['prompt_inputs'] = prompt_inputs(added)
        project['cuts'].insert(project['cuts'].index(cut) + 1, added)
        write(project)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    return added


def scene_video_ids(cut):
    ids = set(cut['takes'])
    if cut.get('adopted_video_id'):
        ids.add(cut['adopted_video_id'])
    return ids


def save_video_deletion(project, removed_ids, *, delete_project=False):
    import video
    import video_media

    for vid in removed_ids:
        check_candidate_removal(vid)

    # Frame extraction can create a sidecar, so enumerate and stage files under its lock.
    with video_media.FRAME_CACHE_LOCK:
        files = []
        for vid in removed_ids:
            files.extend(video_sidecar_files(vid))
            files.extend(path for path in (video.path_for(vid), video.path_for(vid, '.json')) if path.is_file())

        staging = Path(tempfile.mkdtemp(prefix='.remove-video-', dir=video.DATA)) if files else None
        moved = []
        removed_project = None
        try:
            for path in files:
                target = staging / path.name
                path.replace(target)
                moved.append((target, path))
            if delete_project:
                folder = project_dir(project['id'])
                removed_project = folder.with_name('.remove-project-' + uuid.uuid4().hex)
                folder.replace(removed_project)
            else:
                write(project)
        except Exception:
            for target, path in reversed(moved):
                target.replace(path)
            if staging is not None:
                staging.rmdir()
            raise

    if staging is not None:
        shutil.rmtree(staging)
    if removed_project is not None:
        shutil.rmtree(removed_project)


def change(body, bridge):
    import video
    pid, action = body.get('project_id'), body.get('action')
    if action == 'import_take':
        return {'project': attach(pid, body.get('cut_id'), None, adopt=True, upload=body)}
    if action == 'attach':
        return {'project': attach(pid, body.get('cut_id'), body.get('video_id'), adopt=True, copy_saved=True)}
    if action == 'remove_take':
        check_candidate_removal(body.get('video_id'))
    with LOCK:
        project = read(pid)
        if action == 'delete_project':
            if (video.active() or {}).get('status') == 'running':
                raise RequestBusyError('動画生成中はプロジェクトを削除できません。')
            video_ids = set().union(*(scene_video_ids(cut) for cut in project['cuts']))
            save_video_deletion(project, video_ids, delete_project=True)
            return {'project': None}
        cut = cut_by_id(project, body.get('cut_id')) if body.get('cut_id') else None
        if cut and action in MATERIAL_ACTIONS | {'edit', 'materials'} and 'prompt_inputs' not in cut and prompt_status(cut) == 'ready':
            cut['prompt_inputs'] = prompt_inputs(cut)
        if action == 'rename':
            project['title'] = text(body.get('title'), 100, 'テーマ名').strip() or '新しい動画'
        elif action == 'duplicate' and cut:
            if len(project['cuts']) >= MAX_SCENES:
                raise ValueError(f'1作品のシーンは最大{MAX_SCENES}個です。')
            added = duplicate_scene(project, cut)
            return {'project': public(project), 'added_cut_id': added['id']}
        elif action == 'add':
            if len(project['cuts']) >= MAX_SCENES:
                raise ValueError(f'1作品のシーンは最大{MAX_SCENES}個です。')
            after_id = body.get('after_cut_id')
            index = project['cuts'].index(cut_by_id(project, after_id)) + 1 if after_id else 0
            values = project['cuts'][max(0, index-1)] if project['cuts'] else {}
            added = new_cut(len(project['cuts'])+1, values)
            project['cuts'].insert(index, added)
        elif action == 'delete' and cut:
            if len(project['cuts']) == 1:
                raise ValueError('シーンは1つ以上必要です。')
            if (video.active() or {}).get('status') == 'running':
                raise ValueError('動画生成中はシーンを削除できません。')
            project['cuts'].remove(cut)
            save_video_deletion(project, scene_video_ids(cut))
            return {'project': public(project)}
        elif action == 'edit' and cut:
            patch = body.get('patch')
            if not isinstance(patch, dict) or set(patch) - {'title', 'notes', 'prompt', 'motion_request', 'first_frame_description', 'last_frame_description', 'prompt_shot_count', *SETTING_KEYS}:
                raise ValueError('シーンの設定が不正です。')
            updated = {**cut, **patch}
            if any(updated.get(key) != cut.get(key) for key in ('generation_mode', 'turbo_variant')):
                updated.update(sampler_name='', scheduler='')
            for key, limit in [('title', 100), ('notes', 4000), ('prompt', 12000), ('motion_request', 12000), ('first_frame_description',4000), ('last_frame_description',4000)]:
                updated[key] = text(updated.get(key, ''), limit, key)
            shots = updated.get('prompt_shot_count', '')
            updated['prompt_shot_count'] = '' if shots in ('', None) else video.integer(shots, 1, 30, 'ショット数')
            updated.update(cut_settings(updated))
            if 'prompt' in patch:
                updated['llm_prompt_source'] = None
                updated['prompt_warnings'] = []
                updated['prompt_inputs'] = prompt_inputs(updated) if updated['prompt'].strip() else None
            cut.update(updated)
        elif action == 'reuse_take_prompt' and cut:
            reuse_take_prompt(project, cut, body)
            return {'project': public(project)}
        elif action == 'apply_prompt' and cut:
            import video_prompt
            user,shots,interval = video_prompt.inputs(body)
            if cut['generation_mode'] != body.get('generation_mode','i2v') or cut.get('motion_request', '') != user['request'] or cut['duration'] != user['duration_seconds'] or str(cut.get('prompt_shot_count', '') or '') != str(body.get('shot_count', '') or ''):
                raise ValueError('動作指示・設定が変わったため、作成結果は適用できません。')
            if user['mode']=='R2V' and video_prompt.reference_signature(body)!=video_prompt.reference_signature(cut):
                raise ValueError('参照画像・種別・補足説明が変わったため、作成結果は適用できません。')
            if user['mode']=='I2V' and cut.get('first_frame_description','')!=body.get('first_frame_description',''):
                raise ValueError('開始画像の補足説明が変わったため、作成結果は適用できません。')
            if user['mode']=='FL2V' and any(cut.get(key+'_description','')!=user[key]['description'] or body.get(source,{}).get('project_source',{}).get('asset')!=cut.get(asset) for key,source,asset in [('first_frame','first_source','source_id'),('last_frame','last_source','last_source_id')]):
                raise ValueError('開始・終了画像または説明が変わったため、作成結果は適用できません。')
            if user['mode']=='AddGuide' and video_prompt.guide_signature(body)!=video_prompt.guide_signature(cut): raise ValueError('ガイドが変更されたため、作成結果は適用できません。')
            cut['prompt'] = text(body.get('prompt'),12000,'H3用プロンプト')
            if not cut['prompt'].strip(): raise ValueError('H3用プロンプトが空です。')
            cut['prompt_warnings'] = video_prompt.output_warnings(cut['prompt'],user,shots,interval)
            cut['llm_prompt_source'] = {'request':user['request'], 'duration':user['duration_seconds'], 'shot_count':body.get('shot_count', ''), 'mode':cut['generation_mode']}
            if user['mode']=='FL2V': cut['llm_prompt_source'].update({key:cut.get(key,'') for key in ('source_id','last_source_id','first_frame_description','last_frame_description')})
            if user['mode']=='AddGuide': cut['llm_prompt_source']['guide_signature']=video_prompt.guide_signature(cut)
            if user['mode']=='R2V': cut['llm_prompt_source']['reference_signature']=video_prompt.reference_signature(cut)
            cut['prompt_inputs'] = prompt_inputs(cut)
        elif action == 'materials' and cut:
            save_materials(project, cut, body.get('operations'), bridge)
            return {'project': public(project)}
        elif cut and action in MATERIAL_ACTIONS:
            change_material(pid, cut, body, bridge)
        elif action == 'move' and cut:
            direction = body.get('direction')
            if direction not in (-1, 1):
                raise ValueError('並べ替えの方向が不正です。')
            index = project['cuts'].index(cut)
            other = index + direction
            if 0 <= other < len(project['cuts']):
                project['cuts'][index], project['cuts'][other] = project['cuts'][other], project['cuts'][index]
        elif action == 'trim' and cut:
            vid=body.get('video_id')
            if not vid or vid!=cut['adopted_video_id']: raise ValueError('採用中の動画の区間を設定してください。')
            item=video_item(vid)
            ranges=dict(cut.get('take_ranges',{}))
            if body.get('reset') is True: ranges.pop(vid,None)
            else:
                try: ranges[vid]={'start':float(body.get('start')),'end':float(body.get('end'))}
                except (TypeError,ValueError): raise ValueError('採用区間の秒数を確認してください。')
            adopted_range({**cut,'take_ranges':ranges},item)
            cut['take_ranges']=ranges
        elif action == 'remove_take' and cut:
            vid = body.get('video_id')
            check_candidate_removal(vid)
            if vid not in cut['takes']:
                raise ValueError('このシーンの動画候補が見つかりません。')
            cut['takes'].remove(vid)
            cut.get('take_ranges', {}).pop(vid, None)
            if cut['adopted_video_id'] == vid:
                cut['adopted_video_id'] = None
            save_video_deletion(project, {vid})
            return {'project': public(project)}
        elif action == 'adopt' and cut:
            vid = body.get('video_id') or None
            if vid:
                if vid not in cut['takes']:
                    raise ValueError('このシーンの動画候補から選択してください。')
                video_item(vid)
            cut['adopted_video_id'] = vid
        elif action == 'edit_image' and cut:
            image = bridge['save_gallery_image']({'filename': 'project_source.png'}, {'mode': 'import', 'user_instruction': cut['notes'], 'final_prompt': '', 'project_id': pid, 'cut_id': cut['id']}, image_data=source(pid, cut['id']))
            return {'project': public(project), 'image': image}
        else:
            raise ValueError('作品の操作が不正です。')
        write(project)
        return {'project': public(project), **({'added_cut_id': added['id']} if action == 'add' else {})}
