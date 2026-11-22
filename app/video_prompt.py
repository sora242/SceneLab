"""Text-only I2V/R2V prompt rewriting using the bundled official and SceneLab skills."""
import hashlib
import json
import logging
import re
from pathlib import Path
import video
from storage_paths import DATA_DIR

ROOT = Path(__file__).with_name('scenelab-h3')
OFFICIAL_ROOT = DATA_DIR
OFFICIAL = ['h3-prompt-writing/SKILL.md', 'h3-prompt-writing/references/base-en.txt']
CUSTOM = ['i2v/SKILL.md', 'common/motion.md', 'common/camera.md', 'common/creative-direction.md', 'common/multi-shot.md', 'i2v/examples.md']
OPTIONAL_CUSTOM = {'common/creative-direction.md'}
FIRST_LINE = 'For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.'
FIELDS = ['integrated_multimodal_description', 'overall_soundscape', 'non_diegetic_music']


def system_prompt(mode='i2v'):
    if mode not in ('i2v','fl2v','reference','guide'): raise ValueError('LLMによる作成はI2V・FL2V・R2V・Add Guideに対応しています。')
    directory = {'reference':'r2v','guide':'addguide'}.get(mode,mode)
    official = ['h3-prompt-writing/SKILL.md', 'h3-prompt-writing/references/ref-en.txt', 'h3-prompt-writing/references/base-en.txt'] if mode == 'reference' else OFFICIAL
    custom = [p.replace('i2v/', directory+'/') for p in CUSTOM]
    if any(not (OFFICIAL_ROOT / path).is_file() for path in official):
        raise ValueError('MiniMax公式H3 Skillが未導入です。SceneLabフォルダーの Setup.bat を実行してください。手動の導入手順は説明書にあります。')
    required=[directory+'/system_prompt.txt',*[p for p in custom if p not in OPTIONAL_CUSTOM]]
    missing=[p for p in required if not (ROOT/p).is_file()]
    if missing: raise ValueError('H3プロンプト用Skillが未配置です：'+', '.join(missing))
    template = (ROOT / directory / 'system_prompt.txt').read_text(encoding='utf-8')
    for token, paths, root in [('{{official_h3_skill}}', official, OFFICIAL_ROOT), ('{{scenelab_h3_skills}}', custom, ROOT)]:
        if template.count(token) != 1:
            raise ValueError('H3システムプロンプトのプレースホルダーを確認してください。')
        template = template.replace(token, '\n\n'.join((root / p).read_text(encoding='utf-8') for p in paths if p not in OPTIONAL_CUSTOM or (root / p).is_file()))
    if re.search(r'\{\{.*?\}\}', template):
        raise ValueError('H3システムプロンプトに未展開の項目があります。')
    return template


def inputs(body):
    mode=body.get('generation_mode','i2v')
    if mode not in ('i2v','fl2v','reference','guide'):
        raise ValueError('LLMによるH3プロンプト作成はI2V・FL2V・R2V・Add Guide専用です。')
    references=reference_inventory(body) if mode=='reference' else None
    request = body.get('request', '')
    if not isinstance(request, str) or not 1 <= len(request.strip()) <= 12000:
        raise ValueError('動作指示を1〜12000文字で入力してください。')
    duration = video.integer(body.get('duration'), 4, 15, '長さ（秒）')
    # Only explicit total-duration wording; action/cut timings are separate.
    totals = re.findall(r'(?:^\s*|(?:全体|合計|長さ|動画の長さ)\s*(?:は|が|を|[:：])?\s*)(\d+(?:\.\d+)?)\s*秒(?!ごと|後)', request)
    totals += re.findall(r'\b(\d+(?:\.\d+)?)[ -]second(?:s)?\s+(?:video|clip)\b', request, re.I)
    if any(float(value) != duration for value in totals):
        raise ValueError('動作指示の動画秒数と「長さ（秒）」が一致しません。')
    stated_shots = [int(n) for n in re.findall(r'(\d+)\s*(?:ショット|カット|shots?\b)', request, re.I)]
    chosen = body.get('shot_count')
    shot_count = video.integer(chosen, 1, 30, 'ショット数') if chosen not in ('', None) else None
    if shot_count is not None and any(n != shot_count for n in stated_shots):
        raise ValueError('動作指示とショット数が矛盾しています。')
    intervals = re.findall(r'(\d+(?:\.\d+)?)\s*秒ごと', request)
    interval = float(intervals[0]) if intervals else None
    if interval is not None and (interval <= 0 or (shot_count is not None and interval * (shot_count-1) >= duration) or any(float(v) != interval for v in intervals)):
        raise ValueError('カット間隔とショット数が動画の長さに収まりません。')
    result = {'mode': {'reference':'R2V','fl2v':'FL2V','i2v':'I2V','guide':'AddGuide'}[mode], 'duration_seconds': duration}
    if references is not None: result['references']=references
    if mode=='fl2v':
        for key,picture in [('first_frame',1),('last_frame',2)]:
            description=body.get(key+'_description','')
            if not isinstance(description,str) or len(description)>4000: raise ValueError('フレームの説明は4000文字以内にしてください。')
            result[key]={'picture':picture,'description':description}
    if mode=='guide': result['guides']=guide_inventory(body,duration)
    result['request']=request
    if shot_count is not None: result['shot_count'] = shot_count
    return result, shot_count, interval


