"""Local MiniMax H3 I2V jobs and persistent video library."""
import base64
import copy
import json
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
import uuid
from contextvars import copy_context
from pathlib import Path, PureWindowsPath
from storage_paths import DATA_DIR
from api_errors import RequestBusyError
import video_projects

TURBO_LORA = 'minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors'
I2V_FOUR_STEP_LORA = 'minimax_h3_fl2v_turbo_4step_v1.3_768p_comfyui_bf16.safetensors'
REFERENCE_LORA = 'minimax_h3_ref2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors'
REFERENCE_EIGHT_STEP_LORA = 'minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors'
HERE = Path(__file__).resolve().parent
DATA = DATA_DIR / 'videos'
MODEL_SETTINGS_FILE = DATA_DIR / 'video_models.json'
MODEL_SETTINGS_LOCK = threading.RLock()
LOCK = threading.RLock()
WORK = threading.Lock()
JOBS = {}
ACTIVE = None
FILES = {'diffusion': ('UNETLoader', 'unet_name', 'minimax_h3_fl2va_pruned_int8_convrot.safetensors'),
         'encoder': ('CLIPLoader', 'clip_name', 'qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors'),
         'video_vae': ('VAELoader', 'vae_name', 'minimax_h3_video_vae_int8_convrot.safetensors'),
         'audio_vae': ('VAELoader', 'vae_name', 'minimax_h3_audio_vae_fp32.safetensors'),
         'turbo_lora': ('LoraLoaderModelOnly', 'lora_name', TURBO_LORA)}

REFERENCE_FILES = {**FILES, 'diffusion': ('UNETLoader', 'unet_name', 'minimax_h3_ref2va_pruned_int8_convrot.safetensors'),
                   'turbo_lora': ('LoraLoaderModelOnly', 'lora_name', REFERENCE_LORA)}


MODEL_SLOTS = {
    'fl2v_model': FILES['diffusion'],
    'ref2v_model': REFERENCE_FILES['diffusion'],
    'encoder': FILES['encoder'],
    'video_vae': FILES['video_vae'],
    'audio_vae': FILES['audio_vae'],
    'fl2v_4step': ('LoraLoaderModelOnly', 'lora_name', I2V_FOUR_STEP_LORA),
    'fl2v_8step': FILES['turbo_lora'],
    'ref2v_4step': REFERENCE_FILES['turbo_lora'],
    'ref2v_8step': ('LoraLoaderModelOnly', 'lora_name', REFERENCE_EIGHT_STEP_LORA),
}
TURBO_STEPS = {'off': 20, '4step': 4, '8step': 8}
SAMPLING_FIELDS = {
    'sampler_name': ('KSamplerSelect', 'サンプラー'),
    'scheduler': ('BasicScheduler', 'スケジューラー'),
}
LIGHTX2V_VIDEO_SHIFTS = {
    I2V_FOUR_STEP_LORA: 6,
    TURBO_LORA: 6,
    REFERENCE_LORA: 12,
    REFERENCE_EIGHT_STEP_LORA: 12,
    'minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors': 6,
    'minimax_h3_fl2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors': 6,
    'minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors': 12,
    'minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors': 12,
    'minimax_h3_ref2v_turbo_8step_v1.0_768p_comfyui_bf16.safetensors': 12,
}


def selected_model_files():
    with MODEL_SETTINGS_LOCK:
        try:
            saved = json.loads(MODEL_SETTINGS_FILE.read_bytes())
        except FileNotFoundError:
            saved = {}
    return {key: saved.get(key, spec[2]) for key, spec in MODEL_SLOTS.items()}


def mode_config(value, turbo_variant=None, models=None):
    if value not in ('i2v', 'fl2v', 'reference', 'guide'):
        raise ValueError('動画生成の方式が不正です。')
    variant = turbo_variant or ('4step' if value == 'reference' else '8step')
    if variant not in TURBO_STEPS:
        raise ValueError('この生成方式に対応するLoRA設定を選択してください。')
    if models is None:
        models = selected_model_files()
    family = 'ref2v' if value == 'reference' else 'fl2v'
    slots = {'diffusion': family + '_model', 'encoder': 'encoder', 'video_vae': 'video_vae', 'audio_vae': 'audio_vae'}
    if variant != 'off':
        slots['turbo_lora'] = family + '_' + variant
    files = {key: (*MODEL_SLOTS[slot][:2], models[slot]) for key, slot in slots.items()}
    lora = files.get('turbo_lora', ('', '', ''))[2]
    basename = PureWindowsPath(lora).name
    use_euler = basename in LIGHTX2V_VIDEO_SHIFTS or (family == 'ref2v' and variant == '8step')
    mode_label = {'i2v': 'I2V', 'fl2v': 'FL2V', 'reference': 'R2V', 'guide': 'Add Guide'}[value]
    turbo_label = 'Turbo不使用' if variant == 'off' else f'Turbo {TURBO_STEPS[variant]} Steps版'
    return {
        'workflow': 'video_minimax_h3_reference.json' if value == 'reference' else 'video_minimax_h3_i2v.json',
        'files': files, 'steps': TURBO_STEPS[variant], 'variant': variant,
        'lora': lora,
        'sampling': {
            'sampler_name': 'euler' if use_euler else 'res_multistep',
            'scheduler': 'simple',
            'video_shift': LIGHTX2V_VIDEO_SHIFTS.get(basename, 12),
            'audio_shift': 3,
        },
        'label': f'MiniMax H3 {mode_label} ({turbo_label})',
    }


