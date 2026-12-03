(() => {
 const el=id=>document.getElementById(id),page=el('settingsView');
 const labels={checkpoint:'一体型SDXLチェックポイント',diffusion:'画像モデル',text_encoder:'テキストエンコーダー',vae:'VAE',steps:'Steps',cfg:'CFG',sampler_name:'Sampler',scheduler:'Scheduler',sigmas:'Sigmas（カンマ区切り）'};
 let displayModelBeforeTheme=null;let displaySizeBeforeTheme=null;
 let data={models:[],connected:false},view=window.currentAppView||'chat',loading=null;
 const drafts=new Map();
 const state=document.createElement('p');state.setAttribute('role','status');
 const refresh=button('ComfyUIに接続・一覧を更新',async()=>{
  if(await saveConnection()){
   await loading;
   await load();
  }
 });
 const connection=document.createElement('section');connection.className='modelSettingsCard';connection.style.marginTop='20px';
 const connectionTitle=document.createElement('h3');connectionTitle.textContent='ComfyUIの接続先';
 const connectionHint=document.createElement('p');connectionHint.className='sub';
 connectionHint.textContent='ComfyUIを開いているブラウザのアドレスバーからURLをコピーして貼り付けてください。URLはComfyUIの起動ログでも確認できます。入力したURLは自動で保存されます。';
 const connectionUrl=document.createElement('input');connectionUrl.type='url';connectionUrl.placeholder='http://127.0.0.1:8188';
 const connectionReport=document.createElement('p');connectionReport.setAttribute('role','status');
 connection.append(connectionTitle,connectionHint);
 field(connection,'ComfyUIのURL',connectionUrl);
 const comfyUnload=document.createElement('input');comfyUnload.type='checkbox';
 const comfyUnloadLabel=document.createElement('label');
 comfyUnloadLabel.append(comfyUnload,document.createTextNode(' 画像・動画生成後にComfyUIのモデルをアンロード'));
 const comfyUnloadNow=button('アンロードを実行する',async()=>{
  comfyUnloadNow.disabled=true;
  try{if(!await saveConnection())return;connectionReport.textContent='アンロードしています…';const result=await api('/api/comfy/unload',{});connectionReport.textContent=result.message;}
  catch(e){connectionReport.textContent=e.message;}
  finally{comfyUnloadNow.disabled=false;}
 });
 comfyUnloadNow.style.marginLeft='10px';connection.append(comfyUnloadLabel,comfyUnloadNow,connectionReport,state,refresh);
 let savedConnectionUrl,savedComfyUnload=false,connectionTimer,connectionSave=Promise.resolve(true);
 connectionUrl.disabled=comfyUnload.disabled=true;
 comfyUnload.onchange=saveConnection;
 connectionUrl.oninput=()=>{
  clearTimeout(connectionTimer);
  connectionReport.textContent='';
  connectionTimer=setTimeout(saveConnection,500);
 };
 connectionUrl.onchange=saveConnection;
 const [imageModels,videoModels]=[['imageModelSettings','画像モデル'],['videoModelSettings','動画モデル']].map(([id,label])=>{
  const section=document.createElement('section');section.className='modelSettingsGroup';
  const heading=document.createElement('h3');heading.id=id;heading.textContent=label;
  const grid=document.createElement('div');grid.className='modelSettingsGrid';
  section.setAttribute('aria-labelledby',id);section.append(heading,grid);
  return {section,grid};
 });
 const title=document.createElement('h2');title.textContent='設定';
 const intro=document.createElement('p');intro.textContent='LLMとComfyUIの接続先、画像・動画モデルのファイルを設定します。';
 const wrap=document.createElement('div');wrap.className='modelSettingsPage';wrap.append(title,intro,llmConnectionCard(),connection,imageModels.section,videoModels.section,mediaToolsCard());page.append(wrap);
 const panel=document.createElement('div');panel.id='modelParameters';panel.className='controlGroup';el('leftPanel').append(panel);const modifierPanel=document.createElement('div');modifierPanel.id='modelModifiers';modifierPanel.className='controlGroup';el('imageReferenceGroup').before(modifierPanel);const referenceHint=document.createElement('div');referenceHint.id='characterReferenceHint';referenceHint.className='controlGroup sub';referenceHint.textContent='キャラクターの参照画像は使いません。';referenceHint.hidden=true;el('characterGroup').before(referenceHint);
 const sizeGroup=el('sizeGroup');
 const sizeHint=document.createElement('div');
 sizeHint.className='sub';
 sizeHint.setAttribute('role','status');
 sizeGroup.append(sizeHint);
 window.imageSizeLabel=(id,width,height)=>{
  const model=data.models.find(item=>item.id===id);
  if(model?.backend!=='user_workflow')return width+' × '+height;
  const {bindings={}}=model;
  if(bindings.width&&bindings.height)return width+' × '+height;
  if(bindings.width)return '幅 '+width+' ／ 高さはワークフロー指定';
  if(bindings.height)return '幅はワークフロー指定 ／ 高さ '+height;
  return '画像サイズはワークフロー指定';
 };
 function syncSizeControls(model){
  const themeModel=view==='explore'?window.exploreParameterModel?.():view==='inspire'?window.inspireParameterModel?.():null;
  if(themeModel){if(displayModelBeforeTheme===null)displayModelBeforeTheme=generationModelId(el('generationModel').value);if([...el('generationModel').options].some(option=>option.value===themeModel))el('generationModel').value=themeModel;}
  else{el('generationModel').value=generationModelId(displayModelBeforeTheme??el('generationModel').value);displayModelBeforeTheme=null;}
  el('generationModel').disabled=Boolean(themeModel);
  el('characterSelect').disabled=Boolean(themeModel);
  const themeSettings=view==='explore'?window.exploreParameterSettings?.():view==='inspire'?window.inspireParameterSettings?.():null;
  if(themeSettings){if(displaySizeBeforeTheme===null)displaySizeBeforeTheme={width:el('width').value,height:el('height').value};el('width').value=themeSettings.width;el('height').value=themeSettings.height;}
  else if(displaySizeBeforeTheme!==null){el('width').value=displaySizeBeforeTheme.width;el('height').value=displaySizeBeforeTheme.height;displaySizeBeforeTheme=null;}
  const usesWorkflow=model?.backend==='user_workflow';
  const widthLocked=usesWorkflow&&!model.bindings?.width;
  const heightLocked=usesWorkflow&&!model.bindings?.height;
  el('width').disabled=Boolean(themeModel)||widthLocked;
  el('height').disabled=Boolean(themeModel)||heightLocked;
  for(const preset of sizeGroup.querySelectorAll('.preset'))preset.disabled=el('width').disabled||el('height').disabled;
  sizeHint.textContent=widthLocked&&heightLocked
   ? '画像サイズはワークフローで決まります。ここでは変更できません。'
   : widthLocked ? '幅はワークフローで決まります。'
   : heightLocked ? '高さはワークフローで決まります。'
   : themeModel ? 'このテーマの画像サイズは作成時の指定で固定されています。' : '';
  sizeHint.hidden=!sizeHint.textContent;
 }
 const originalLabel=modelLabel;modelLabel=value=>data.models.find(m=>m.id===value)?.label||originalLabel(value);
 function removeButton(text,action){const b=button(text,action);b.classList.add('danger');return b;}
 function mediaToolsCard(){
  const section=document.createElement('section');section.className='modelSettingsCard';section.id='mediaToolsSettings';
  const title=document.createElement('h3');title.textContent='画像・動画ツール';
  const hint=document.createElement('p');hint.className='sub';hint.textContent='チェックすると、拡大画像と画像・動画のダウンロードからプロンプト・ワークフローなどのメタデータを除きます。';
  const report=document.createElement('p');report.className='sub';report.setAttribute('role','status');let enabled=false;
  const label=document.createElement('label'),toggle=document.createElement('input');toggle.type='checkbox';toggle.id='removeMediaMetadata';toggle.disabled=true;label.append(toggle,document.createTextNode(' メタデータを削除'));
  toggle.onchange=async()=>{toggle.disabled=true;report.textContent='';try{const value=await api('/api/media-tools',{remove_metadata:toggle.checked});apply(value);refreshVisibleImages();}catch(error){toggle.checked=enabled;report.textContent=error.message;}finally{toggle.disabled=false;}};
  function apply(value){enabled=value.remove_metadata;toggle.checked=enabled;}
  function refreshVisibleImages(){const version=String(Date.now());for(const image of document.querySelectorAll('img[src]')){try{const url=new URL(image.getAttribute('src'),location.href);if(url.origin!==location.origin||!['http:','https:'].includes(url.protocol))continue;url.searchParams.set('_media_policy',version);image.src=url.href;}catch{}}}
  section.append(title,label,hint,report);api('/api/media-tools').then(apply).catch(error=>report.textContent=error.message).finally(()=>toggle.disabled=false);return section;
 }
 function button(text,action){const b=document.createElement('button');b.type='button';b.className='secondary';b.textContent=text;b.onclick=action;return b;}
 async function api(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const d=await readApiResponse(r);if(!r.ok)throw Error(d.error||'設定を取得できません。');return d;}
 function llmConnectionCard(){
  const card=document.createElement('section');card.className='modelSettingsCard';
  const title=document.createElement('h3');title.textContent='LLMの接続先';
  const hint=document.createElement('p');hint.className='sub';
  hint.textContent='OpenAI互換APIを使います。使用するサーバーのAPI URLとモデルIDを指定してください。クラウドを選ぶと、会話履歴・テーマ・材料・キャラクターのメモなど、LLMへの入力が接続先に送信されます。';
  const url=document.createElement('input');url.type='url';
  const model=document.createElement('input');model.type='text';model.maxLength=300;
  const apiKey=document.createElement('input');apiKey.type='password';apiKey.autocomplete='new-password';apiKey.maxLength=2048;
  const keyHint=document.createElement('p');keyHint.className='sub';
  keyHint.textContent='APIキーは接続先ごとに保存されます。初めて使う接続先では、発行したキーを貼り付けてください。';
  const picker=document.createElement('div');picker.hidden=true;
  const models=document.createElement('select');models.className='select';
  field(picker,'取得したモデルから選択',models);
  models.onchange=()=>{
   if(!models.value)return;
   model.value=models.value;
   notice.textContent='';
   save();
  };
  const notice=document.createElement('p');notice.className='sub';notice.setAttribute('role','status');
  let saved,timer,queue=Promise.resolve(true),urlRevision=0;
  const removeKey=button('この接続先のAPIキーを解除',()=>{
   apiKey.value='';
   notice.textContent='';
   save(true);
  });
  function showKeyState(){
   let active;
   try{if(new URL(url.value).origin===new URL(saved?.url).origin)active=saved;}catch(_e){}
   apiKey.placeholder=active?.has_api_key?'設定済み（貼り付けて更新）':active?.key_env?'環境変数を使用中':'';
   removeKey.hidden=!(active?.has_api_key||active?.key_env);
  }
  showKeyState();
  const list=button('LLMのモデル一覧を取得',async()=>{
   if(!url.value.trim()){
    notice.textContent='先にLLMのAPI URLを入力してください。';
    return;
   }
   const revision=urlRevision;
   list.disabled=true;
   picker.hidden=true;
   notice.textContent='モデル一覧を取得しています…';
   try{
    if(!await save()||revision!==urlRevision)return;
    const result=await api('/api/llm/models',{url:url.value});
    if(revision!==urlRevision)return;
    const placeholder=document.createElement('option');
    placeholder.value='';placeholder.textContent='モデルを選択…';placeholder.disabled=true;
    models.replaceChildren(placeholder);
    for(const id of result.models){
     const option=document.createElement('option');option.value=id;option.textContent=id;models.append(option);
    }
    models.value=result.models.includes(model.value)?model.value:'';
    picker.hidden=result.models.length===0;
    notice.textContent=picker.hidden?'モデル一覧が空です。モデルIDは手入力できます。':'';
   }catch(e){
    if(revision===urlRevision)notice.textContent=e.message;
   }finally{
    list.disabled=false;
   }
  });
  card.append(title,hint);
  field(card,'LLMのAPI URL',url);
  field(card,'APIキー（任意）',apiKey);
  card.append(keyHint,removeKey,list,picker);
  field(card,'モデルID（手入力も可）',model);
  const unloadSection=document.createElement('div');unloadSection.hidden=true;
  const unloadProvider=document.createElement('select');unloadProvider.className='select';unloadProvider.disabled=true;
  for(const [value,label] of [['','しない'],['ollama','Ollama'],['lmstudio','LM Studio'],['strata','Strata（完全アンロード）'],['strata_elastic','Strata（VRAM Elastic）']]){
   const option=document.createElement('option');option.value=value;option.textContent=label;unloadProvider.append(option);
  }
  field(unloadSection,'画像生成前のLLMのVRAM解放',unloadProvider);
  const reserveSection=document.createElement('div');
  const reserve=document.createElement('input');reserve.type='number';reserve.min='0';reserve.max='1048576';reserve.step='1000';reserve.value='16000';reserve.disabled=true;reserve.className='input';
  field(reserveSection,'画像生成前に確保する空きVRAM（MiB）',reserve);
  const elasticHint=document.createElement('p');elasticHint.className='sub';elasticHint.textContent='Strataの起動設定（JSON）で "vram_elastic": true にしてStrataを再起動してください。指定値はGPU全体の目標空き容量で、追加の解放量ではありません。モデルの一部はVRAMに残ります。縮小後は次のLLM要求前に1回だけ復元します。目標未達や調整失敗でも生成を続けます。ComfyUIがVRAMを保持している場合は、画像生成後のモデル解放も検討してください。詳しくはREADMEを参照してください。';
  reserveSection.append(elasticHint);unloadSection.append(reserveSection);
  reserve.onchange=()=>save();
  const unloadHint=document.createElement('p');unloadHint.className='sub';
  unloadHint.textContent='LM Studioでは Developer → Server Settings の Just in Time Model Loading をオンにしてください。';
  unloadSection.append(unloadHint);
  const unloadNow=button('アンロードを実行する',async()=>{
   unloadNow.disabled=true;
   try{if(!await save())return;notice.textContent='アンロードしています…';const result=await api('/api/llm/unload',{});notice.textContent=result.message;}
   catch(e){notice.textContent=e.message;}
   finally{unloadNow.disabled=false;}
  });
  const manualHint=document.createElement('p');manualHint.className='sub';manualHint.textContent='処理していないときに実行できます。VRAM Elasticを選択している場合も完全アンロードします。';
  unloadSection.append(unloadNow,manualHint);
  card.append(unloadSection,notice);
  function syncUnloadOption(){
   let local=false;
   try{local=['127.0.0.1','localhost','[::1]'].includes(new URL(url.value).hostname);}catch(_e){}
   unloadSection.hidden=!local;
   if(!local)unloadProvider.value='';
   unloadHint.hidden=unloadProvider.value!=='lmstudio';
   reserveSection.hidden=unloadProvider.value!=='strata_elastic';
  }
  unloadProvider.onchange=()=>{syncUnloadOption();save();};
  url.disabled=model.disabled=apiKey.disabled=list.disabled=true;
  api('/api/llm/connection').then(settings=>{
   saved=settings;
   url.value=settings.url;
   model.value=settings.model;
   unloadProvider.value=settings.unload_provider||'';
   reserve.value=settings.strata_reserve_mib??16000;
   syncUnloadOption();
   showKeyState();
  }).catch(e=>{
   notice.textContent=e.message;
  }).finally(()=>{
   url.disabled=model.disabled=apiKey.disabled=list.disabled=unloadProvider.disabled=reserve.disabled=false;
  });
  function save(remove=false){
   clearTimeout(timer);
   queue=queue.then(async()=>{
    const input={url:url.value,model:model.value,unload_provider:unloadProvider.value,strata_reserve_mib:Number(reserve.value)};
    if(!reserve.value.trim()||!Number.isInteger(input.strata_reserve_mib)||input.strata_reserve_mib<0||input.strata_reserve_mib>1048576){notice.textContent='空きVRAMを0〜1048576 MiBの整数で指定してください。';return false;}
    const secret=apiKey.value;
    if(secret||remove)input.api_key=remove?'':secret;
    if(!('api_key' in input)&&input.url===saved?.url&&input.model===saved.model&&input.unload_provider===(saved.unload_provider||'')&&input.strata_reserve_mib===(saved.strata_reserve_mib??16000))return true;
    try{
     saved=await api('/api/llm/connection',input);
     if(input.url===url.value)url.value=saved.url;
     if(input.model===model.value)model.value=saved.model;
     if(input.unload_provider===unloadProvider.value)unloadProvider.value=saved.unload_provider||'';
     syncUnloadOption();
     if(!remove&&secret===apiKey.value)apiKey.value='';
     showKeyState();
     return true;
    }catch(e){
     notice.textContent='保存できません：'+e.message;
     return false;
    }
   });
   return queue;
  }
  for(const input of [url,model,apiKey]){
   input.oninput=event=>{
    clearTimeout(timer);
    notice.textContent='';
    if(input===url){apiKey.value='';syncUnloadOption();showKeyState();}
    if(input!==model){urlRevision++;picker.hidden=true;models.replaceChildren();}
    else if(!picker.hidden)models.value=[...models.options].some(option=>option.value===model.value)?model.value:'';
    if(input!==apiKey||event?.inputType==='insertFromPaste')timer=setTimeout(save,500);
   };
   input.onchange=()=>save();
  }
  return card;
 }
 function saveConnection(){
  clearTimeout(connectionTimer);
  if(connectionUrl.disabled)return connectionSave;
  const input=connectionUrl.value,unload=Boolean(comfyUnload.checked);
  const current=()=>input===connectionUrl.value&&unload===Boolean(comfyUnload.checked);
  const alreadySaved=()=>connectionUrl.value===savedConnectionUrl&&Boolean(comfyUnload.checked)===savedComfyUnload;
  connectionSave=connectionSave.then(async()=>{
   if(!current())return alreadySaved();
   const url=input.trim();
   if(url===savedConnectionUrl&&unload===savedComfyUnload)return true;
   try{
    await pending;
    if(!current())return alreadySaved();
    connectionReport.textContent='';
    const result=await api('/api/comfy/connection',{url,unload_after_generation:unload});
    const changedUrl=savedConnectionUrl!==result.url;
    savedConnectionUrl=result.url;
    savedComfyUnload=Boolean(result.unload_after_generation);
    if(input===connectionUrl.value)connectionUrl.value=result.url;
    if(unload===Boolean(comfyUnload.checked))comfyUnload.checked=savedComfyUnload;
    if(changedUrl&&data.url!==result.url)state.textContent='現在の接続先は未確認です。';
    return true;
   }catch(e){
    if(input===connectionUrl.value)connectionReport.textContent='保存できません：'+e.message;
    return false;
   }
  });
  return connectionSave;
 }
 function field(parent,label,input){const row=document.createElement('label');row.className='modelSettingField';row.append(document.createTextNode(label),input);parent.append(row);return input;}
 function select(values,current){const input=document.createElement('select');input.className='select';for(const v of new Set([current,...values])){const o=document.createElement('option');o.value=v;o.textContent=v+(values.includes(v)?'':'（未確認）');input.append(o);}input.value=current;return input;}
 window.imageModelUsesOutline=id=>data.models.find(m=>m.id===id)?.backend==='qwen21';
 window.imageModelSupportsStrength=id=>Boolean(data.models.find(m=>m.id===id)?.capabilities.edit_strength);
 window.imageModelUsesBoxes=id=>data.models.find(m=>m.id===id)?.backend==='flux3';
 function menus(){for(const [id,cap] of [['generationModel','generate'],['editModel','edit']]){const menu=el(id),current=menu.value;menu.replaceChildren();for(const m of data.models.filter(m=>m.capabilities[cap])){const o=document.createElement('option');o.value=m.id;o.textContent=m.label;menu.append(o);}menu.value=data.models.some(m=>m.id===current&&m.capabilities[cap])?current:'qwen21_turbo';}syncModelControls();}
 function payload(model,group,values){const body={id:model.id,files:model.files,sampling:model.sampling};if(model.edit_sampling)body.edit_sampling=model.edit_sampling;body[group]=values;return body;}
 function generationModelId(preferred){const models=data.models.filter(model=>model.capabilities.generate);return models.find(model=>model.id===preferred)?.id||models.find(model=>model.id==='qwen21_turbo')?.id||models[0]?.id||preferred;}
 function currentModel(){if(view==='edit')return el('editModel').value;const themeModel=view==='explore'?window.exploreParameterModel?.():view==='inspire'?window.inspireParameterModel?.():null;return themeModel||generationModelId(displayModelBeforeTheme??el('generationModel').value);}
 const statuses=new Map(),failures=new Map();let pending=Promise.resolve();
 function enqueue(model,mode,values,key,note,reset=false){
  const task=pending.then(async()=>{
   try{const result=await api('/api/model-settings',{id:model.id,parameter_mode:mode,...(reset?{reset:true}:{parameters:values})});
    data.models=data.models.map(m=>m.id===model.id?result.model:m);failures.delete(key);statuses.delete(key);note.textContent='';
    if(reset){drafts.delete(key);renderParameters();}
   }catch(e){failures.set(key,e.message);statuses.set(key,'保存できません：'+e.message);note.textContent='保存できません：'+e.message;}
  });pending=task;return task;
 }
 window.flushParameterSaves=async()=>{const active=document.activeElement;if(active?.matches('#modelParameters [data-parameter]'))active.dispatchEvent(new Event('change'));await pending;const failure=failures.get(currentModel()+':'+view+':modifiers')||failures.get(currentModel()+':'+view)||failures.get(currentModel()+':files')||failures.get(currentModel()+':upsamplers');if(failure)throw Error('パラメータを保存できていません：'+failure);};
 const modifierDrafts=new Map();
 const modifierModal=document.createElement('div');modifierModal.className='modalBackdrop';
 const modifierBox=document.createElement('div');modifierBox.className='modal studioModifierDialog';modifierBox.setAttribute('role','dialog');modifierBox.setAttribute('aria-modal','true');modifierBox.setAttribute('aria-label','キーワード');
 modifierModal.append(modifierBox);document.body.append(modifierModal);
 let modifierOpener=null,modifierContext=null;
 function closeModifiers(){modifierModal.classList.remove('open');modifierOpener?.focus();}
 modifierModal.addEventListener('click',e=>{if(e.target===modifierModal)closeModifiers();});
 modifierModal.addEventListener('keydown',e=>{if(e.key==='Escape'){closeModifiers();return;}if(e.key==='Tab'){const items=[...modifierBox.querySelectorAll('button,input,textarea,select')].filter(n=>!n.disabled);const first=items[0],last=items.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}});
 function modifierSupportsLora(model){return ['sdxl','anima'].includes(model.backend);}
 function modifierLabel(model){return modifierSupportsLora(model)?'LoRA・キーワード':'キーワード';}
 function modifierDefaults(mode){return {keywords:'',negative_prompt:'',loras:[]};}
 function modifierValue(model,mode){const key=model.id+':'+mode;if(!modifierDrafts.has(key)){const value=structuredClone(model.mode_modifiers?.[mode]||modifierDefaults(mode));modifierDrafts.set(key,value);}return modifierDrafts.get(key);}
 function renderModifierButton(model){
  const mode=view,value=modifierValue(model,mode);
  const b=button(modifierLabel(model),()=>{modifierOpener=b;openModifiers(model,mode,value);});b.style.width='100%';b.style.marginBottom='14px';modifierPanel.append(b);const brief=document.createElement('div');brief.className='studioModifierSummary';const update=()=>{brief.textContent=!modifierSupportsLora(model)?([value.keywords?'固定キーワードあり':'',value.negative_prompt?'ネガティブあり':''].filter(Boolean).join(' ／ ')||'未設定'):(value.loras||[]).filter(item=>item.enabled).length+'件有効'+(value.keywords?' ／ 固定キーワードあり':'')+(value.negative_prompt?' ／ ネガティブあり':'');};update();b.addEventListener('click',()=>{modifierBox.oninput=update;modifierBox.onchange=update;});modifierPanel.append(brief);
 }
 function openModifiers(model,mode,value){modifierContext=model.id+':'+mode;
  const failureKey=model.id+':'+mode+':modifiers';
  modifierBox.replaceChildren();modifierBox.setAttribute('aria-label',modifierLabel(model));
  const title=document.createElement('div');title.className='modalTitle';title.textContent=modifierLabel(model);modifierBox.append(title);
  const scope=document.createElement('p');scope.className='studioModifierSummary';scope.textContent=model.label+' / '+({chat:'チャット',edit:'編集',explore:'探索',inspire:'ひらめき'}[mode]||mode)+' / 自動保存';modifierBox.append(scope);
  const fields=document.createElement('div');fields.className='studioModifierFields';modifierBox.append(fields);
  const hint=document.createElement('p');hint.className='sub';hint.textContent=model.backend==='user_workflow'?'このモデル・モード専用。変更は自動保存されます。固定キーワード・ネガティブプロンプトはLLMに渡さず画像モデルへ直接追加します。既定のネガティブがある場合は残します。':model.label+' ／ このモデル・モード専用。変更は自動保存されます。キーワード・ネガティブプロンプトはLLMに渡さず、プロンプト拡張後に画像モデルへ直接追加します。既定のネガティブがある場合は残します。';fields.before(hint);
  const note=document.createElement('p');note.className='sub';note.setAttribute('role','status');note.textContent=failures.get(failureKey)||'';
  function save(){const brief=modifierPanel.querySelector('.studioModifierSummary');if(brief)brief.textContent=!modifierSupportsLora(model)?([value.keywords?'固定キーワードあり':'',value.negative_prompt?'ネガティブあり':''].filter(Boolean).join(' ／ ')||'未設定'):(value.loras||[]).filter(item=>item.enabled).length+'件有効'+(value.keywords?' ／ 固定キーワードあり':'')+(value.negative_prompt?' ／ ネガティブあり':'');const snapshot=structuredClone(value);note.textContent='保存中…';pending=pending.then(async()=>{try{const result=await api('/api/model-settings',{id:model.id,parameter_mode:mode,modifiers:snapshot});data.models=data.models.map(m=>m.id===model.id?result.model:m);failures.delete(failureKey);note.textContent='保存しました';}catch(e){failures.set(failureKey,e.message);note.textContent='保存できません：'+e.message;}});}
  const common=document.createElement('textarea');common.rows=3;common.maxLength=10000;common.value=value.keywords;common.placeholder='例：soft lighting, detailed texture';field(fields,'固定キーワード',common);common.oninput=()=>{value.keywords=common.value;save();};
  if(['sdxl','anima','qwen21'].includes(model.backend)||(model.backend==='user_workflow'&&model.bindings?.negative_prompt)){
   const negative=document.createElement('textarea');negative.rows=3;negative.maxLength=10000;negative.value=value.negative_prompt||'';negative.placeholder='例：blurry, unwanted text';
   field(fields,'ネガティブプロンプト',negative);negative.oninput=()=>{value.negative_prompt=negative.value;save();};
   const negativeHint=document.createElement('p');negativeHint.className='sub';
   const group=mode==='edit'&&model.edit_sampling?'edit_sampling':'sampling';
   const sampling={...model[group],...(model.mode_parameters?.[mode]||{}),...(drafts.get(model.id+':'+mode)||{})};
   negativeHint.textContent=Number(sampling.cfg)===1?'現在はCFG 1のため、通常ネガティブは効きません。Turbo・蒸留モデルのCFG変更は推奨設定を確認してください。':'';negativeHint.hidden=!negativeHint.textContent;
   modifierBox.append(negativeHint);
  }else{
   const unsupported=document.createElement('p');unsupported.className='sub';unsupported.textContent=model.backend==='user_workflow'?'ネガティブプロンプトは、設定画面で入力先を指定すると使用できます。':'このモデルの現行ワークフローは通常のネガティブプロンプトに対応していません。';modifierBox.append(unsupported);
  }
  if(modifierSupportsLora(model)){
   const help=document.createElement('p');help.className='sub';help.textContent='選択中のモデルに対応したLoRAを指定してください。';modifierBox.append(help);
   const rows=document.createElement('div');modifierBox.append(rows);
   function drawRows(){rows.replaceChildren();for(const [i,item] of value.loras.entries()){
    const row=document.createElement('section');row.className='modelSettingsCard studioLoraRow';row.style.margin='12px 0';rows.append(row);
    const controls=document.createElement('div');controls.style.cssText='display:flex;align-items:center;gap:12px;margin-bottom:10px';row.append(controls);const loraTitle=document.createElement('strong');loraTitle.textContent='LoRA '+(i+1);loraTitle.style.cssText='font-size:13px;white-space:nowrap;flex-shrink:0';controls.append(loraTitle);
    const remove=button('',()=>{value.loras.splice(i,1);save();drawRows();});const removeIcon=document.createElementNS('http://www.w3.org/2000/svg','svg');removeIcon.setAttribute('viewBox','0 0 24 24');removeIcon.setAttribute('width','18');removeIcon.setAttribute('height','18');removeIcon.setAttribute('fill','none');removeIcon.setAttribute('stroke','currentColor');removeIcon.setAttribute('stroke-width','1.7');removeIcon.setAttribute('stroke-linecap','round');removeIcon.setAttribute('aria-hidden','true');const removePath=document.createElementNS(removeIcon.namespaceURI,'path');removePath.setAttribute('d','M6 6l12 12 M18 6L6 18');removeIcon.append(removePath);remove.append(removeIcon);remove.setAttribute('aria-label','LoRA '+(i+1)+' を削除');remove.title='このLoRAを削除';remove.classList.add('danger');remove.style.cssText='display:inline-flex;align-items:center;justify-content:center;width:30px;height:30px;flex:0 0 30px;border-radius:6px;font-size:22px;line-height:1;padding:0;margin:0';controls.append(remove);
    const on=document.createElement('input');on.type='checkbox';on.checked=item.enabled;on.style.cssText='width:auto;margin:0';const onLabel=document.createElement('label');onLabel.style.cssText='display:flex;align-items:center;gap:6px';onLabel.append(on,document.createTextNode('有効'));controls.append(onLabel,remove);onLabel.style.whiteSpace='nowrap';on.onchange=()=>{item.enabled=on.checked;save();};
    const name=select(data.loras||[],item.name);name.setAttribute('aria-label','LoRA '+(i+1));field(row,'',name);name.onchange=()=>{item.name=name.value;save();};
    const strength=document.createElement('input');strength.type='range';strength.min=-2;strength.max=2;strength.step=0.05;strength.value=item.strength;strength.style.cssText='width:150px;max-width:100%;min-width:0;flex:0 1 150px';strength.setAttribute('aria-label','LoRA '+(i+1)+' の強度');
    const strengthValue=document.createElement('output');strengthValue.textContent=Number(item.strength).toFixed(2);strengthValue.style.cssText='min-width:44px;text-align:right;font-variant-numeric:tabular-nums';
    const strengthRow=document.createElement('label');strengthRow.style.cssText='display:flex;align-items:center;gap:8px;flex:0 1 auto;min-width:0;white-space:nowrap;font-size:12px;margin-right:auto';strengthRow.append(document.createTextNode('強度'),strength,strengthValue);controls.insertBefore(strengthRow,remove);
    strength.oninput=()=>{item.strength=Number(strength.value);strengthValue.textContent=item.strength.toFixed(2);save();};
    const words=document.createElement('textarea');words.rows=2;words.maxLength=10000;words.value=item.keywords;field(row,'追加キーワード／トリガーワード',words);words.oninput=()=>{item.keywords=words.value;save();};
   }}
   drawRows();
   const chooser=document.createElement('select');chooser.className='select';
   function fillChooser(){chooser.replaceChildren();const empty=document.createElement('option');empty.value='';empty.textContent='追加するLoRAを選択';chooser.append(empty);for(const name of data.loras||[]){const option=document.createElement('option');option.value=option.textContent=name;chooser.append(option);}}
   fillChooser();const addField=document.createElement('div');addField.className='modelSettingField';const addLabel=document.createElement('label');addLabel.textContent='LoRAを追加';chooser.id='studioLoraChooser';addLabel.htmlFor=chooser.id;const addRow=document.createElement('div');addRow.style.cssText='display:flex;align-items:center;gap:8px';chooser.style.cssText='flex:1;min-width:0';addRow.append(chooser);addField.append(addLabel,addRow);modifierBox.append(addField);
   const addLora=button('追加',()=>{if(!chooser.value){note.textContent='LoRAを選択してください。';return;}if(value.loras.length>=16){note.textContent='LoRAは16個までです。';return;}value.loras.push({name:chooser.value,enabled:true,strength:1,keywords:''});save();drawRows();});const plusIcon=document.createElementNS('http://www.w3.org/2000/svg','svg');plusIcon.setAttribute('viewBox','0 0 24 24');plusIcon.setAttribute('width','16');plusIcon.setAttribute('height','16');plusIcon.setAttribute('fill','none');plusIcon.setAttribute('stroke','currentColor');plusIcon.setAttribute('stroke-width','1.7');plusIcon.setAttribute('stroke-linecap','round');plusIcon.setAttribute('aria-hidden','true');const plusPath=document.createElementNS(plusIcon.namespaceURI,'path');plusPath.setAttribute('d','M12 5v14 M5 12h14');plusIcon.append(plusPath);addLora.className='primarySmall';addLora.prepend(plusIcon);addLora.style.cssText='display:inline-flex;align-items:center;gap:5px;flex-shrink:0;white-space:nowrap';addRow.append(addLora);
   modifierBox.append(button('LoRA一覧を更新',async()=>{note.textContent='取得中…';try{const result=await api('/api/model-settings');if(!result.connected)throw Error(result.error||'ComfyUIに接続できません。');data.loras=result.loras||[];fillChooser();drawRows();note.textContent=data.loras.length?'一覧を更新しました。':'LoRAがありません。ComfyUIのlorasフォルダーに配置してください。';}catch(e){note.textContent=e.message;}}));
  }
  const actions=document.createElement('div');actions.className='modalActions';actions.append(button('閉じる',closeModifiers));modifierBox.append(note,actions);
  modifierModal.classList.add('open');(fields.querySelector('textarea')||common).focus();
 }

 function renderParameters(){const model=data.models.find(m=>m.id===currentModel());if(modifierContext!==model?.id+':'+view)modifierModal.classList.remove('open');syncSizeControls(model);const qwen=model?.backend==='qwen21';referenceHint.hidden=!model||qwen||!['chat','explore','inspire'].includes(view);modifierPanel.classList.toggle('studioNoCharacterReference',!referenceHint.hidden);el('characterGroup').classList.toggle('hidden',!qwen||!['explore','inspire'].includes(view));el('imageReferenceGroup').hidden=!qwen||!['chat','edit'].includes(view);if(modifierModal.classList.contains('open'))modifierOpener=null;panel.replaceChildren();modifierPanel.replaceChildren();panel.hidden=!['chat','edit','explore','inspire'].includes(view);modifierPanel.hidden=panel.hidden||!model;if(panel.hidden)return;
  if(!model){panel.textContent=data.models.length?'このテーマの画像モデルが見つかりません。モデル設定を確認してください。':'パラメータを読み込んでいます…';return;}const customWorkflow=model.backend==='user_workflow';if(customWorkflow){const note=document.createElement('p');note.className='sub';note.textContent='新規生成専用。Steps・CFG・モデルファイルは登録JSONの値を使用します。サイズ・seedも入力先を指定した場合のみ変更します。未指定のseedでは同じ結果になることがあります。';panel.append(note);if(!model.bindings?.seed){renderModifierButton(model);return;}}
  renderModifierButton(model);if(modifierModal.classList.contains('open'))modifierOpener=modifierPanel.querySelector('button');
  const mode=view,group=mode==='edit'&&model.edit_sampling?'edit_sampling':'sampling',key=model.id+':'+mode;
  const values=drafts.get(key)||{...model[group],...(model.mode_parameters?.[mode]||{})};drafts.set(key,values);
  const heading=document.createElement('div');heading.className='label';heading.textContent=mode==='edit'?'編集パラメータ':'生成パラメータ';panel.append(heading);
  const help=document.createElement('details');help.className='studioHelp';const summary=document.createElement('summary');summary.title='このモデル・モード専用。変更は自動保存されます。';summary.setAttribute('aria-label','パラメータの説明');const infoIcon=document.createElementNS('http://www.w3.org/2000/svg','svg');infoIcon.setAttribute('viewBox','0 0 24 24');infoIcon.setAttribute('fill','none');infoIcon.setAttribute('stroke','currentColor');infoIcon.setAttribute('stroke-width','1.7');infoIcon.setAttribute('stroke-linecap','round');infoIcon.setAttribute('aria-hidden','true');infoIcon.classList.add('studioIcon');const infoPath=document.createElementNS(infoIcon.namespaceURI,'path');infoPath.setAttribute('d','M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 11v6 M12 7h.01');infoIcon.append(infoPath);summary.append(infoIcon);const description=document.createElement('div');description.className='studioHelpContent';description.textContent=summary.title;help.append(summary,description);heading.classList.add('studioHelpLabel');heading.append(help);if(mode==='edit'&&!customWorkflow&&(model.backend==='z_image'||model.capabilities.character_reference===false)){const hint=document.createElement('div');hint.className='sub';hint.textContent=model.backend==='flux3'?'全体img2img・矩形1つによる変更位置の指定に対応しています。':'全体img2img・通常のマスク編集に対応しています。';modifierPanel.append(hint);}
  if(qwen&&mode==='edit'){const hint=document.createElement('div');hint.className='sub';hint.textContent='全体img2img・マスクによる変更位置の指定に対応しています。';modifierPanel.append(hint);}
  const inputs={},note=document.createElement('div');note.className='sub';note.setAttribute('role','status');note.textContent=statuses.get(key)||'';
  const schedule=()=>{enqueue(model,mode,{...values},key,note);};
  const seedMode=document.createElement('select');
  seedMode.className='select';
  for(const [value,label] of [['auto','自動（毎回ランダム）'],['fixed','固定値']]){
   const option=document.createElement('option');option.value=value;option.textContent=label;seedMode.append(option);
  }
  seedMode.value=values.seed==null?'auto':'fixed';
  field(panel,'Seedの設定',seedMode);
  const seedInput=document.createElement('input');
  seedInput.type='number';
  seedInput.min=0;
  seedInput.max=Number.MAX_SAFE_INTEGER;
  seedInput.step=1;
  seedInput.value=values.seed??0;
  seedInput.disabled=seedMode.value==='auto';
  seedInput.dataset.parameter='seed';
  field(panel,'固定Seed',seedInput);
  function saveSeed(){
   const raw=String(seedInput.value).trim();
   values.seed=seedMode.value==='auto'?null:(raw===''?-1:Number(raw));
   schedule();
  }
  seedMode.addEventListener('change',()=>{
   seedInput.disabled=seedMode.value==='auto';
   if(!seedInput.disabled&&String(seedInput.value).trim()==='')seedInput.value=0;
   saveSeed();
  });
  seedInput.addEventListener('change',saveSeed);
  let stepsHint=null;
  for(const [k,v] of Object.entries(values)){if(k==='seed')continue;let input;if(k==='steps'||k==='cfg'){input=document.createElement('input');input.type='number';input.min=k==='steps'?1:0;input.max=k==='steps'?200:30;input.step=k==='steps'?1:0.1;input.value=v;}else if(k==='sigmas'){input=document.createElement('textarea');input.rows=4;input.value=v;}else input=select((k==='sampler_name'?(group==='edit_sampling'?data.edit_samplers:data.samplers):data.schedulers)||[],v);
   input.dataset.parameter=k;inputs[k]=field(panel,labels[k],input);
   const read=()=>{values[k]=k==='steps'||k==='cfg'?(input.value.trim()===''?null:Number(input.value)):input.value;if(stepsHint)stepsHint.textContent='編集ステップ数：'+(String(values.sigmas).split(',').length-1)+'（Sigmasの個数−1、末尾0）';};
   input.addEventListener('input',read);input.addEventListener('change',()=>{read();schedule();});
  }
  if(group==='edit_sampling'){stepsHint=document.createElement('div');stepsHint.className='sub';stepsHint.textContent='編集ステップ数：'+(String(values.sigmas).split(',').length-1)+'（Sigmasの個数−1、末尾0）';panel.append(stepsHint);}
  const reset=button('パラメータを標準に戻す',()=>enqueue(model,mode,null,key,note,true));panel.append(reset,note);
 }
 window.characterForGeneration=()=>data.models.find(m=>m.id===currentModel())?.backend==='qwen21'?selectedCharacterId:'';
 function renderSettings(){
  imageModels.grid.replaceChildren();
  videoModels.grid.replaceChildren();
  videoModels.section.hidden=!data.video_models;
  if(data.video_models)videoModels.grid.append(videoModelCard());
  for(const model of data.models){const section=document.createElement('section');section.className='modelSettingsCard';const heading=document.createElement('h3');heading.textContent=model.label;const report=document.createElement('p');report.className='sub';report.style.whiteSpace='pre-wrap';report.textContent=model.check?(model.check.ready?'ファイル・必要ノード確認済み':model.check.errors.join('\n')):'未確認';section.append(heading,report);
   if(model.backend==='user_workflow'){renderWorkflowCard(model,section,report);imageModels.grid.append(section);continue;}
   const inputs={};for(const [k,v] of Object.entries(model.files)){const input=select(data.files?.[k]||[],v);input.disabled=!data.connected;inputs[k]=field(section,labels[k],input);}
   if(model.upsamplers)renderUpsamplers(model,section);
   let savedFiles={...model.files};
   for(const input of Object.values(inputs))input.addEventListener('change',()=>{
    const files=Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value]));report.textContent='確認・保存中…';
    pending=pending.then(async()=>{try{const current=data.models.find(m=>m.id===model.id);const r=await api('/api/model-settings',payload(current,'files',files));data.models=data.models.map(m=>m.id===model.id?r.model:m);savedFiles={...r.model.files};failures.delete(model.id+':files');report.textContent='';}catch(e){failures.set(model.id+':files',e.message);report.textContent='保存できません：'+e.message;}});
   });
   const test=trialButton(model,report,model.backend==='sdxl'?1024:512,'画像モデル設定の動作確認',()=>{
    if(Object.entries(inputs).some(([key,input])=>input.value!==savedFiles[key])||failures.has(model.id+':files')){
     throw Error('ファイル設定の保存に失敗しています。選択を変更して再試行してください。');
    }
   });
   const reset=button('ファイル設定を標準に戻す',async()=>{reset.disabled=true;try{await pending;const r=await api('/api/model-settings',{id:model.id,reset_group:'files'});failures.delete(model.id+':files');failures.delete(model.id+':upsamplers');data.models=data.models.map(m=>m.id===model.id?r.model:m);renderSettings();}catch(e){report.textContent=e.message;reset.disabled=false;}});section.append(reset,test);if(model.custom)section.append(removeButton('追加モデルを削除',async()=>{if(!await appConfirm(model.label+' の登録を削除しますか？ モデルファイルや生成画像は削除しません。'))return;try{await pending;await api('/api/model-settings',{action:'remove_custom',id:model.id});await load();}catch(e){report.textContent=e.message;}}));imageModels.grid.append(section);
  }renderModelRegistration();}
 function videoModelCard(){
  const section=document.createElement('section');section.className='modelSettingsCard';section.id='videoModelSettingsCard';
  const heading=document.createElement('h3');heading.textContent='MiniMax H3';section.append(heading);
  const report=document.createElement('p');report.className='sub';report.setAttribute('role','status');section.append(report);
  const inputs=[];
  for(const [label,fields] of [
   ['I2V・FL2V・Add Guide',[['fl2v_model','FL2VA 本体'],['fl2v_4step','FL2V Turbo 4 Steps'],['fl2v_8step','FL2V Turbo 8 Steps']]],
   ['R2V',[['ref2v_model','Ref2VA 本体'],['ref2v_4step','Ref2V Turbo 4 Steps'],['ref2v_8step','Ref2V Turbo 8 Steps']]],
   ['共通',[['encoder','テキストエンコーダー'],['video_vae','映像VAE'],['audio_vae','音声VAE']]],
  ]){
   const title=document.createElement('h4');title.textContent=label;section.append(title);
   for(const [key,fieldLabel] of fields){
    const config=data.video_models.fields[key];
    const input=select(config.choices,config.value);input.disabled=!data.connected;
    inputs.push(input);field(section,fieldLabel,input);
    input.onchange=async()=>{
     inputs.forEach(el=>el.disabled=true);report.textContent='確認・保存中…';
     try{
      const result=await api('/api/model-settings',{action:'save_video_model',key,filename:input.value});
      data.video_models=result.video_models;
      const updated=videoModelCard();section.replaceWith(updated);updated.querySelector('[role=status]').textContent='保存しました。';
     }catch(error){input.value=config.value;report.textContent='保存できません：'+error.message;}
     finally{inputs.forEach(el=>el.disabled=!data.connected);}
    };
   }
  }
  const checks=document.createElement('details'),summary=document.createElement('summary');
  summary.textContent='ファイル・必要ノードの確認';checks.append(summary);
  const rows=Object.entries(data.video_models.checks);
  if(!rows.length){const note=document.createElement('p');note.textContent='ComfyUI接続後に確認できます。';checks.append(note);}
  for(const [mode,variants] of rows){
   const row=document.createElement('p');row.className='sub';row.style.whiteSpace='pre-wrap';
   row.textContent=({i2v:'I2V・FL2V',reference:'R2V',guide:'Add Guide'})[mode]+'\n'+Object.entries(variants).map(([variant,check])=>{
    const label=({off:'Turbo不使用','4step':'Turbo 4 Steps','8step':'Turbo 8 Steps'})[variant];
    const missing=[...check.missing_nodes,...check.missing_files];
    return label+'：'+(check.ready?'準備完了':missing.join('、'));
   }).join('\n');checks.append(row);
  }
  section.append(checks);
  return section;
 }
 function renderUpsamplers(model,section){
  const hint=document.createElement('p');hint.className='sub';hint.textContent='プロンプト拡張モデル。新規生成の設定はチャット・探索・ひらめきに適用します。選択すると自動保存されます。';section.append(hint);
  const inputs={},note=document.createElement('p');note.className='sub';note.setAttribute('role','status');
  for(const [mode,label] of [['generate','新規生成用アップサンプラー'],['edit','編集用アップサンプラー']]){
   const current=model.upsamplers[mode]||'';
   const candidates=(data.files?.text_encoder||[]).filter(name=>(model.backend==='flux3'?/flux3_prompt_upsampler/i.test(name):new RegExp('qwen_image_2\\.1_pe_'+(mode==='edit'?'i2i':'t2i'),'i').test(name))&&name.endsWith('.safetensors'));
   const input=select(candidates,current);input.options[0].textContent=current?input.options[0].textContent:'使用しない';
   if(current){const none=document.createElement('option');none.value='';none.textContent='使用しない';input.prepend(none);input.value=current;}
   inputs[mode]=field(section,label,input);
   input.onchange=()=>{
    const ups=Object.fromEntries(Object.entries(inputs).map(([key,el])=>[key,el.value]));
    note.textContent='保存中…';
    pending=pending.then(async()=>{try{const result=await api('/api/model-settings',{id:model.id,upsamplers:ups});data.models=data.models.map(m=>m.id===model.id?result.model:m);failures.delete(model.id+':upsamplers');note.textContent='';}catch(e){failures.set(model.id+':upsamplers',e.message);note.textContent='保存できません：'+e.message;}});
   };
  }
  section.append(note);
 }
 function renderModelRegistration(){
  const box=document.createElement('section');box.className='modelSettingsCard';
  const heading=document.createElement('h3');heading.textContent='モデルを新規登録';
  const reuse=document.createElement('p');reuse.className='sub';
  reuse.textContent='対応済みモデルのワークフロー：同じ構造の派生モデルや量子化版を追加するときに選びます。ワークフローと標準パラメータを引き継ぎます。SDXLは一体型チェックポイント1個、それ以外はモデル本体・テキストエンコーダー・VAEを指定します。';
  const custom=document.createElement('p');custom.className='sub';
  custom.textContent='ワークフローを新規登録：ComfyUIで動作確認したAPI形式JSONを取り込みます。新規生成専用です。プロンプトの入力先と画像出力を選び、必要ならseed・幅・高さを指定します。未指定の項目やモデルファイル、Steps・CFGはJSONの設定を使います。';
  box.append(heading,reuse,custom);
  const bases=data.models.filter(model=>!model.custom);
  const workflow=document.createElement('select');workflow.className='select';
  for(const [value,label] of [['','ワークフローを選択してください'],...bases.map(model=>[model.id,model.label]),['__new_workflow__','ワークフローを新規登録（API形式JSON）']]){
   const option=document.createElement('option');
   option.value=value;
   option.textContent=label;
   workflow.append(option);
  }
  field(box,'ワークフロー選択',workflow);
  const details=document.createElement('div');
  box.append(details);
  workflow.onchange=()=>{
   details.replaceChildren();
   if(workflow.value==='__new_workflow__'){
    renderAddWorkflow(details);
   }else{
    const base=bases.find(model=>model.id===workflow.value);
    if(base)renderAddModel(details,base);
   }
  };
  imageModels.grid.append(box);
 }
 function renderAddModel(box,base){
  const name=document.createElement('input');name.maxLength=80;name.placeholder='例：追加モデル';field(box,'表示名',name);
  const inputs={};
  for(const [key,value] of Object.entries(base.files)){
   inputs[key]=field(box,labels[key],select(data.files?.[key]||[],value));
  }
  const note=document.createElement('p');note.className='sub';note.setAttribute('role','status');
  const add=button('モデルを登録',async()=>{add.disabled=true;note.textContent='ファイル・必要ノードを確認しています…';try{await pending;await api('/api/model-settings',{action:'add_custom',base_id:base.id,label:name.value,files:Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value]))});await load();state.textContent='モデルを追加しました。各モードのモデル選択で使用できます。';}catch(e){note.textContent=e.message;}finally{add.disabled=!data.connected;}});add.disabled=!data.connected;box.append(add,note);
 }
 function trialButton(model,report,size,instruction,checkFiles){
  const test=button('新規生成を1枚試す',async()=>{
   test.disabled=true;
   let trialProgressTimer;
   try{
    await pending;
    checkFiles?.();
    if(progressTimer!==null)throw Error('実行中の処理が完了してからお試しください。');
    startProgress('お試し生成中…',model.label+' ｜ 1枚');
    trialProgressTimer=progressTimer;
    const prompt='A red ceramic teapot on a wooden table, soft daylight'+
     (checkFiles?', detailed photograph.':'.');
    const result=await api('/api/generate-from-prompt',{
     model:model.id,prompt,width:size,height:size,user_instruction:instruction
    });
    if(!result.image)throw Error('画像が返りませんでした。');
    addImages([result.image]);
    report.textContent='新規生成に成功しました。';
   }catch(e){
    report.textContent=e.message;
   }finally{
    if(trialProgressTimer!==undefined&&progressTimer===trialProgressTimer)stopProgress();
    test.disabled=!data.connected;
   }
  });
  test.disabled=!data.connected;
  return test;
 }
 function renderWorkflowCard(model,section,report){
  const hint=document.createElement('p');hint.className='sub';hint.textContent='新規生成専用 ／ JSON内のモデル・パラメータを使用。変更する場合はJSONを修正して再登録してください。';section.append(hint);
  for(const [name,target] of Object.entries(model.bindings)){const line=document.createElement('div');line.className='sub';line.textContent=({prompt:'プロンプト',negative_prompt:'ネガティブプロンプト',seed:'seed（自動／固定を選択可）',width:'幅',height:'高さ'}[name])+': '+target.join(' / ');section.append(line);}
  const negativeInput=document.createElement('select');negativeInput.className='select';negativeInput.add(new Option('未指定：JSONの値を使用',''));
  for(const [id,node] of Object.entries(model.graph))for(const [name,value] of Object.entries(node.inputs))if(typeof value==='string')negativeInput.add(new Option((node._meta?.title||node.class_type)+' ['+id+'] / '+name+' = '+value.slice(0,70),JSON.stringify([id,name])));
  negativeInput.value=model.bindings.negative_prompt?JSON.stringify(model.bindings.negative_prompt):'';field(section,'ネガティブプロンプト入力先',negativeInput);
  negativeInput.onchange=async()=>{negativeInput.disabled=true;try{await pending;const bindings={...model.bindings};if(negativeInput.value)bindings.negative_prompt=JSON.parse(negativeInput.value);else delete bindings.negative_prompt;await api('/api/model-settings',{action:'update_workflow_bindings',id:model.id,bindings});await load();}catch(error){negativeInput.value=model.bindings.negative_prompt?JSON.stringify(model.bindings.negative_prompt):'';report.textContent=error.message;}finally{negativeInput.disabled=false;}};
  const test=trialButton(model,report,1024,'ワークフロー動作確認');
  const remove=removeButton('追加モデルを削除',async()=>{if(!await appConfirm(model.label+' の登録を削除しますか？'))return;try{await pending;await api('/api/model-settings',{action:'remove_custom',id:model.id});await load();}catch(e){report.textContent=e.message;}});section.append(test,remove);
 }
 function renderAddWorkflow(box){
  const name=document.createElement('input');name.maxLength=80;field(box,'表示名',name);
  const file=document.createElement('input');file.type='file';file.accept='.json,application/json';field(box,'API形式JSON',file);
  const mappings=document.createElement('div'),note=document.createElement('p');note.className='sub';note.setAttribute('role','status');box.append(mappings,note);let graph=null,inputs={},output=null;
  const add=button('モデルを登録',async()=>{add.disabled=true;try{await pending;const bindings={};for(const [key,input] of Object.entries(inputs))if(input.value)bindings[key]=JSON.parse(input.value);await api('/api/model-settings',{action:'add_workflow',label:name.value,graph,bindings,output_node:output.value});await load();state.textContent='登録しました。新規生成を1枚試して確認してください。';}catch(e){note.textContent=e.message;}finally{add.disabled=!graph||!data.connected;}});add.disabled=true;box.append(add);
  file.onchange=async()=>{graph=null;inputs={};output=null;mappings.replaceChildren();add.disabled=true;try{const selected=file.files[0];if(!selected)return;if(selected.size>5*1024*1024)throw Error('JSONは5MB以下にしてください。');const parsed=JSON.parse(await selected.text());const entries=Object.entries(parsed);if(!entries.length||entries.some(([id,n])=>!n||typeof n.class_type!=='string'||!n.inputs||typeof n.inputs!=='object')||Array.isArray(parsed))throw Error('API形式JSONを選んでください。通常の画面保存JSONは使えません。');graph=parsed;if(!name.value)name.value=selected.name.replace(/\.json$/i,'');
   for(const [key,label] of [['prompt','プロンプト入力先（必須）'],['negative_prompt','ネガティブプロンプト入力先（任意）'],['seed','seed入力先（任意）'],['width','幅の入力先（任意）'],['height','高さの入力先（任意）']]){
    const input=document.createElement('select');input.className='select';const empty=document.createElement('option');empty.value='';empty.textContent=key==='prompt'?'入力先を選択してください':'未指定：JSONの値を使用';input.append(empty);
    const candidates=[];for(const [id,node] of entries)for(const [fieldName,value] of Object.entries(node.inputs))if((['prompt','negative_prompt'].includes(key)&&typeof value==='string')||(!['prompt','negative_prompt'].includes(key)&&Number.isSafeInteger(value))){candidates.push({id,node,fieldName,value});}
    candidates.sort((a,b)=>Number(b.fieldName===(key==='prompt'?'text':key))-Number(a.fieldName===(key==='prompt'?'text':key)));
    for(const c of candidates){const o=document.createElement('option');o.value=JSON.stringify([c.id,c.fieldName]);o.textContent=(c.node._meta?.title||c.node.class_type)+' ['+c.id+'] / '+c.fieldName+' = '+String(c.value).slice(0,70);input.append(o);}inputs[key]=field(mappings,label,input);
   }
   output=document.createElement('select');output.className='select';for(const [id,node] of entries)if(['SaveImage','PreviewImage'].includes(node.class_type)){const o=document.createElement('option');o.value=id;o.textContent=(node._meta?.title||node.class_type)+' ['+id+']';output.append(o);}field(mappings,'取得する画像出力',output);if(!output.options.length)throw Error('SaveImageまたはPreviewImageが必要です。');note.textContent='候補のノード名・現在値を確認して選択してください。配線された項目は候補に表示しません。';add.disabled=!data.connected;
  }catch(e){graph=null;note.textContent=e.message;}};
 }
 function load(){
  if(loading)return loading;
  refresh.disabled=true;
  state.textContent='ComfyUIへ問い合わせています…';
  loading=(async()=>{
   try{
    data=await api('/api/model-settings');
    menus();
    state.textContent=data.connected?'接続できました：'+data.url:'接続できません：'+data.url+' ／ '+data.error;
    if(savedConnectionUrl&&data.url&&data.url!==savedConnectionUrl){
     state.textContent='現在の接続先は未確認です。';
    }
    renderSettings();
    renderParameters();window.dispatchEvent(new Event('model-settings-loaded'));
   }catch(e){
    state.textContent=e.message;
   }finally{
    loading=null;
    refresh.disabled=false;
   }
  })();
  return loading;
 }
 el('settingsTab').onclick=()=>{showView('settings');load();};
 window.addEventListener('app-view-change',e=>{view=e.detail;renderParameters();});
 window.addEventListener('parameter-model-change',renderParameters);
 el('generationModel').addEventListener('change',renderParameters);el('editModel').addEventListener('change',renderParameters);
 api('/api/comfy/connection').then(result=>{
  connectionUrl.value=savedConnectionUrl=result.url;
  comfyUnload.checked=savedComfyUnload=Boolean(result.unload_after_generation);
 }).catch(e=>{
  connectionReport.textContent=e.message;
 }).finally(()=>{connectionUrl.disabled=comfyUnload.disabled=false;});
 api('/api/models').then(d=>{if(!data.models.length){data.models=d.models;menus();renderParameters();window.dispatchEvent(new Event('model-settings-loaded'));}load();}).catch(e=>{state.textContent=e.message;});
})();