def guide_inventory(body,duration):
    guides=video.guides_from(body)
    if not guides: raise ValueError('ガイドを設定してください。')
    frames=duration*24;frames+=(5-frames%17)%17
    inventory=[];pictures=movies=0
    for guide in guides:
        description=guide.get('description','')
        if not isinstance(description,str) or len(description)>4000: raise ValueError('ガイドの補足説明は4000文字以内にしてください。')
        index=video.integer(guide.get('frame_idx',0),-9999,9999,'ガイド位置')
        if index<0:index=frames+index
        length=1 if guide['kind']=='image' else video.integer(guide.get('frames'),5,360,'ガイドフレーム数')
        if length>1 and length%17!=5: raise ValueError('動画ガイドは17k+5フレームで指定してください。')
        if index<0 or index+length>frames: raise ValueError('ガイド区間が生成動画の範囲を超えています。')
        if guide['kind']=='image':
            pictures+=1;entry={'picture':pictures,'time_seconds':index/24}
        else:
            movies+=1;entry={'movie':movies,'time_seconds':index/24,'duration_seconds':length/24}
        entry['description']=description;inventory.append(entry)
    return inventory


def guide_signature(body):
    guides=video.guides_from(body)
    value=[{k:g[k] for k in ('id','kind','source','project_id','asset','frames','frame_idx','description') if k in g} for g in guides]
    for g in value:
        g['frame_idx']=int(g.get('frame_idx',0));g['description']=g.get('description','')
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def validate_prompt(text, duration, shot_count=None, interval=None):
    if not isinstance(text, str) or not text.strip() or len(text) > 12000:
        raise ValueError('LLMのH3プロンプトが空、または12000文字を超えています。')
    text = text.strip().replace('\r\n', '\n')
    if not text.startswith(FIRST_LINE + '\n\n') or '```' in text or re.search(r'^\s*#{1,6}\s', text, re.M):
        raise ValueError('LLMの返答がI2Vの先頭行・プレーンテキスト形式に合いません。')
    body = text[len(FIRST_LINE):].strip()
    fields = list(re.finditer(r'^(integrated_multimodal_description|overall_soundscape|non_diegetic_music):[ \t]*', body, re.M))
    if [m.group(1) for m in fields] != FIELDS or fields[0].start() != 0:
        raise ValueError('LLMの返答の3フィールドの名前・順序が正しくありません。')
    parts = [body[m.end():fields[i+1].start() if i+1 < len(fields) else len(body)].strip() for i,m in enumerate(fields)]
    if any(not part for part in parts):
        raise ValueError('LLMの返答に空のフィールドがあります。')
    if re.search(r'<(?:Subject|Video|Audio)\s+\d+>|<Picture\s+(?!1>)[^>]+>', text) or re.search(r'^(?:subject_definitions|summary|retention_analysis|detailed_description):', text, re.M):
        raise ValueError('LLMの返答にI2V以外の参照ラベル・形式が含まれています。')
    validate_timeline(parts[0], duration, shot_count, interval)
    return text


def validate_timeline(description, duration, shot_count=None, interval=None, style_prefix=False):
    shots = list(re.finditer(r'\[Shot (\d+)\]', description))
    if not shots or (not style_prefix and shots[0].start() != 0) or [int(m.group(1)) for m in shots] != list(range(1, len(shots)+1)):
        raise ValueError('LLMの返答のショット数・番号が指示と一致しません。')
    if shot_count is not None and len(shots) != shot_count:
        raise ValueError('LLMの返答のショット数が指定と一致しません。')
    previous = 0
    for i,m in enumerate(shots):
        following = description[m.end():shots[i+1].start() if i+1 < len(shots) else len(description)].lstrip()
        timestamp = re.match(r'At (\d{2}):(\d{2})\.(\d{3}),', following)
        if i == 0:
            if timestamp: raise ValueError('Shot 1の先頭にはカット時刻を付けません。')
            continue
        if not timestamp: raise ValueError('Shot 2以降のカット時刻がありません。')
        minute,second,millis = map(int, timestamp.groups())
        cut = minute*60+second+millis/1000
        if second >= 60 or not previous < cut < duration or (interval is not None and abs(cut-i*interval) > .001):
            raise ValueError('LLMの返答のカット時刻が動画の長さ・指示と一致しません。')
        previous = cut
    for match in re.finditer(r'\b(\d+(?:\.\d+)?)\s+seconds?\b', description, re.I):
        if float(match.group(1)) > duration:
            raise ValueError('LLMの返答の時刻が動画の長さを超えています。')