def model_settings(info=None):
    from model_registry import choices

    models = selected_model_files()
    fields = {}
    for key, (node, field, _) in MODEL_SLOTS.items():
        fields[key] = {'value': models[key], 'choices': choices(info or {}, node, field)}
    checks = {}
    if info is not None:
        for mode in ('i2v', 'reference', 'guide'):
            checks[mode] = {
                variant: readiness(info, mode, mode_config(mode, variant, models))
                for variant in TURBO_STEPS
            }
    return {'fields': fields, 'checks': checks}


def save_model_settings(body, info):
    from model_registry import choices

    key, filename = body.get('key'), body.get('filename')
    if not isinstance(key, str) or key not in MODEL_SLOTS or not isinstance(filename, str):
        raise ValueError('MiniMax H3のファイル設定が不正です。')
    node, field, _ = MODEL_SLOTS[key]
    if filename not in choices(info, node, field):
        raise ValueError('ComfyUIに登録されているファイルを選択してください。')
    with MODEL_SETTINGS_LOCK:
        values = selected_model_files()
        values[key] = filename
        MODEL_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = MODEL_SETTINGS_FILE.with_suffix('.tmp')
        tmp.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(MODEL_SETTINGS_FILE)
    return model_settings(info)


def install_html(html):
    html = html.replace('</nav>', '<button class="tab" id="videoTab">動画</button></nav>', 1)
    html = html.replace('</main>', (HERE / 'video.html').read_text(encoding='utf-8') + '</main>', 1)
    html = html.replace('</style>', '</style><link rel="stylesheet" href="/video.css">', 1)
    return html.replace('</body>', '<script src="/video_references.js"></script><script src="/video.js"></script><script src="/video_projects.js"></script></body>', 1)


def path_for(vid, suffix='.mp4'):
    if not isinstance(vid, str) or not re.fullmatch(r'vid_[a-f0-9]{32}', vid):
        raise ValueError('動画IDが不正です。')
    return DATA / (vid + suffix)


def listing():
    items = []
    if DATA.exists():
        for path in DATA.glob('vid_*.json'):
            try:
                item = json.loads(path.read_text(encoding='utf-8'))
                if path_for(item['id']).is_file():
                    items.append(item)
            except (ValueError, KeyError, OSError):
                continue
    return sorted(items, key=lambda i: i['created_at'], reverse=True)


def status(bridge, generation_mode='i2v', turbo_variant=None, *, profile=None):
    info = bridge['http_json'](bridge['comfy_url']() + '/object_info', timeout=30)
    from model_registry import choices

    profile = profile or mode_config(generation_mode, turbo_variant)
    return {
        **readiness(info, generation_mode, profile),
        'sampling': profile['sampling'],
        'sampling_choices': {key: choices(info, node, key) for key, (node, _) in SAMPLING_FIELDS.items()},
    }


def readiness(info, generation_mode, profile):
    from model_registry import choices

    workflow = json.loads((HERE / 'workflows' / profile['workflow']).read_bytes())
    nodes = {n['class_type'] for node_id, n in workflow.items() if node_id != '16' or profile['lora']}
    if profile['sampling']['video_shift'] != 12:
        nodes.add('MiniMaxH3SigmaShift')
    if generation_mode == 'guide':
        nodes.add('MiniMaxH3AddGuide')
    if generation_mode in ('reference', 'guide'):
        nodes.update(('LoadVideo', 'GetVideoComponents'))
    missing_nodes = sorted(nodes - info.keys())
    missing_files = [
        filename for node, field, filename in profile['files'].values()
        if filename not in choices(info, node, field)
    ]
    return {'ready': not missing_nodes and not missing_files, 'missing_nodes': missing_nodes, 'missing_files': missing_files}


