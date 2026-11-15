"""LoRA and literal keywords applied only to the final image graph."""
import copy
import math

MODES = ('chat', 'edit', 'explore', 'inspire')

def defaults(mode):
    return dict(keywords='', negative_prompt='', loras=[])

def validate(value, backend):
    if backend == 'user_workflow':
        raise ValueError('独自ワークフローはLoRA・キーワードの対象外です。')
    if isinstance(value, dict):
        value = copy.deepcopy(value)
        value.setdefault('negative_prompt', '')  # Settings saved before negative support.
    if not isinstance(value, dict) or set(value) != {'keywords', 'negative_prompt', 'loras'}:
        raise ValueError('LoRA・キーワードの形式が不正です。')
    if not isinstance(value['keywords'], str) or len(value['keywords']) > 10000:
        raise ValueError('キーワードは10000文字以内で指定してください。')
    if not isinstance(value['negative_prompt'], str) or len(value['negative_prompt']) > 10000:
        raise ValueError('ネガティブプロンプトは10000文字以内で指定してください。')
    if value['negative_prompt'].strip() and backend not in ('sdxl', 'anima', 'qwen21'):
        raise ValueError('このモデルのワークフローはネガティブプロンプトに対応していません。')
    if not isinstance(value['loras'], list) or len(value['loras']) > 16:
        raise ValueError('LoRAは16個まで指定できます。')
    if value['loras'] and backend not in ('sdxl', 'anima'):
        raise ValueError('このモデルはLoRAに対応していません。')
    for item in value['loras']:
        if not isinstance(item, dict) or set(item) != {'name','enabled','strength','keywords'}:
            raise ValueError('LoRAの形式が不正です。')
        name = item['name']
        if not isinstance(name,str) or not name or len(name)>500 or name.startswith(('/', '\\')) or ':' in name or '..' in name.replace('\\','/').split('/'):
            raise ValueError('LoRAのファイル名が不正です。')
        if type(item['enabled']) is not bool or type(item['strength']) not in (int,float) or not math.isfinite(item['strength']) or not -2 <= item['strength'] <= 2:
            raise ValueError('LoRAの強度は−2〜2で指定してください。')
        if not isinstance(item['keywords'],str) or len(item['keywords'])>10000:
            raise ValueError('LoRAのキーワードは10000文字以内で指定してください。')
    return value

def active(profile):
    value=profile.get('image_modifiers', defaults('chat'))
    return [v for v in value['loras'] if v['enabled']]

def keywords(profile):
    value=profile.get('image_modifiers', defaults('chat'))
    return ', '.join(s.strip() for s in [value['keywords'], *(v['keywords'] for v in active(profile))] if s.strip())

def apply(graph, profile):
    if profile['backend']=='user_workflow':
        return graph
    graph=copy.deepcopy(graph)
    backend=profile['backend']
    target = {'sdxl':('2','text'), 'anima':('77','text'), 'z_image':('57:27','text'),
              'qwen21':('459:474' if '459:474' in graph else '5','prompt'),
              'flux3':('4' if '4' in graph else '18:4','text')}[backend]
    extra=keywords(profile)
    if extra:
        node,field=target
        original=graph[node]['inputs'][field]
        if isinstance(original,str):
            graph[node]['inputs'][field]=original+'\n'+extra
        else:
            graph['scenelab_keywords']={'class_type':'StringConcatenate','inputs':{
                'string_a':original,'string_b':extra,'delimiter':'\n'}}
            graph[node]['inputs'][field]=['scenelab_keywords',0]
    negative = profile.get('image_modifiers', {}).get('negative_prompt', '').strip()
    if negative:
        negative_target = {'sdxl': ('3', 'text'), 'anima': ('75', 'text'),
                           'qwen21': ('459:474' if '459:474' in graph else '5', 'negative_prompt')}.get(backend)
        if negative_target is None:
            raise ValueError('このモデルのワークフローはネガティブプロンプトに対応していません。')
        node, field = negative_target
        original = graph[node]['inputs'].get(field, '')
        graph[node]['inputs'][field] = original + ('\n' if original else '') + negative
    selected=active(profile)
    if selected:
        model_ref,clip_ref = (['1',0],['1',1]) if backend=='sdxl' else (['78',0],['71',0])
        old_model,old_clip=model_ref,clip_ref
        existing=list(graph.values())
        for i,item in enumerate(selected):
            key='scenelab_lora_'+str(i)
            # Anima's Qwen text encoder is left unchanged; its LoRAs patch the diffusion model.
            inputs=dict(model=model_ref,lora_name=item['name'],strength_model=item['strength'])
            if backend=='sdxl':
                inputs.update(clip=clip_ref,strength_clip=item['strength'])
            graph[key]={'class_type':'LoraLoader' if backend=='sdxl' else 'LoraLoaderModelOnly','inputs':inputs}
            model_ref=[key,0]
            if backend=='sdxl': clip_ref=[key,1]
        for node in existing:
            for field,value in list(node['inputs'].items()):
                if value==old_model: node['inputs'][field]=model_ref
                elif backend=='sdxl' and value==old_clip: node['inputs'][field]=clip_ref
    return graph