def reference_inventory(body):
    refs=body.get('references') or []
    clips=body.get('reference_videos') or []
    if not isinstance(refs,list) or len(refs)>9: raise ValueError('参照画像は最大9枚です。')
    if not isinstance(clips,list) or len(clips)>3: raise ValueError('参照動画は最大3本です。')
    if not refs and not clips: raise ValueError('参照画像または参照動画を設定してください。')
    metadata=video.reference_metadata({'references':refs}) if refs else []
    inventory=[{'picture':i,'role':ref['role'],'description':ref['description']} for i,ref in enumerate(metadata,1)]
    for i,clip in enumerate(clips,1):
        if not isinstance(clip,dict): raise ValueError('参照動画の設定が不正です。')
        description=clip.get('description','')
        if not isinstance(description,str) or len(description)>4000: raise ValueError('参照動画の補足説明は4000文字以内にしてください。')
        inventory.append({'movie':i,'description':description})
    return inventory


def reference_signature(body):
    inventory=reference_inventory(body)
    sources=[{k:ref[k] for k in ('project_source','gallery_id','image_data') if k in ref} for ref in (body.get('references') or [])]
    clips=[{k:clip[k] for k in ('project_id','asset','start','frames') if k in clip} for clip in (body.get('reference_videos') or [])]
    for clip in clips:
        if 'start' in clip: clip['start']=float(clip['start']) or 0.0
    return hashlib.sha256(json.dumps([inventory,sources,clips],ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def validate_reference_prompt(text,duration,references,shot_count=None,interval=None):
    if not isinstance(text,str) or not text.strip() or len(text)>12000: raise ValueError('LLMのH3プロンプトが空、または12000文字を超えています。')
    text=text.strip().replace('\r\n','\n')
    names=['subject_definitions','summary','retention_analysis','detailed_description','overall_soundscape','non_diegetic_music']
    fields=list(re.finditer(r'^(subject_definitions|summary|retention_analysis|detailed_description|overall_soundscape|non_diegetic_music):[ \t]*',text,re.M))
    if '```' in text or re.search(r'^\s*#{1,6}\s',text,re.M) or [m.group(1) for m in fields]!=names or fields[0].start()!=0: raise ValueError('LLMの返答がR2Vの6フィールド形式・順序に合いません。')
    parts=[text[m.end():fields[i+1].start() if i+1<len(fields) else len(text)].strip() for i,m in enumerate(fields)]
    if any(not part for part in parts): raise ValueError('LLMの返答に空のフィールドがあります。')
    picture_count=sum('picture' in ref for ref in references);movie_count=sum('movie' in ref for ref in references)
    if any(not 1<=int(n)<=picture_count for n in re.findall(r'<Picture (\d+)>',text)) or any(not 1<=int(n)<=movie_count for n in re.findall(r'<Video (\d+)>',text)) or re.search(r'<Audio \d+>',text): raise ValueError('LLMの参照ラベルが設定した画像・動画一覧と一致しません。')
    defined=set(re.findall(r'^\s*<Subject (\d+)>',parts[0],re.M))
    if not set(re.findall(r'<Subject (\d+)>',text)) <= defined: raise ValueError('LLMの返答に未定義のSubjectがあります。')
    validate_timeline(parts[3],duration,shot_count,interval,style_prefix=True)
    return text


def validate_for_mode(text,user,shots,interval):
    if user['mode']=='AddGuide':
        fields=list(re.finditer(r'^(integrated_multimodal_description|overall_soundscape|non_diegetic_music):[ \t]*',text,re.M))
        if '```' in text or [m[1] for m in fields]!=FIELDS or fields[0].start()!=0: raise ValueError('LLMの返答の3フィールド形式・順序を確認してください。')
        parts=[text[m.end():fields[i+1].start() if i+1<len(fields) else len(text)].strip() for i,m in enumerate(fields)]
        if any(not part for part in parts): raise ValueError('LLMの返答に空のフィールドがあります。')
        if re.search(r'(?:Picture|Video) \d+|frame_idx|subject_definitions:|retention_analysis:',text): raise ValueError('Add Guideの返答に参照ラベルやノード用の情報が含まれています。')
        validate_timeline(parts[0],user['duration_seconds'],shots,interval,style_prefix=True)
        return text
    if user['mode']=='FL2V':
        normalized=text.strip().replace('\r\n','\n')
        match=re.match(r'How the reference pictures align with the target video — Picture 1 \(from Shot 1\) aligns with the 0\.00-second mark of the target video; Picture 2 \(from Shot (\d+)\) aligns with the (\d+\.\d{2})-second mark of the target video\.\n\n',normalized)
        if not match: raise ValueError('LLMの返答がFL2Vの開始・終了フレーム整合行の形式に合いません。')
        if float(match[2])!=user['duration_seconds']: raise ValueError('FL2Vの終了フレーム時刻が動画の長さと一致しません。')
        rest=normalized[match.end():]
        if int(match[1])!=len(re.findall(r'\[Shot \d+\]',rest)): raise ValueError('FL2Vの終了フレームのショット番号が最終ショットと一致しません。')
        validate_prompt(FIRST_LINE+'\n\n'+rest.replace('<Picture 2>','<Picture 1>'),user['duration_seconds'],shots,interval)
        return text
    if user['mode']=='R2V': return validate_reference_prompt(text,user['duration_seconds'],user['references'],shots,interval)
    return validate_prompt(text,user['duration_seconds'],shots,interval)


RETENTION_MARKERS = {'fully_preserved','partially_preserved','attribute_transfer','weak_reference'}
LOGGER = logging.getLogger('scenelab.h3_prompt')


def output_warnings(text,user,shots=None,interval=None):
    warnings=[]
    try:
        validate_for_mode(text,user,shots,interval)
    except ValueError as exc:
        warnings.append(str(exc))
    expected=set(FIELDS) if user['mode']!='R2V' else {'subject_definitions','summary','retention_analysis','detailed_description','overall_soundscape','non_diegetic_music'}
    for field in re.findall(r'^([a-z_]+):',text,re.M):
        if field not in expected: warnings.append('公式形式にないフィールド「'+field+'」が含まれています。')
    if user['mode']=='R2V':
        section=re.search(r'^\s*retention_analysis:[ \t]*(.*?)(?=^[a-z_]+:[ \t]*|\Z)',text,re.M|re.S)
        if section:
            for line in section.group(1).splitlines():
                if not line.strip():continue
                match=re.match(r'\s*(?:[-*]\s*)?(<(?:Subject|Picture|Video|Audio) \d+>[^:\n]*):\s*([^\s:]+)',line)
                if not match:
                    warnings.append('retention_analysis: 保持マーカーを読み取れない行があります。')
                elif match.group(2) not in RETENTION_MARKERS:
                    warnings.append('retention_analysis: '+match.group(1)+' の保持マーカー「'+match.group(2)+'」は許可された4種類に含まれていません。')
    return list(dict.fromkeys(warnings))


def generate(body, bridge):
    user, shots, interval = inputs(body)
    mode=body.get('generation_mode','i2v')
    if mode=='fl2v':
        video.source_bytes(body.get('first_source'),bridge)
        video.source_bytes(body.get('last_source'),bridge)
    system = system_prompt(mode)
    llm_user = user
    if mode == 'i2v':
        description = body.get('first_frame_description', '')
        if not isinstance(description, str) or len(description) > 4000:
            raise ValueError('開始画像の補足説明は4000文字以内にしてください。')
        if description.strip():
            llm_user = {**user, 'request': user['request'] + '\n\n開始画像（Picture 1）の補足説明：' + description.strip()}
    messages = [{'role':'system','content':system}, {'role':'user','content':json.dumps(llm_user,ensure_ascii=False)}]
    output = bridge['llm_text'](messages, temperature=.45)
    if not isinstance(output,str) or not output.strip() or len(output)>12000:
        return {'valid':False,'prompt':output if isinstance(output,str) else '', 'error':'LLMの返答が空、または12000文字を超えています。'}
    warnings=output_warnings(output,user,shots,interval)
    for warning in warnings: LOGGER.warning('[H3 prompt] %s',warning)
    prompt=output
    return {'valid':True, 'prompt':prompt, 'warnings':warnings, 'source':{'request':user['request'], 'duration':user['duration_seconds'], 'shot_count':user.get('shot_count',''), 'mode':mode, 'system_characters':len(system), 'system_sha256':hashlib.sha256(system.encode()).hexdigest()}}