def integer(value, low, high, label):
    if isinstance(value, bool):
        raise ValueError(label + 'が不正です。')
    try:
        result = int(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(label + 'が不正です。') from exc
    if str(result) != str(value) or not low <= result <= high:
        raise ValueError(label + 'の範囲を確認してください。')
    return result


REFERENCE_ROLES = {'character': 'character', 'background': 'background', 'clothing': 'clothing', 'prop': 'prop', 'style': 'style', 'other': 'other'}


def reference_metadata(body):
    refs = body.get('references')
    if refs is None or (refs == [] and body.get('reference_videos')):
        return []
    if not isinstance(refs, list) or not 1 <= len(refs) <= 9:
        raise ValueError('参照画像は1〜9枚で指定してください。')
    result = []
    for ref in refs:
        if not isinstance(ref, dict) or ref.get('role', 'character') not in REFERENCE_ROLES:
            raise ValueError('参照画像の用途が不正です。')
        item = {'role': ref.get('role', 'character')}
        for key in ('description', 'retention'):
            value = ref.get(key, '')
            if not isinstance(value, str) or len(value) > 4000:
                raise ValueError('参照画像の説明は4000文字以内にしてください。')
            item[key] = value.strip()
        result.append(item)
    return result


def compose_prompt(body):
    prompt = body.get('prompt', '')
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 12000:
        raise ValueError('シーン説明を1〜12000文字で入力してください。')
    return prompt


def guides_from(body):
    guides=body.get('guides')
    if guides is None: guides=[body['guide']] if body.get('guide') else []
    if not isinstance(guides,list) or any(not isinstance(g,dict) or g.get('kind') not in ('image','video') for g in guides): raise ValueError('ガイドの設定が不正です。')
    images=[g for g in guides if g['kind']=='image'];videos=[g for g in guides if g['kind']=='video']
    if len(images)>9: raise ValueError('画像ガイドは最大9枚です。')
    if len(videos)>3: raise ValueError('動画ガイドは最大3本です。')
    if sum(integer(g.get('frames'),5,360,'動画ガイドのフレーム数') for g in videos)>360: raise ValueError('動画ガイドの合計は15秒以下です。')
    return guides


def settings(body):
    generation_mode = body.get('generation_mode', 'i2v')
    profile = mode_config(generation_mode, body.get('turbo_variant'))
    prompt = body.get('prompt', '')
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 12000:
        raise ValueError('動きのプロンプトを1〜12000文字で入力してください。')
    width = integer(body.get('width', 768), 256, 1344, '幅')
    height = integer(body.get('height', 768), 256, 1344, '高さ')
    if width % 32 or height % 32 or min(width, height) > 768 or width * height > 1344 * 768:
        raise ValueError('サイズは32px刻み、短辺768px以下、最大1344×768相当にしてください。')
    frame_fit=body.get('frame_fit','contain')
    if frame_fit not in ('contain','cover'): raise ValueError('画像の合わせ方が不正です。')
    duration = integer(body.get('duration', 4), 4, 15, '長さ')
    seed = body.get('seed', '')
    seed = secrets.randbelow(2**53) if seed in ('', None) else integer(seed, 0, 2**53-1, 'Seed')
    frames = duration * 24
    frames += (5 - frames % 17) % 17
    sampling_overrides = {}
    for key, (_, label) in SAMPLING_FIELDS.items():
        value = body.get(key, '')
        if not isinstance(value, str) or (value and not re.fullmatch(r'[a-zA-Z0-9_+-]{1,80}', value)):
            raise ValueError(label + 'が不正です。')
        sampling_overrides[key] = value
    user_prompt = prompt
    prompt = compose_prompt(body)
    return {'guides':guides_from(body),'frame_fit':frame_fit,'prompt': prompt, 'user_prompt': user_prompt, 'references': reference_metadata(body) if generation_mode == 'reference' else [], 'scene_context': body.get('scene_context', ''), 'prompt_override': body.get('prompt_override', ''), 'last_source': body.get('last_source'), 'reference_videos': body.get('reference_videos') or [], 'guide': body.get('guide'), 'generation_mode': generation_mode, 'turbo_variant': profile['variant'], 'width': width, 'height': height, 'duration': duration,
            'frames': frames, 'actual_duration': frames / 24, 'seed': seed,
            'steps': integer(body.get('steps', profile['steps']), 1, 50, 'Steps'),
            'lora': profile['lora'], 'lora_strength': 1.0 if profile['lora'] else 0.0,
            'model_files': {key: spec[2] for key, spec in profile['files'].items()},
            **sampling_overrides, '_model_profile': profile}


def source_bytes(body, bridge):
    if not isinstance(body, dict):
        raise ValueError('開始画像の指定が不正です。')
    if body.get('video_last_frame'):
        import video_media
        data = video_media.last_frame_path(body['video_last_frame']).read_bytes()
    elif body.get('project_source'):
        ref = body['project_source']
        if not isinstance(ref, dict):
            raise ValueError('作品の元絵指定が不正です。')
        data = video_projects.image_path(ref.get('project_id'), ref['asset']).read_bytes() if ref.get('asset') else video_projects.source(ref.get('project_id'), ref.get('cut_id'))
    elif body.get('gallery_id'):
        data = bridge['get_previous_image_bytes']({'gallery_id': body['gallery_id']})
    else:
        value = body.get('image_data')
        if not isinstance(value, str) or not value.startswith('data:image/png;base64,') or len(value) > 30_000_000:
            raise ValueError('開始画像を選択してください（PNG、最大20MB）。')
        data = base64.b64decode(value.split(',', 1)[1], validate=True)
    if not data.startswith(b'\x89PNG\r\n\x1a\n') or len(data) > 20_000_000:
        raise ValueError('開始画像をPNGとして読み取れませんでした（最大20MB）。')
    if len(data) < 45 or data[8:16] != b'\x00\x00\x00\rIHDR' or min(int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')) < 1 or max(int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')) > 8192:
        raise ValueError('開始画像は縦横8192px以下にしてください。')
    return data


def fit_frame(raw,cfg):
    width,height=cfg['width'],cfg['height']
    if (int.from_bytes(raw[16:20],'big'),int.from_bytes(raw[20:24],'big'))==(width,height): return raw
    import subprocess,video_export
    result=subprocess.run([video_export.find_python(),str(HERE/'video_frame_fit_worker.py'),str(width),str(height),cfg.get('frame_fit','contain')],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,**video_export.process_options())
    if result.returncode or not result.stdout.startswith(b'\x89PNG\r\n\x1a\n'): raise ValueError('開始・終了画像のサイズ調整に失敗しました。'+result.stderr.decode('utf-8',errors='replace')[-500:])
    return result.stdout


def fit_guide_video(raw,cfg):
    import subprocess,video_export
    result=subprocess.run([video_export.find_python(),str(HERE/'video_frame_fit_worker.py'),'--video',str(cfg['width']),str(cfg['height']),cfg.get('frame_fit','contain')],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,**video_export.process_options())
    if result.returncode or result.stdout[4:8]!=b'ftyp': raise ValueError('動画ガイドのサイズ調整に失敗しました。'+result.stderr.decode('utf-8',errors='replace')[-500:])
    return result.stdout


def build(cfg, source, extra=None):
    extra = extra or {}
    profile = cfg.get('_model_profile') or mode_config(cfg.get('generation_mode', 'i2v'), cfg.get('turbo_variant'))
    wf = json.loads((HERE / 'workflows' / profile['workflow']).read_bytes())
    sources = source if isinstance(source, list) else [source]
    wf['5']['inputs']['image'] = sources[0] if sources else ''
    if cfg.get('generation_mode') == 'reference':
        if not 0 <= len(sources) <= 9 or (not sources and not extra.get('reference_videos')):
            raise ValueError('参照画像は1〜9枚です。')
        for key in list(wf['6']['inputs']):
            if key.startswith('ref_images.'):
                del wf['6']['inputs'][key]
        for i, name in enumerate(sources):
            nid = '5' if i == 0 else str(100+i)
            wf[nid] = {'class_type': 'LoadImage', 'inputs': {'image': name}}
            wf['6']['inputs'][f'ref_images.ref_image_{i}'] = [nid, 0]
    def video_frames(name, index):
        loader, components = str(200+index*2), str(201+index*2)
        wf[loader] = {'class_type': 'LoadVideo', 'inputs': {'file': name}}
        wf[components] = {'class_type': 'GetVideoComponents', 'inputs': {'video': [loader, 0]}}
        return [components, 0]
    if cfg['generation_mode'] == 'fl2v':
        wf['110'] = {'class_type': 'LoadImage', 'inputs': {'image': extra['last_source']}}
        wf['6']['inputs']['last_frame'] = ['110', 0]
    for i, name in enumerate(extra.get('reference_videos', [])):
        wf['6']['inputs'][f'ref_videos.ref_video_{i}'] = video_frames(name, i)
    if cfg['generation_mode'] == 'guide':
        wf['6']['inputs'].pop('first_frame', None)
        positive=['6',0]
        for i,guide in enumerate(guides_from(cfg)):
            name=extra['guides'][i] if 'guides' in extra else extra['guide']
            loader,gid=str(110+i*2),str(111+i*2)
            if guide['kind']=='image':
                wf[loader]={'class_type':'LoadImage','inputs':{'image':name}}
                guide_input=[loader,0]
            else: guide_input=video_frames(name,i)
            wf[gid]={'class_type':'MiniMaxH3AddGuide','inputs':{'positive':positive,'latent':['6',1],'vae':['3',0],'frame_idx':guide['frame_idx'],'image':guide_input}}
            positive=[gid,0]
        for node in wf.values():
            if node['class_type']=='BasicGuider': node['inputs']['conditioning']=positive
            elif node['class_type']=='CFGGuider': node['inputs']['positive']=positive
    if not sources or cfg['generation_mode'] == 'guide': wf.pop('5', None)
    wf['6']['inputs'].update(prompt=cfg['prompt'], width=cfg['width'], height=cfg['height'], length=cfg['frames'])
    wf['7']['inputs']['noise_seed'] = cfg['seed']
    wf['10']['inputs']['steps'] = cfg['steps']
    sampling = profile['sampling']
    wf['9']['inputs']['sampler_name'] = cfg.get('sampler_name') or sampling['sampler_name']
    wf['10']['inputs']['scheduler'] = cfg.get('scheduler') or sampling['scheduler']
    for node_id, slot in (('1', 'diffusion'), ('2', 'encoder'), ('3', 'video_vae'), ('4', 'audio_vae')):
        _, field, filename = profile['files'][slot]
        wf[node_id]['inputs'][field] = filename
    if profile['lora']:
        wf['16']['inputs']['lora_name'] = profile['lora']
        if sampling['video_shift'] != 12:
            wf['17'] = {'class_type': 'MiniMaxH3SigmaShift', 'inputs': {
                'model': ['16', 0], 'shift_video': sampling['video_shift'], 'shift_audio': sampling['audio_shift'],
            }}
            for node_id in ('8', '10'):
                wf[node_id]['inputs']['model'] = ['17', 0]
    else:
        del wf['16']
        for node_id in ('8', '10'):
            wf[node_id]['inputs']['model'] = ['1', 0]
    return wf


def update(jid, **values):
    with LOCK:
        JOBS[jid].update(values)


def job(jid):
    with LOCK:
        if jid not in JOBS:
            raise ValueError('生成処理が見つかりません。保存済み動画を確認してください。')
        return copy.deepcopy(JOBS[jid])


def active():
    with LOCK:
        return copy.deepcopy(JOBS.get(ACTIVE))


def run(jid, cfg, raw, bridge):
    try:
        update(jid, stage='モデルの準備・ComfyUIへの送信中')
        with bridge['image_resources']('minimax_h3', 'video', cfg['width'], cfg['height'], None):
            raws = raw if isinstance(raw, list) else [raw]
            if cfg['generation_mode'] in ('i2v','fl2v'):
                raws=[fit_frame(data,cfg) for data in raws]
                if cfg.get('_last_source_bytes'): cfg['_last_source_bytes']=fit_frame(cfg['_last_source_bytes'],cfg)
            if cfg['generation_mode']=='guide':
                cfg['_guides_bytes']=[fit_frame(data,cfg) if guide['kind']=='image' else fit_guide_video(data,cfg) for guide,data in zip(cfg.get('guides',[]),cfg.get('_guides_bytes',[]))]
            names = [bridge['upload_bytes_to_comfy'](data, f'scenelab_video_{jid}_{i+1}.png') for i, data in enumerate(raws)]
            name = names if cfg.get('generation_mode') in ('reference', 'guide') else names[0]
            extra = {}
            for key in ('last_source',):
                if cfg.get('_'+key+'_bytes'):
                    extra[key] = bridge['upload_bytes_to_comfy'](cfg['_'+key+'_bytes'], f'scenelab_video_{jid}_{key}.png')
            extra['guides']=[bridge['upload_bytes_to_comfy'](data,f'scenelab_video_{jid}_guide_{i}.'+('mp4' if guide['kind']=='video' else 'png')) for i,(guide,data) in enumerate(zip(cfg.get('guides',[]),cfg.get('_guides_bytes',[])))]
            extra['reference_videos'] = [bridge['upload_bytes_to_comfy'](data, f'scenelab_video_{jid}_refvideo_{i}.mp4') for i,data in enumerate(cfg.get('_reference_video_bytes', []))]
            queued = bridge['http_json'](bridge['comfy_url']() + '/prompt', {'prompt': build(cfg, name, extra)}, timeout=60)
            pid = queued.get('prompt_id')
            if not pid:
                raise RuntimeError('ComfyUIが動画生成を受け付けませんでした。' + str(queued)[:1000])
            update(jid, prompt_id=pid, stage='ComfyUIで動画を生成中（初回はモデル読み込みに時間がかかります）')
            deadline = time.monotonic() + 7200
            result = None
            while time.monotonic() < deadline:
                time.sleep(2)
                hist = bridge['http_json'](bridge['comfy_url']() + '/history/' + urllib.parse.quote(pid), timeout=30).get(pid)
                if not hist:
                    continue
                if hist.get('status', {}).get('status_str') == 'error':
                    detail = ''
                    for entry in hist.get('status', {}).get('messages', []):
                        if entry[0] == 'execution_error':
                            detail = str(entry[1].get('exception_message', ''))[:1500]
                    raise RuntimeError('ComfyUIで動画生成に失敗しました。' + detail)
                output = hist.get('outputs', {}).get('15', {})
                for key in ('images', 'videos', 'gifs'):
                    result = next((v for v in output.get(key, []) if str(v.get('filename', '')).lower().endswith('.mp4')), None)
                    if result:
                        break
                if result:
                    break
                if hist.get('status', {}).get('completed'):
                    raise RuntimeError('生成が終了しましたが、MP4出力が見つかりませんでした。')
            if not result:
                raise TimeoutError('動画生成の待機が2時間を超えました。ComfyUIのキューを確認してください。')
            update(jid, stage='動画を保存中')
            DATA.mkdir(parents=True, exist_ok=True)
            target = path_for(jid)
            tmp = target.with_suffix('.mp4.tmp')
            qs = urllib.parse.urlencode({k: result[k] for k in ('filename', 'subfolder', 'type') if k in result})
            try:
                with urllib.request.urlopen(bridge['comfy_url']() + '/view?' + qs, timeout=120) as response, tmp.open('wb') as stream:
                    while chunk := response.read(1024 * 1024):
                        stream.write(chunk)
                tmp.replace(target)
                item = {'id': jid, **{k:v for k,v in cfg.items() if not k.startswith('_')}, 'model': (cfg.get('_model_profile') or mode_config(cfg.get('generation_mode', 'i2v'), cfg.get('turbo_variant')))['label'], 'created_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
                        'url': '/video-file?id=' + jid}
                if raws: path_for(jid, '.png').write_bytes(raws[0])
                else: path_for(jid, '.png').write_bytes(cfg['_thumbnail_bytes'])
                for i, data in enumerate(raws, 1):
                    path_for(jid, f'.reference_{i}.png').write_bytes(data)
                if cfg.get('_last_source_bytes'): path_for(jid, '.last.png').write_bytes(cfg['_last_source_bytes'])
                for i,(guide,data) in enumerate(zip(cfg.get('guides',[]),cfg.get('_guides_bytes',[]))): path_for(jid,f'.guide_{i}.'+('mp4' if guide['kind']=='video' else 'png')).write_bytes(data)
                for i,data in enumerate(cfg.get('_reference_video_bytes', []),1): path_for(jid, f'.refvideo_{i}.mp4').write_bytes(data)
                item['reference_files'] = [jid + f'.reference_{i}.png' for i in range(1, len(raws)+1)]
                item['reference_count'] = len(raws) if cfg.get('generation_mode') == 'reference' else 0
                metadata = path_for(jid, '.json')
                metadata.with_suffix('.json.tmp').write_bytes(json.dumps(item, ensure_ascii=False, indent=2).encode('utf-8'))
                metadata.with_suffix('.json.tmp').replace(metadata)
            finally:
                tmp.unlink(missing_ok=True)
        warning = ''
        if cfg.get('project_id'):
            try:
                video_projects.attach(cfg['project_id'], cfg['cut_id'], jid)
            except Exception as exc:
                warning = 'シーンへの登録に失敗しました。生成した動画は保存されています。 ' + str(exc)
        update(jid, status='completed', stage='動画を保存しました。', video=item, project_warning=warning)
    except Exception as exc:
        update(jid, status='error', stage='生成に失敗しました。', error=str(exc))
    finally:
        try:
            bridge['release_comfy_vram']()
        except Exception as exc:
            print('[video] VRAM release failed:', exc, flush=True)
        WORK.release()


def prompt_warnings(body):
    source = body.get('llm_prompt_source')
    if not source or body.get('generation_mode','i2v') not in ('i2v','fl2v','reference','guide'):
        return []
    import video_prompt
    warnings = []
    if not isinstance(source, dict): return ['LLM作成時の設定情報を確認できません。']
    if source.get('mode','i2v') != body.get('generation_mode','i2v'): warnings.append('生成方式が変更されています。')
    if str(source.get('duration')) != str(body.get('duration')): warnings.append('長さが変更されています。')
    if source.get('request') != body.get('motion_request'): warnings.append('動作指示が変更されています。')
    if str(source.get('shot_count') or '') != str(body.get('prompt_shot_count') or ''): warnings.append('ショット数が変更されています。')
    if body.get('generation_mode')=='fl2v' and any(source.get(key,'')!=body.get(key,'') for key in ('source_id','last_source_id','first_frame_description','last_frame_description')): warnings.append('開始・終了画像または説明が変更されています。')
    try:
        if body.get('generation_mode')=='guide' and source.get('guide_signature')!=video_prompt.guide_signature(body): warnings.append('ガイド・配置位置・補足説明が変更されています。')
        if body.get('generation_mode')=='reference' and source.get('reference_signature')!=video_prompt.reference_signature(body):
            warnings.append('参照画像・順番・種別・補足説明が変更されています。')
        user,shots,interval=video_prompt.inputs({**body,'request':body.get('motion_request',''),'shot_count':body.get('prompt_shot_count')})
    except ValueError as exc:
        warnings.append(str(exc))
    return warnings


def start(body, bridge):
    global ACTIVE
    cfg = settings(body)
    warnings = prompt_warnings(body)
    if warnings and body.get('confirm_prompt_changes') is not True:
        raise ValueError('プロンプト作成後の変更を確認してから生成してください。 ' + ' '.join(warnings))
    if body.get('llm_prompt_source'):
        cfg['llm_prompt_source'] = body['llm_prompt_source']
        cfg['prompt_changes_confirmed'] = bool(warnings)
    mode = cfg['generation_mode']
    refs = body.get('references') if mode == 'reference' else None
    videos = cfg['reference_videos']
    if not isinstance(videos, list) or len(videos) > 3: raise ValueError('参照動画は最大3本です。')
    import video_media
    def clip_bytes(clip):
        if not isinstance(clip, dict): raise ValueError('動画素材を指定してください。')
        path = video_media.asset_path(clip.get('project_id'), clip.get('asset'))
        return path.read_bytes(), path.with_suffix('.png').read_bytes()
    if mode == 'reference' and videos:
        if any(not 48 <= integer(v.get('frames'), 48, 360, '参照動画フレーム数') <= 360 for v in videos) or sum(v['frames'] for v in videos) > 360:
            raise ValueError('参照動画は各2〜15秒、合計15秒以下にしてください。')
        pairs = [clip_bytes(v) for v in videos]
        cfg['_reference_video_bytes'] = [p[0] for p in pairs]
        cfg['_thumbnail_bytes'] = pairs[0][1]
    if mode == 'fl2v':
        cfg['_last_source_bytes'] = source_bytes(cfg.get('last_source'), bridge)
    if mode == 'guide':
        guides=cfg['guides']
        if not guides: raise ValueError('画像または動画ガイドを指定してください。')
        cfg['_guides_bytes']=[]
        for guide in guides:
            index=integer(guide.get('frame_idx',0),-9999,9999,'ガイド位置')
            index=index if index>=0 else cfg['frames']+index
            length=1 if guide['kind']=='image' else integer(guide.get('frames'),5,360,'ガイドフレーム数')
            if length>1 and length%17!=5: raise ValueError('動画ガイドは17k+5フレームで指定してください。')
            if index<0 or index+length>cfg['frames']: raise ValueError('ガイド区間が生成動画の範囲を超えています。')
            if guide['kind']=='image': data=thumbnail=source_bytes(guide['source'],bridge)
            else: data,thumbnail=clip_bytes(guide)
            cfg['_guides_bytes'].append(data)
            if '_thumbnail_bytes' not in cfg: cfg['_thumbnail_bytes']=thumbnail
        if sum(len(data) for guide,data in zip(guides,cfg['_guides_bytes']) if guide['kind']=='image')>60_000_000: raise ValueError('画像ガイドの合計は60MB以下にしてください。')
        raws = []
    elif mode == 'reference':
        raws = [source_bytes(ref, bridge) for ref in refs] if refs else ([] if videos else [source_bytes(body, bridge)])
    else:
        raws = [source_bytes(body, bridge)]
    if sum(map(len, raws)) > 60_000_000:
        raise ValueError('参照画像の合計は60MB以下にしてください。')
    raw = raws if cfg['generation_mode'] in ('reference', 'guide') else raws[0]
    if body.get('project_id') or body.get('cut_id'):
        project = video_projects.get(body.get('project_id'))
        cfg.update(project_id=project['id'], cut_id=body['cut_id'])
        scene = video_projects.cut_by_id(project, body['cut_id'])
        cfg['motion_request'] = video_projects.text(body.get('motion_request', ''), 12000, '動作指示')
        shots = body.get('prompt_shot_count')
        cfg['prompt_shot_count'] = '' if shots in ('', None) else integer(shots, 1, 30, 'ショット数')
        cfg['material_snapshot'] = {
            'source_id': scene.get('source_id') if mode in ('i2v', 'fl2v') else None,
            'last_source': cfg['last_source'] if mode == 'fl2v' else None,
            'references': [
                {**meta, 'project_source': ref.get('project_source')}
                for meta, ref in zip(cfg['references'], refs or [])
            ],
            'reference_videos': videos if mode == 'reference' else [],
            'guides': cfg['guides'] if mode == 'guide' else [],
            'first_frame_description': body.get('first_frame_description', '') if mode in ('i2v', 'fl2v') else '',
            'last_frame_description': body.get('last_frame_description', '') if mode == 'fl2v' else '',
        }
    if not WORK.acquire(blocking=False):
        raise RequestBusyError('動画を生成中です。完了してから実行してください。')
    try:
        ready = status(bridge, cfg['generation_mode'], cfg['turbo_variant'], profile=cfg['_model_profile'])
        if not ready['ready']:
            raise ValueError('H3の準備が必要です。必要ノード: ' + ', '.join(ready['missing_nodes']) + ' / 必要モデル: ' + ', '.join(ready['missing_files']))
        for key, (_, label) in SAMPLING_FIELDS.items():
            if cfg[key] and cfg[key] not in ready['sampling_choices'][key]:
                raise ValueError('ComfyUIで利用できる' + label + 'を選択してください。')
        cfg['sampling'] = {
            **cfg['_model_profile']['sampling'],
            **{key: cfg[key] for key in SAMPLING_FIELDS if cfg[key]},
        }
        if cfg.get('project_id'):
            video_projects.prepare_generation(cfg['project_id'], cfg['cut_id'], cfg, raws[0] if raws else cfg['_thumbnail_bytes'], body.get('seed', ''))
        jid = 'vid_' + uuid.uuid4().hex
        with LOCK:
            for old in list(JOBS):
                if JOBS[old]['status'] != 'running':
                    del JOBS[old]
            JOBS[jid] = {'id': jid, 'status': 'running', 'stage': '生成を開始しています。', 'settings': {k:v for k,v in cfg.items() if not k.startswith('_')}}
            ACTIVE = jid
        ctx = copy_context()
        threading.Thread(target=ctx.run, args=(run, jid, cfg, raw, bridge), daemon=True).start()
        return job(jid)
    except Exception:
        WORK.release()
        raise


def serve_file(handler, vid, source=False, reference_index=None):
    if reference_index is not None:
        index = integer(reference_index, 1, 9, '参照画像番号')
        return serve_path(handler, path_for(vid, f'.reference_{index}.png'), 'image/png')
    return serve_path(handler, path_for(vid, '.png' if source else '.mp4'), 'image/png' if source else 'video/mp4')


def serve_path(handler, path, content_type='video/mp4', filename=None):
    if not path.is_file():
        return handler.send_bytes(404, b'Not found', 'text/plain')
    import media_tools
    if content_type.startswith('image/'):
        return handler.send_bytes(200,path.read_bytes(),content_type)
    if content_type=='video/mp4' and media_tools.settings()['remove_metadata']:
        filename=filename or path.name
        try:path=media_tools.clean_video_path(path)
        except Exception as exc:return handler.send_bytes(500,str(exc).encode('utf-8'),'text/plain; charset=utf-8')
    size = path.stat().st_size
    start, end = 0, size - 1
    header = handler.headers.get('Range')
    if header:
        match = re.fullmatch(r'bytes=(\d*)-(\d*)', header)
        if not match or not any(match.groups()):
            handler.send_response(416)
            handler.send_header('Content-Range', f'bytes */{size}')
            handler.send_header('Content-Length', '0')
            handler.end_headers()
            return
        a, b = match.groups()
        if a:
            start = int(a)
            end = min(int(b), end) if b else end
        else:
            start = max(0, size - int(b))
        if start > end or start >= size:
            handler.send_response(416)
            handler.send_header('Content-Range', f'bytes */{size}')
            handler.send_header('Content-Length', '0')
            handler.end_headers()
            return
    handler.send_response(206 if header else 200)
    handler.send_header('Content-Type', content_type)
    handler.send_header('Content-Length', str(end - start + 1))
    handler.send_header('Accept-Ranges', 'bytes')
    handler.send_header('Cache-Control','no-store')
    handler.send_header('Content-Disposition', 'inline; filename="' + (filename or path.name) + '"')
    if header:
        handler.send_header('Content-Range', f'bytes {start}-{end}/{size}')
    handler.end_headers()
    with path.open('rb') as stream:
        stream.seek(start)
        remaining = end - start + 1
        while remaining:
            chunk = stream.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            handler.wfile.write(chunk)
            remaining -= len(chunk)
