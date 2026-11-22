(()=>{
 const byId=id=>document.getElementById(id),menu=byId('videoProjectSelect'),content=byId('videoProjectContent'),status=byId('videoProjectStatus');
 const video=window.sceneLabVideo,renameProjectButton=byId('videoProjectRename'),deleteProjectButton=byId('videoProjectDelete');
 const board=content.firstElementChild,sceneList=board.querySelector('.videoSceneList');
 const emptyStage=board.children[1],emptyInspector=board.children[2];
 const videoThumbnail=id=>'/video-source?id='+encodeURIComponent(id)+'&first=1';
 const sceneThumbnail=scene=>scene.generation_mode==='guide'?((scene.guides?.[0]?.kind==='image')?scene.guides[0].url:scene.guides?.[0]?.url?scene.guides[0].url+'&thumbnail=1':null):scene.generation_mode==='reference'?(scene.references[0]?.url||(scene.reference_videos?.[0]?.url?scene.reference_videos[0].url+'&thumbnail=1':null)):scene.source_url;
 const modeLabel=value=>({i2v:'I2V',fl2v:'FL2V',reference:'参照生成',guide:'Add Guide'}[value]||value);
 let selectedCutId=null;
 const selectedTakes=new Map();
 let syncPromptDialog=null;
 let project=null,initialized=false,saveTimer=null,saving=null,working=false,promptBusy=false,promptPendingTarget=null;
 const drafts=new Map();
 const node=(tag,text,className)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(className)e.className=className;return e;};
 function button(label,action,cls='secondary'){const b=node('button',label,cls);b.type='button';b.onclick=action;return b;}
 async function api(path,body){const response=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await readApiResponse(response);if(!response.ok)throw new Error(data.error||'作品を保存できませんでした。');return data;}
 function remember(){try{if(project)localStorage.setItem('scenelab_video_project',project.id);}catch{}}
 function draft(key,value){drafts.set(key,value);clearTimeout(saveTimer);status.textContent='未保存の変更があります…';saveTimer=setTimeout(()=>flush().catch(()=>{}),500);}
 async function flush(){
  clearTimeout(saveTimer);if(saving)await saving;if(!drafts.size)return;
  saving=(async()=>{while(drafts.size){const [key,body]=drafts.entries().next().value;status.textContent='作品を保存中…';const result=await api('/api/video-projects/change',body);project=result.project;if(drafts.get(key)===body)drafts.delete(key);}if(menu.selectedOptions[0])menu.selectedOptions[0].textContent=project.title;syncSceneLabels();syncPromptStatus();status.textContent='保存しました。';})();
  try{await saving;}catch(error){status.textContent='保存できませんでした。変更は画面に残っています。 '+error.message;throw error;}finally{saving=null;}
 }
 function patch(cut,key,value){const current=project.cuts.find(item=>item.id===cut.id);if(current)current[key]=value;const existing=drafts.get(cut.id);draft(cut.id,{project_id:project.id,cut_id:cut.id,action:'edit',patch:{...existing?.patch,[key]:value}});}
 async function change(action,extra={}){if(working)throw new Error('保存中です。少し待ってから操作してください。');working=true;content.inert=true;const pid=project.id;try{await flush();if(project.id!==pid)throw new Error('作品が切り替わったため、操作を中止しました。');const result=await api('/api/video-projects/change',{project_id:pid,action,...extra});if(project?.id!==pid)throw Error('別の作品に切り替わったため、表示の更新を中止しました。');project=result.project;if(result.added_cut_id)selectedCutId=result.added_cut_id;working=false;render();status.textContent='保存しました。';return result;}finally{working=false;content.inert=false;}}
 function run(action){return async()=>{try{await action();}catch(error){status.textContent=error.message;}};}
 function field(parent,label,input){const row=node('label',undefined,'videoLabel');row.append(node('span',label),input);parent.append(row);return input;}
 function confirmVideoAction(message,options){return appConfirm(message,{...options,dismissOnBackdrop:true});}
 function dialog(title,dismiss){const modal=node('dialog',undefined,'videoProjectDialog'),head=node('div',undefined,'videoDebugHead');const close=button('閉じる',()=>dismiss?dismiss():modal.close());head.append(node('h2',title),close);modal.append(head);onBackdropClick(modal,()=>{if(!close.disabled)close.click();});const previous=document.activeElement;modal.addEventListener('close',()=>{modal.remove();if(previous?.isConnected)previous.focus({preventScroll:true});},{once:true});document.body.append(modal);modal.showModal();return modal;}
 async function readFile(file){if(file.size>20_000_000)throw new Error('画像ファイルは20MB以下にしてください。');const url=URL.createObjectURL(file);try{const img=new Image();img.src=url;await img.decode();if(!img.naturalWidth||Math.max(img.naturalWidth,img.naturalHeight)>8192)throw new Error('画像は縦横8192px以下にしてください。');const canvas=document.createElement('canvas');canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;canvas.getContext('2d').drawImage(img,0,0);const png=canvas.toDataURL('image/png');if(png.length>26_666_700)throw new Error('PNGに変換すると20MBを超える画像です。');return {source:{image_data:png},url:png};}finally{URL.revokeObjectURL(url);}}
 function fileButton(label,onPick,report){const input=node('input');input.type='file';input.accept='image/png,image/jpeg,image/webp';input.hidden=true;input.onchange=async()=>{const file=input.files[0];if(!file)return;try{const result=await readFile(file);await onPick(result.source,result.url);}catch(error){report.textContent=error.message;}finally{input.value='';}};const wrap=node('span');wrap.append(button(label,()=>input.click()),input);return wrap;}
 async function refreshMenu(){const result=await api('/api/video-projects');menu.replaceChildren(new Option('動画を選択',''));for(const item of result.projects)menu.add(new Option(item.title,item.id));menu.value=project?.id||'';return result.projects;}
 async function load(pid){await flush();project=pid?(await api('/api/video-project?id='+encodeURIComponent(pid))).project:null;drafts.clear();selectedTakes.clear();menu.value=project?.id||'';remember();selectedCutId=null;render();status.textContent=project?'変更は自動保存されます。':'';}
 async function createProject(){
  await flush();const modal=dialog('新しい動画'),report=node('p','','editorHelp'),name=node('input');name.type='text';name.maxLength=100;name.placeholder='例：カフェの午後';field(modal,'プロジェクト名',name);modal.append(report);
  const create=button('動画を作成',async()=>{if(!name.value.trim()){report.textContent='プロジェクト名を入力してください。';name.focus();return;}create.disabled=true;try{const result=await api('/api/video-projects/create',{title:name.value.trim()});project=result.project;selectedCutId=project.cuts[0].id;remember();await refreshMenu();render();modal.close();status.textContent='シーンの素材と動作指示を設定してください。';}catch(error){report.textContent=error.message;create.disabled=false;}},'primarySmall');modal.append(create);name.onkeydown=event=>{if(event.key==='Enter')create.click();};name.focus();
 }
 function renameProject(){
  if(!project)return;
  const pid=project.id,modal=dialog('動画プロジェクト名を変更');
  const name=node('input'),report=node('p','','editorHelp');
  name.type='text';name.maxLength=100;name.value=drafts.get('rename')?.title??project.title;name.required=true;
  report.setAttribute('role','status');
  field(modal,'動画プロジェクト名',name);modal.append(report);
  const queueRename=()=>{
   const title=name.value.trim();
   report.textContent=title?'':'動画プロジェクト名を入力してください。';
   if(title&&project?.id===pid&&(title!==project.title||drafts.has('rename'))){
    draft('rename',{project_id:pid,action:'rename',title});
   }
  };
  name.oninput=event=>{if(!event.isComposing)queueRename();};
  name.oncompositionend=queueRename;
  name.onkeydown=event=>{
   if(event.key==='Enter'&&!event.isComposing){event.preventDefault();if(name.value.trim())modal.close();}
  };
  name.focus();name.select();
 }
 async function preview(){
  await flush();const chosen=project.cuts.map(c=>({cut:c,item:project.video_items[c.adopted_video_id]})).filter(x=>x.item);if(!chosen.length)throw new Error('シーンに動画を採用してから連続プレビューしてください。');
  const modal=dialog(project.title+' — 連続プレビュー'),label=node('p',undefined,'editorHelp'),player=node('video');player.controls=true;player.playsInline=true;player.className='videoProjectPlayer';
  const report=node('p',`${chosen.length} / ${project.cuts.length}シーンを順番に再生します。未採用のシーンはスキップします。`,'sub'),actions=node('div',undefined,'videoActions');let index=0;
  const previous=button('前のシーン',()=>show(index-1)),next=button('次のシーン',()=>show(index+1));actions.append(previous,next);modal.append(label,player,actions,report);
  function show(value){index=Math.max(0,Math.min(chosen.length-1,value));const {cut,item}=chosen[index];label.textContent=`${index+1} / ${chosen.length} — ${cut.title}`;player.src=item.url;previous.disabled=index===0;next.disabled=index===chosen.length-1;player.play().catch(()=>{report.textContent='再生ボタンを押すとプレビューを開始します。';});}
  const advance=()=>{if(index+1<chosen.length)show(index+1);else{player.pause();report.textContent='最後のシーンまで再生しました。';}};player.onended=advance;player.ontimeupdate=()=>{const {cut,item}=chosen[index],range=cut.take_ranges?.[item.id];if(range&&player.currentTime>=range.end)advance();};player.onloadedmetadata=()=>{const {cut,item}=chosen[index];player.currentTime=cut.take_ranges?.[item.id]?.start||0;};player.onseeking=()=>{const {cut,item}=chosen[index],range=cut.take_ranges?.[item.id];if(range&&player.currentTime<range.start)player.currentTime=range.start;};modal.addEventListener('close',()=>{player.pause();player.removeAttribute('src');player.load();},{once:true});show(0);
 }
 let exportBusy=false;
 async function exportProject(){
  if(exportBusy)return;
  if(!project?.cuts.some(c=>c.adopted_video_id))throw new Error('動画を採用してからMP4を書き出してください。');
  const pid=project.id,button=byId('videoProjectExport');
  const filename=(project.title.replace(/[<>:"/\\|?*\x00-\x1f]/g,'_').replace(/[. ]+$/g,'').slice(0,100)||'SceneLab')+'.mp4';
  exportBusy=true;button.disabled=true;
  try{
   let destination=null;
   if(typeof window.showSaveFilePicker==='function'){
    try{
     destination=await window.showSaveFilePicker({suggestedName:filename,types:[{description:'MP4動画',accept:{'video/mp4':['.mp4']}}]});
    }catch(error){
     if(error.name==='AbortError')return;
     if(error.name!=='SecurityError'&&error.name!=='NotAllowedError')throw error;
    }
   }
   await flush();
   if(project?.id!==pid)throw new Error('作品が切り替わりました。もう一度書き出してください。');
   status.textContent='MP4の書き出しを準備しています…';
   let item=await api('/api/video-projects/export',{project_id:pid});
   const query='?id='+encodeURIComponent(pid)+'&export_id='+encodeURIComponent(item.id);
   while(item.status==='running'){
    status.textContent=item.stage;
    await new Promise(resolve=>setTimeout(resolve,1000));
    item=await api('/api/video-project-export'+query);
   }
   if(item.status!=='completed')throw new Error('書き出しエラー：'+(item.error||item.stage));
   if(destination){
    status.textContent='MP4ファイルを保存中…';
    const output=await destination.createWritable();
    let response;
    try{
     response=await fetch(item.url,{cache:'no-store'});
     if(!response.ok||!response.body)throw new Error('書き出したMP4を取得できませんでした。');
    }catch(error){
     await output.abort();
     throw error;
    }
    await response.body.pipeTo(output);
    status.textContent='MP4を保存しました。';
   }else{
    const download=node('a');download.href=item.url;download.download=filename;
    document.body.append(download);download.click();download.remove();
    status.textContent='MP4のダウンロードを開始しました。';
   }
  }finally{exportBusy=false;button.disabled=!project;}
 }
 function syncPromptStatus(){
  const label=content.querySelector('.videoH3Status');
  const scene=project?.cuts.find(c=>c.id===selectedCutId);
  if(!label||!scene)return;
  const pending=promptBusy&&promptPendingTarget?.projectId===project.id&&promptPendingTarget?.sceneId===scene.id;
  const state=scene.prompt_status||(scene.prompt?.trim()?'ready':'missing');
  label.dataset.state=pending?'pending':state;
  label.textContent=pending?'H3プロンプト作成中…':{
   missing:'H3プロンプト未作成',ready:'H3プロンプト作成済み',stale:'H3プロンプト未更新'
  }[state];
 }
 function renderMotionRequest(parent,scene,generate){
  const section=node('section',undefined,'videoMotionRequest'),request=node('textarea');request.rows=3;request.maxLength=12000;request.value=scene.motion_request||'';request.placeholder='例：カメラ固定で軽く手を振る';request.oninput=()=>patch(scene,'motion_request',request.value);request.dataset.motionRequest='';field(section,'動作指示（LLM用）',request);
  const actions=node('div',undefined,'videoMotionActions'),primary=node('div',undefined,'videoMotionPrimary');
  const create=button('H3プロンプトを作成',run(()=>createMotionPrompt(scene)));
  create.dataset.promptCreate='';create.disabled=promptBusy||!!window.videoBusy;
  const edit=button('H3プロンプト確認・編集',()=>editH3(scene));
  const promptStatus=node('p',undefined,'videoH3Status');promptStatus.setAttribute('role','status');
  primary.append(create,generate,edit,promptStatus);actions.append(primary);section.append(actions);parent.append(section);
 }
 async function createMotionPrompt(scene){
  if(promptBusy)throw Error('H3プロンプトを作成中です。');await flush();
  const pid=project.id,current=project.cuts.find(c=>c.id===scene.id);if(!['i2v','fl2v','reference','guide'].includes(current.generation_mode))throw Error('LLMによる作成はI2V・FL2V・R2V・Add Guide専用です。');if(!current.motion_request?.trim())throw Error('動作指示を入力してください。');
  if(current.generation_mode==='fl2v'&&(!current.source_url||!current.last_source_url))throw Error('開始画像と終了画像を選択してください。');
  if(current.generation_mode==='guide'&&!current.guides?.length)throw Error('ガイドを設定してください。');
  if(current.prompt&&!await confirmVideoAction('現在のH3用プロンプトを、LLMで作成した文章に置き換えますか？',{confirmLabel:'再作成する'}))return;
  if(promptBusy||send.disabled||progressTimer!==null||window.videoBusy||window.explorationBusy||window.inspirationBusy||window.galleryImportBusy){
   throw Error('実行中の処理が終わってからプロンプトを作成してください。');
  }
  const requestId=crypto.randomUUID(),previousCancel=progressCancel.onclick;
  const generationButtons=[send,directSend,consult,editSend].map(button=>[button,button.disabled]);
  generationButtons.forEach(([button])=>{button.disabled=true;});
  promptBusy=true;promptPendingTarget={projectId:pid,sceneId:scene.id};render();
  status.textContent='LLMでH3用プロンプトを作成中…';
  startProgress(status.textContent,'動画 ｜ LLM');
  const activeTimer=progressTimer;
  progressCancel.classList.add('show');progressCancel.textContent='中止';progressCancel.disabled=false;
  progressCancel.onclick=async()=>{
   progressCancel.disabled=true;
   try{
    const result=await cancelLlmWait(requestId);
    if(progressTimer!==activeTimer)return;
    if(result.cancelled)updateProgress('H3プロンプトの作成を中止しています…');
    else progressCancel.disabled=false;
   }catch(error){
    if(progressTimer===activeTimer){progressCancel.disabled=false;updateProgress(null,error.message);}
   }
  };
  const previousPrompt=current.prompt,firstSource=current.source_id,firstDescription=current.first_frame_description||'',snapshot={request:current.motion_request,duration:current.duration,shot_count:current.prompt_shot_count||'',generation_mode:current.generation_mode,...(current.generation_mode==='guide'?{guides:structuredClone(current.guides||[])}:{}),...(current.generation_mode==='i2v'?{first_frame_description:firstDescription}:{}),...(current.generation_mode==='fl2v'?{first_frame_description:current.first_frame_description||'',last_frame_description:current.last_frame_description||'',first_source:{project_source:{project_id:pid,asset:current.source_id}},last_source:{project_source:{project_id:pid,asset:current.last_source_id}}}:{}),...(current.generation_mode==='reference'?{references:structuredClone(current.references),reference_videos:structuredClone(current.reference_videos||[])}:{})};
  try{
   const result=await api('/api/video/prompt/create',{...snapshot,cancel_id:requestId});
   if(!project||project.id!==pid)throw Error('別の動画プロジェクトへ移動したため、作成結果は適用していません。');
   const latest=project.cuts.find(c=>c.id===scene.id);
   if(!latest||(snapshot.generation_mode==='i2v'&&(latest.source_id!==firstSource||(latest.first_frame_description||'')!==firstDescription))||(snapshot.generation_mode==='guide'&&JSON.stringify(latest.guides||[])!==JSON.stringify(snapshot.guides))||(snapshot.generation_mode==='fl2v'&&((latest.first_frame_description||'')!==snapshot.first_frame_description||(latest.last_frame_description||'')!==snapshot.last_frame_description||latest.source_id!==snapshot.first_source.project_source.asset||latest.last_source_id!==snapshot.last_source.project_source.asset))||latest.prompt!==previousPrompt||latest.generation_mode!==snapshot.generation_mode||(snapshot.generation_mode==='reference'&&(JSON.stringify(latest.references)!==JSON.stringify(snapshot.references)||JSON.stringify(latest.reference_videos||[])!==JSON.stringify(snapshot.reference_videos)))||latest.motion_request!==snapshot.request||String(latest.duration)!==String(snapshot.duration)||String(latest.prompt_shot_count||'')!==String(snapshot.shot_count))throw Error('作成中に動作指示・設定が変わったため、結果は適用していません。もう一度作成してください。');
   if(!result.valid){const modal=dialog('LLMの返答を確認（未適用）'),text=node('textarea');text.rows=14;text.readOnly=true;text.value=result.prompt||'';modal.append(node('p',result.error,'editorHelp'),button('返答をコピー',run(()=>navigator.clipboard.writeText(text.value)),'mutedSmall'),text);throw Error(result.error);}
   await change('apply_prompt',{cut_id:scene.id,...snapshot,prompt:result.prompt});status.textContent=result.warnings?.length?'H3用プロンプトを作成しました。結果欄の下に形式の警告を表示しています。':'H3用プロンプトを作成しました。内容を確認してから動画を生成してください。';
  }finally{
   if(progressTimer===activeTimer){stopProgress();progressCancel.onclick=previousCancel;}
   generationButtons.forEach(([button,disabled])=>{button.disabled=disabled;});
   promptBusy=false;promptPendingTarget=null;render();
  }
 }
 function readVideoFile(file){
  if(file.size>100000000)throw Error('動画は100MB以下で指定してください。');
  return new Promise((resolve,reject)=>{
   const reader=new FileReader();reader.onload=()=>resolve(reader.result);
   reader.onerror=()=>reject(Error('動画ファイルを読み込めませんでした。'));
   reader.readAsDataURL(file);
  });
 }
 async function adoptPickedTake(scene,action,fields){
  const result=await change(action,{cut_id:scene.id,...fields});
  const cut=result.project.cuts.find(c=>c.id===scene.id);
  selectedTakes.set(scene.id,cut.adopted_video_id);
  render();
 }
 function addVideoImport(footer,scene){
  const projectId=project.id,input=node('input'),report=node('p','','sub');
  input.type='file';input.accept='.mp4,video/mp4';input.hidden=true;
  report.hidden=true;report.setAttribute('role','status');
  const pick=button('ファイルから取り込む',()=>input.click(),'mutedSmall');
  input.onchange=async()=>{
   const file=input.files[0];
   if(!file)return;
   input.value='';pick.disabled=true;report.hidden=false;report.textContent='動画を取り込んでいます…';
   try{
    const video_data=await readVideoFile(file);
    if(project?.id!==projectId)return;
    await adoptPickedTake(scene,'import_take',{label:file.name,video_data});
   }catch(error){report.textContent=error.message;}
   finally{pick.disabled=false;}
  };
  footer.append(pick,input,report);
 }
 async function editVideoClip(scene,kind,selected){
  await flush();
  const adopt=kind==='adopt',currentTheme=project;
  const modal=dialog('プロジェクト内から選択');
  modal.classList.add('videoClipPicker','videoProjectTakePicker');
  const candidates=node('div',undefined,'videoClipCandidates'),report=node('p','','sub');
  report.setAttribute('role','status');modal.append(candidates,report);
  const head=modal.querySelector('.videoDebugHead'),close=head.querySelector('button');
  const confirm=button('決定',null,'primarySmall'),actions=node('div',undefined,'videoActions');
  close.textContent='キャンセル';confirm.disabled=true;actions.append(close,confirm);head.append(actions);
  let selectedVideo=null,selectedCard=null;
  let count=0;
  currentTheme.cuts.forEach((cut,index)=>{
   const group=node('section',undefined,'videoClipScene'),grid=node('div',undefined,'videoGalleryGrid');
   group.append(node('h4','シーン '+(index+1)+' · '+cut.title));
   for(const [number,id] of cut.takes.entries()){
    const item=currentTheme.video_items[id];if(!item)continue;count++;
    const card=node('article',undefined,'videoClipCandidate videoClipSelectable'),player=node('video');
    player.controls=true;player.playsInline=true;player.preload='none';player.src=item.url;player.poster=videoThumbnail(item.id);
    player.onplay=()=>{for(const other of candidates.querySelectorAll('video'))if(other!==player)other.pause();};
    const name='シーン '+(index+1)+' · 候補 '+(number+1);
    const label=node('span','候補 '+(number+1)+(cut.adopted_video_id===id?' · 採用中':''),'sub');
    const date=node('span',displayDateTime(item.created_at)+' · '+Number(item.actual_duration).toFixed(3)+'秒','sub');
    const choose=button('',()=>{
     selectedCard?.setAttribute('aria-pressed','false');
     for(const other of candidates.querySelectorAll('video'))other.pause();
     selectedVideo=item;selectedCard=choose;choose.setAttribute('aria-pressed','true');
     confirm.disabled=false;report.textContent=name+' を選択しました。';
    },'videoClipPick');
    choose.dataset.videoChoice=id;choose.setAttribute('aria-pressed','false');choose.setAttribute('aria-label',name+' を選択');
    player.setAttribute('aria-label',name+' の再生');choose.append(label,date);
    card.onclick=event=>{if(!choose.contains(event.target))choose.click();};
    card.append(player,choose);grid.append(card);
   }
   if(!grid.children.length)grid.append(node('p','生成した候補はありません。','sub'));
   group.append(grid);candidates.append(group);
  });
  if(!count)candidates.append(node('p','このプロジェクトには保存された動画候補がありません。','sub'));
  confirm.onclick=async()=>{
   if(confirm.disabled||!selectedVideo)return;
   if(!adopt){modal.close();selected(selectedVideo);return;}
   close.disabled=confirm.disabled=candidates.inert=true;report.textContent='採用処理中…';
   try{
    await adoptPickedTake(scene,'attach',{video_id:selectedVideo.id});
    modal.close();
   }catch(error){report.textContent=error.message;}
   finally{close.disabled=confirm.disabled=candidates.inert=false;}
  };
  modal.addEventListener('cancel',event=>{if(close.disabled)event.preventDefault();});
  modal.addEventListener('close',()=>{
   for(const player of candidates.querySelectorAll('video')){player.pause();player.removeAttribute('src');player.load();}
  },{once:true});
 }
 function syncSceneLabels(){if(!project)return;for(const pick of content.querySelectorAll('.videoScenePick')){const scene=project.cuts.find(c=>c.id===pick.dataset.sceneId);if(!scene)continue;pick.querySelector('strong').textContent=scene.title;pick.querySelector('small').textContent=modeLabel(scene.generation_mode)+' · '+scene.duration+'秒 · '+(scene.adopted_video_id?'生成済み':'未生成');}const summary=content.querySelector('.videoSceneSummary');if(summary)summary.textContent=project.cuts.length+'シーン ／ '+project.cuts.reduce((sum,c)=>sum+Number(c.duration),0)+'秒（指定合計）';}
 let renderSerial=0;
 function render(){
  const selectors=['.videoSceneList','.videoSceneStage','.videoSceneFields','.videoSceneTakes'];
  const sameProject=content.dataset.scrollProject===project?.id;
  const saved=sameProject?selectors.map(selector=>{const element=content.querySelector(selector);return {selector,top:element?.scrollTop||0,left:element?.scrollLeft||0};}):[];
  const outer={top:content.scrollTop,left:content.scrollLeft};
  const serial=++renderSerial;
  renderContents();syncPromptDialog?.();content.dataset.scrollProject=project?.id||'';
  const restore=()=>{if(serial!==renderSerial)return;for(const state of saved){const element=content.querySelector(state.selector);if(element){element.scrollTop=state.top;element.scrollLeft=state.left;}}if(sameProject){content.scrollTop=outer.top;content.scrollLeft=outer.left;}};
  restore();requestAnimationFrame(restore);
 }
 async function deleteVideos(action,extra,ids){
  const players=[];
  for(const player of content.querySelectorAll('.videoSceneMedia video,.videoTakeInline')){
   if(!player.src||!ids.includes(new URL(player.src).searchParams.get('id')))continue;
   players.push({player,src:player.src});
   player.pause();player.removeAttribute('src');player.load();
  }
  try{await change(action,extra);}
  catch(error){
   for(const {player,src} of players)if(player.isConnected)player.src=src;
   throw error;
  }
 }
 async function deleteProject(){
  if(!project)return;
  const {id,title,cuts}=project;
  if(!await confirmVideoAction('「'+title+'」を削除しますか？',{
   warning:'このプロジェクトの全シーン、候補動画ファイル、素材、設定が完全に削除されます。'
  }))return;
  if(project?.id!==id)return;
  await deleteVideos('delete_project',{},cuts.flatMap(cut=>cut.takes));
  selectedTakes.clear();selectedCutId=null;
  Array.from(menu.options).find(option=>option.value===id)?.remove();
  menu.value='';
  try{if(localStorage.getItem('scenelab_video_project')===id)localStorage.removeItem('scenelab_video_project');}catch{}
 }
 function renderContents(){
  if(renameProjectButton)renameProjectButton.disabled=!project;
  if(deleteProjectButton)deleteProjectButton.disabled=!project||!!window.videoBusy;
  byId('videoProjectPreview').disabled=!project;
  byId('videoProjectExport').disabled=!project||exportBusy;
  sceneList.replaceChildren();
  if(!project){
   board.children[1].querySelector('.videoTakeInline')?.pause();
   board.replaceChild(emptyStage,board.children[1]);
   board.replaceChild(emptyInspector,board.children[2]);
   return;
  }
  if(!project.cuts.some(c=>c.id===selectedCutId))selectedCutId=project.cuts[0].id;
  const activeScene=project.cuts.find(c=>c.id===selectedCutId);
  const selectedId=activeScene.takes.includes(selectedTakes.get(activeScene.id))?selectedTakes.get(activeScene.id):activeScene.adopted_video_id||activeScene.takes.at(-1);
  const stageKey=JSON.stringify([selectedId,project.id,activeScene.id,activeScene.adopted_video_id,activeScene.takes,sceneThumbnail(activeScene)]);
  const oldStage=board.children[1],keepStage=oldStage.dataset.stageKey===stageKey;
  const stage=keepStage?oldStage:node('section',undefined,'videoSceneStage'),inspector=node('section',undefined,'videoSceneInspector');
  if(!keepStage){
   stage.dataset.stageKey=stageKey;
   oldStage.querySelector('.videoTakeInline')?.pause();
   board.replaceChild(stage,oldStage);
  }
  board.replaceChild(inspector,board.children[2]);

  sceneList.append(node('p',project.cuts.length+'シーン ／ '+project.cuts.reduce((sum,c)=>sum+Number(c.duration),0)+'秒（指定合計）','sub videoSceneSummary'));
  const insert=after=>{const b=button('＋ シーンを追加',run(()=>change('add',{after_cut_id:after})), 'videoSceneInsert');b.disabled=project.cuts.length>=project.scene_limit;return b;};sceneList.append(insert(null));
  project.cuts.forEach((scene,index)=>{const pick=button('',run(async()=>{await flush();selectedCutId=scene.id;render();}),'videoScenePick');pick.dataset.sceneId=scene.id;pick.setAttribute('aria-pressed',String(scene.id===selectedCutId));pick.setAttribute('aria-label','シーン'+(index+1)+' '+scene.title+'を選択');const take=[scene.adopted_video_id,...scene.takes.slice().reverse()].find(id=>project.video_items[id]);const thumb=take?videoThumbnail(take):sceneThumbnail(scene);if(thumb){const image=node('img');image.src=thumb;image.alt='';image.loading='lazy';pick.append(image);}else pick.append(node('span','画像未設定','videoSceneThumbEmpty'));const label=node('span');label.append(node('strong',scene.title),node('small',modeLabel(scene.generation_mode)+' · '+scene.duration+'秒 · '+(scene.adopted_video_id?'生成済み':'未生成')));pick.append(label);sceneList.append(pick,insert(scene.id));});
  const scene=project.cuts.find(c=>c.id===selectedCutId),index=project.cuts.indexOf(scene),adopted=project.video_items[scene.adopted_video_id];
  const selected=project.video_items[selectedId];
  if(!keepStage)renderTakes(stage,scene,selected,adopted);
  const head=node('div',undefined,'videoSceneHead');head.append(node('h3','シーン '+(index+1)));const order=node('div',undefined,'videoActions');const duplicate=button('複製',run(()=>change('duplicate',{cut_id:scene.id})),'mutedSmall');duplicate.disabled=project.cuts.length>=project.scene_limit;order.append(duplicate);for(const [direction,label] of [[-1,'前へ'],[1,'後ろへ']]){const b=button(label,run(()=>change('move',{cut_id:scene.id,direction})),'mutedSmall');b.disabled=direction<0?index===0:index===project.cuts.length-1;order.append(b);}const remove=button('削除',run(async()=>{const warning=scene.takes.length?'このシーンのすべての候補動画ファイルも完全に削除されます。':'';
   if(!await confirmVideoAction('「'+scene.title+'」を削除しますか？',{warning}))return;
   await deleteVideos('delete',{cut_id:scene.id},scene.takes);}),'dangerSmall');remove.dataset.projectDelete='';remove.disabled=project.cuts.length===1||!!window.videoBusy;order.append(remove);head.append(order);inspector.append(head);
  const name=node('input');name.value=scene.title;name.maxLength=100;name.oninput=()=>patch(scene,'title',name.value);field(inspector,'シーン名',name);
  const mode=node('select');mode.add(new Option('開始画像から生成（I2V）','i2v'));mode.add(new Option('開始・終了画像から生成（FL2V）','fl2v'));mode.add(new Option('画像・動画を参照して生成（R2V）','reference'));mode.add(new Option('画像・動画ガイドで生成（Add Guide）','guide'));mode.value=scene.generation_mode;mode.onchange=run(async()=>{await flush();await change('edit',{cut_id:scene.id,patch:{generation_mode:mode.value,turbo_variant:mode.value==='reference'?'4step':'8step',steps:mode.value==='reference'?4:8}});});field(inspector,'生成方式',mode);
  const duration=node('input');duration.type='number';duration.min=4;duration.max=15;duration.step=1;duration.value=scene.duration;duration.oninput=()=>patch(scene,'duration',duration.value);field(inspector,'長さ（秒）',duration);
  const materials=node('section',undefined,'videoMaterialSummary');
  materials.append(node('p',materialSummary(scene),'sub'),button('素材設定',run(()=>editMaterials(scene))));
  renderMaterialThumbnails(materials,scene);
  inspector.append(materials);
  const shots=node('input');shots.type='number';shots.min=1;shots.max=30;shots.step=1;shots.placeholder='未指定（LLMに任せる）';shots.value=scene.prompt_shot_count||'';shots.oninput=()=>{if(shots.value===''||shots.validity.valid)patch(scene,'prompt_shot_count',shots.value);};
  field(inspector,'ショット数（任意）',shots);
  stage.querySelector('.videoSceneWork')?.remove();
  const work=node('section',undefined,'videoSceneWork');
  stage.querySelector('.videoSceneTakes').before(work);
  const parameters=node('section',undefined,'videoGenerationParameters');
  const heading=node('h3','生成パラメータ','label');heading.id='videoGenerationParametersHeading';
  parameters.setAttribute('aria-labelledby',heading.id);
  const settings=node('div',undefined,'videoSceneSettings'),size=node('select');for(const [v,label] of [['640,640','640 × 640'],['832,480','832 × 480'],['480,832','480 × 832'],['768,768','768 × 768'],['1344,768','1344 × 768'],['768,1344','768 × 1344']])size.add(new Option(label,v));size.value=scene.width+','+scene.height;size.onchange=()=>{const [w,h]=size.value.split(',').map(Number);patch(scene,'width',w);patch(scene,'height',h);};field(settings,'サイズ',size);
  const variant=node('select');
  for(const [value,label] of [['8step','Turbo 8 Steps版'],['4step','Turbo 4 Steps版'],['off','Turbo不使用']])variant.add(new Option(label,value));
  variant.value=scene.turbo_variant;
  variant.onchange=run(()=>change('edit',{cut_id:scene.id,patch:{turbo_variant:variant.value,steps:{off:20,'4step':4,'8step':8}[variant.value]}}));
  field(settings,'LoRA',variant);
  const steps=node('input');steps.type='number';steps.min=1;steps.max=50;steps.value=scene.steps;steps.oninput=()=>patch(scene,'steps',steps.value);field(settings,'Steps',steps);const seed=node('input');seed.type='text';seed.inputMode='numeric';seed.value=scene.seed;seed.placeholder='自動';seed.oninput=()=>patch(scene,'seed',seed.value.trim());field(settings,'Seed',seed);renderSampling(settings,scene);parameters.append(heading,settings);inspector.append(parameters);
  const generate=button('新規候補生成',run(async()=>{if(!project.cuts.find(c=>c.id===scene.id)?.prompt?.trim())throw Error('動きのプロンプトを入力してください。');if(!duration.reportValidity()||!steps.reportValidity())return;await flush();const current=project.cuts.find(c=>c.id===scene.id);if(['i2v','fl2v'].includes(current.generation_mode)&&!current.source_url)throw Error('開始画像を選択してください。');if(current.generation_mode==='fl2v'&&!current.last_source_url)throw Error('終了画像を選択してください。');if(current.generation_mode==='guide'&&!current.guides?.length)throw Error('ガイドを設定してください。');if(current.generation_mode==='reference'&&!current.references.length&&!current.reference_videos?.length)throw Error('参照画像を設定してください。');let confirmed=false;if(current.llm_prompt_source){const check=await api('/api/video/prompt',current);if(check.warnings?.length){if(!await confirmVideoAction(check.warnings.join('\n')+'\n\n現在の画像・設定と表示中のプロンプトで動画を生成しますか？',{confirmLabel:'OK'}))return;confirmed=true;}}await video.generateCut(project,current,confirmed);status.textContent='シーン'+(index+1)+'を生成中です。';}),'primarySmall');generate.dataset.projectGenerate='';generate.disabled=!!window.videoBusy||promptBusy;renderMotionRequest(work,scene,generate);syncPromptStatus();
  const form=node('div',undefined,'videoSceneFields'),footer=node('div',undefined,'videoSceneRun');
  while(head.nextElementSibling)form.append(head.nextElementSibling);
  footer.append(button('プロジェクト内から選択',run(()=>editVideoClip(scene,'adopt')),'mutedSmall'));
  addVideoImport(footer,scene);
  inspector.append(form,footer);
 }
 async function renderSampling(settings,scene){
  const fields=[['sampler_name','サンプラー'],['scheduler','スケジューラー']].map(([key,label])=>{
   const input=node('select');input.disabled=true;input.add(new Option('自動',''));
   field(settings,label,input);return [key,input];
  });
  try{
   const query=new URLSearchParams({mode:scene.generation_mode,variant:scene.turbo_variant});
   const data=await api('/api/video/status?'+query);
   for(const [key,input] of fields){
    const automatic=data.sampling[key],saved=scene[key]||'',choices=data.sampling_choices[key];
    input.options[0].textContent='自動（'+automatic+'）';
    for(const value of choices)input.add(new Option(value,value));
    if(saved&&!choices.includes(saved))input.add(new Option(saved+'（利用不可）',saved));
    input.value=saved;input.disabled=false;
    input.onchange=()=>patch(scene,key,input.value);
   }
  }catch{
   for(const [,input] of fields)input.options[0].textContent='ComfyUIから取得できません';
  }
 }
 function renderTakeRange(container,scene,item,player){
  const section=node('section',undefined,'videoTakeRange'),controls=node('div',undefined,'videoTakeRangeInputs');
  const range=scene.take_ranges?.[item.id]||{start:0,end:item.actual_duration};
  const start=node('input'),end=node('input');
  for(const [input,label,value] of [[start,'開始秒',range.start],[end,'終了秒',range.end]]){
   input.type='number';input.required=true;input.min=0;input.max=item.actual_duration;input.step='any';input.value=value;
   input.setAttribute('aria-label',label);
  }
  const pid=project.id,key='trim:'+scene.id;
  function saveRange(){
   end.setCustomValidity('');
   if(start.valueAsNumber>=end.valueAsNumber)end.setCustomValidity('終了秒は開始秒より後にしてください。');
   if(!start.reportValidity()||!end.reportValidity())return;
   const current=project?.id===pid&&project.cuts.find(c=>c.id===scene.id);
   if(current?.adopted_video_id!==item.id)return;
   current.take_ranges={...current.take_ranges,[item.id]:{start:start.valueAsNumber,end:end.valueAsNumber}};
   draft(key,{project_id:pid,cut_id:scene.id,action:'trim',video_id:item.id,start:start.value,end:end.value});
  }
  for(const input of [start,end]){
   input.oninput=()=>end.setCustomValidity('');
   input.onchange=saveRange;
   input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();input.blur();}};
  }
  controls.append(start,node('span','～'),end);
  const actions=node('div',undefined,'videoTakeRangeActions');
  for(const [input,label] of [[start,'現在位置を開始に'],[end,'現在位置を終了に']]){
   actions.append(button(label,()=>{
    input.value=Math.min(item.actual_duration,Number(player.currentTime.toFixed(6)));
    saveRange();
   },'mutedSmall'));
  }
  actions.append(button('全編に戻す',()=>{
   start.value=0;end.value=item.actual_duration;end.setCustomValidity('');
   const current=project?.id===pid&&project.cuts.find(c=>c.id===scene.id);
   if(current?.adopted_video_id!==item.id)return;
   if(current.take_ranges)delete current.take_ranges[item.id];
   draft(key,{project_id:pid,cut_id:scene.id,action:'trim',video_id:item.id,reset:true});
  },'mutedSmall'));
  section.append(node('h4','採用区間（秒）'),controls,actions);container.append(section);
 }
 function renderTakes(stage,scene,selected,adopted){
  const media=node('div',undefined,'videoSceneMedia');
  const preview=node('div',undefined,'videoScenePreview');
  let closePlayback=null;
  preview.append(media);stage.append(preview);
  if(selected){
   const player=node('video');
   player.src=selected.url;player.poster=videoThumbnail(selected.id);
   player.controls=true;player.playsInline=true;player.preload='metadata';
   player.onplay=()=>closePlayback?.();media.append(player);
   const download=node('a','動画を保存','secondary');download.href=selected.url;download.download=selected.id+'.mp4';
   const downloadIcon=byId('videoProjectExport').querySelector('svg');
   if(downloadIcon)download.prepend(downloadIcon.cloneNode(true));
   const side=node('aside',undefined,'videoSceneTakeControls');preview.append(side);
   if(selected.id!==adopted?.id)side.append(button('この候補を採用',run(()=>change('adopt',{cut_id:scene.id,video_id:selected.id})),'primarySmall videoTakeAdoptButton'));
   else renderTakeRange(side,scene,selected,player);
   const tools=node('div',undefined,'videoScenePreviewTools');
   tools.append(download,button('コマ一覧・プロンプト',()=>video.debug(selected,document.activeElement)));side.append(tools);
  }else if(sceneThumbnail(scene)){
   const image=node('img');image.src=sceneThumbnail(scene);image.alt=scene.title+'の設定画像';media.append(image);
  }else media.append(node('p','素材を設定して、このシーンの動画を作成します。','videoSceneNoMedia'));
  const takes=node('section',undefined,'videoSceneTakes'),grid=node('div',undefined,'videoTakeGrid');
  takes.append(node('h3','生成した動画'),grid);
  for(const [number,id] of scene.takes.entries()){
   const item=project.video_items[id];if(!item)continue;
   const card=node('article',undefined,'videoTakeCard'),label='候補 '+(number+1);
   const select=()=>{selectedTakes.set(scene.id,id);render();content.querySelector('.videoTakePick[aria-pressed=true]')?.focus({preventScroll:true});};
   const header=node('div',undefined,'videoTakeCardHead'),pick=button(label,select,'videoTakePick');
   header.append(pick);
   if(id===adopted?.id)header.append(node('span','採用', 'videoTakeAdopted'));
   header.append(button('プロンプト確認',()=>showTakePrompt(scene,item,label),'mutedSmall'));
   const remove=button('削除',run(async()=>{
    const adoptedNotice=id===adopted?.id?'採用も解除されます。':'';
    if(!await confirmVideoAction(label+'をこのシーンから削除しますか？'+adoptedNotice,{
     warning:'動画ファイルも完全に削除されます。'
    }))return;
    await deleteVideos('remove_take',{cut_id:scene.id,video_id:id},[id]);
   }),'dangerSmall');
   remove.setAttribute('aria-label',label+'を削除');header.append(remove);
   const poster=button('',select,'videoTakePoster');
   poster.setAttribute('aria-label',label+'を選択');
   pick.setAttribute('aria-pressed',String(id===selected?.id));
   const thumbnail=node('img');thumbnail.src=videoThumbnail(id);thumbnail.alt='';thumbnail.loading='lazy';
   poster.append(thumbnail);
   poster.onpointerenter=event=>{
    if(event.pointerType!=='mouse')return;
    closePlayback?.();
    const inline=node('video',undefined,'videoTakeInline');
    inline.muted=true;inline.loop=true;inline.playsInline=true;
    inline.setAttribute('aria-hidden','true');
    inline.src=item.url;poster.append(inline);
    const stop=()=>{
     inline.pause();inline.removeAttribute('src');inline.load();inline.remove();
     poster.onpointerleave=null;
     if(closePlayback===stop)closePlayback=null;
    };
    poster.onpointerleave=closePlayback=stop;
    inline.play().catch(()=>{if(inline.isConnected)stop();});
   };
   card.append(header,poster);grid.append(card);
  }
  if(!grid.children.length)takes.append(node('p','生成した候補はまだありません。','sub'));
  stage.append(takes);
 }
 function showTakePrompt(scene,item,label){
  const pid=project.id,modal=dialog(label+'の生成プロンプト');modal.classList.add('videoWideDialog');
  const instruction=node('textarea'),prompt=node('textarea');
  instruction.readOnly=prompt.readOnly=true;instruction.rows=3;prompt.rows=12;
  instruction.value=item.motion_request??item.llm_prompt_source?.request??'';
  prompt.value=item.prompt??'';
  instruction.placeholder='動作指示の履歴がありません。';prompt.placeholder='H3プロンプトの履歴がありません。';
  const details=[item.created_at&&displayDateTime(item.created_at),item.generation_mode&&modeLabel(item.generation_mode),item.seed!=null?'Seed '+item.seed:'',item.steps!=null?'Steps '+item.steps:'',item.width&&item.height?item.width+' × '+item.height:'',item.duration?item.duration+'秒':''];
  modal.append(node('p',details.filter(Boolean).join(' · '),'sub'));
  const actions=node('div',undefined,'videoActions'),report=node('p','','sub');
  report.setAttribute('role','status');
  for(const [label,input] of [['生成時の動作指示',instruction],['生成に使用したH3プロンプト',prompt]]){
   const section=node('div',undefined,'videoLabel'),head=node('div',undefined,'videoHistoryFieldHeader');
   const copy=button('',async()=>{
    try{await navigator.clipboard.writeText(input.value);report.textContent='コピーしました。';}
    catch{input.focus();input.select();report.textContent='選択した文章をコピーしてください。';}
   },'mutedSmall videoHistoryCopy');
   copy.title=label+'をコピー';copy.setAttribute('aria-label',copy.title);copy.disabled=!input.value;
   copy.append(window.sceneLabStudio.icon('copy'));
   input.setAttribute('aria-label',label);head.append(node('span',label),copy);
   section.append(head,input);modal.append(section);
  }
  const hasPrompt=!!prompt.value.trim();
  for(const [includeMaterials,label] of [
   [false,'プロンプトを再利用'],
   [true,'素材設定も含めて再利用'],
  ]){
   const reuse=button(label,async()=>{
    const current=()=>project?.id===pid&&selectedCutId===scene.id&&project.cuts.find(c=>c.id===scene.id);
    const cut=current();
    if(!cut)return;
    const hasInstruction=item.motion_request!=null||item.llm_prompt_source?.request!=null;
    const shots=item.prompt_shot_count??item.llm_prompt_source?.shot_count;
    const overwrites=(!!cut.prompt&&cut.prompt!==prompt.value)||(hasInstruction&&!!cut.motion_request&&cut.motion_request!==instruction.value)||
     (shots!=null&&!!cut.prompt_shot_count&&String(cut.prompt_shot_count)!==String(shots));
    if(includeMaterials||overwrites){
     const message=includeMaterials?'現在の動作指示・H3プロンプト・ショット数・素材設定を、この候補の生成時の内容に置き換えますか？':
      '現在の動作指示・H3プロンプト・ショット数を、この候補の生成時の内容に置き換えますか？';
     if(!await confirmVideoAction(message,{confirmLabel:'再利用する'}))return;
    }
    if(!modal.open||!current())return;
    actions.inert=true;
    const close=modal.querySelector('.videoDebugHead button');close.disabled=true;
    report.textContent='履歴を反映しています…';
    try{
     await change('reuse_take_prompt',{cut_id:scene.id,video_id:item.id,include_materials:includeMaterials});
     modal.close();
    }catch(error){report.textContent=error.message;}
    finally{actions.inert=false;close.disabled=false;}
   },'mutedSmall');
   reuse.disabled=!hasPrompt||(includeMaterials&&!['i2v','fl2v','reference','guide'].includes(item.generation_mode));
   actions.append(reuse);
  }
  const notes=node('div',undefined,'sub videoReuseNotes');
  notes.append(
   node('p','プロンプトを再利用：動作指示・H3プロンプト・ショット数を作業欄へ復元します。現在の参照素材は維持します。'),
   node('p','素材設定も含めて再利用：上記に加えて、生成時の参照画像・参照動画とその設定を作業欄へ復元します。'),
  );
  modal.append(actions,notes,report);
 }
 function editH3(scene){
  const pid=project.id,modal=dialog('H3プロンプトを確認・編集');modal.classList.add('videoWideDialog','videoH3Editor');
  const prompt=node('textarea'),warnings=node('div',undefined,'videoPromptWarnings');
  const close=modal.querySelector('.videoDebugHead button'),actions=node('div',undefined,'videoH3EditorActions');
  const copy=button('コピー',async()=>{
   try{
    await navigator.clipboard.writeText(prompt.value);
    copy.textContent='コピー済み';
   }catch{
    prompt.focus();prompt.select();copy.textContent='Ctrl+Cでコピー';
   }
  });
  close.before(actions);actions.append(copy,close);
  prompt.rows=16;prompt.maxLength=12000;warnings.setAttribute('role','status');
  field(modal,'作業中のH3プロンプト',prompt);modal.append(warnings);
  const sync=()=>{
   const current=project?.id===pid&&selectedCutId===scene.id&&project.cuts.find(c=>c.id===scene.id);
   if(!current){modal.close();return;}
   const pending=promptBusy&&promptPendingTarget?.projectId===pid&&promptPendingTarget?.sceneId===scene.id;
   prompt.readOnly=pending;prompt.setAttribute('aria-busy',String(pending));prompt.placeholder=pending?'作成中…':'カメラ・動作・表情など、動画で起こしたい変化';
   const value=pending?'':current.prompt;
   if(prompt.value!==value){prompt.value=value;copy.textContent='コピー';}
   copy.disabled=!prompt.value;
   warnings.replaceChildren(...(pending?[]:current.prompt_warnings||[]).map(warning=>node('p','警告：'+warning)));
  };
  prompt.oninput=()=>{patch(scene,'prompt',prompt.value);warnings.replaceChildren();copy.textContent='コピー';copy.disabled=!prompt.value;};
  syncPromptDialog=sync;sync();prompt.focus();
  modal.addEventListener('close',()=>{if(syncPromptDialog===sync)syncPromptDialog=null;},{once:true});
 }
 function materialSummary(scene){
  if(scene.generation_mode==='reference')return '参照画像 '+scene.references.length+'枚 · 参照動画 '+(scene.reference_videos?.length||0)+'本';
  if(scene.generation_mode==='guide')return '画像ガイド '+scene.guides.filter(guide=>guide.kind==='image').length+'枚 · 動画ガイド '+scene.guides.filter(guide=>guide.kind==='video').length+'本';
  return '開始画像 '+(scene.source_url?'設定済み':'未設定')+(scene.generation_mode==='fl2v'?' · 終了画像 '+(scene.last_source_url?'設定済み':'未設定'):'');
 }
 function renderMaterialThumbnails(parent,scene){
  const grid=node('div',undefined,'videoMaterialThumbnails');
  function add(url,label,isVideo=false){
   if(!url)return;
   const thumbnail=node('img');thumbnail.src=isVideo?url+'&thumbnail=1':url;
   thumbnail.alt=label;thumbnail.title=label;thumbnail.loading='lazy';grid.append(thumbnail);
  }
  if(scene.generation_mode==='reference'){
   scene.references.forEach((ref,index)=>add(ref.url,'参照画像 '+(index+1)));
   (scene.reference_videos||[]).forEach((clip,index)=>add(clip.url,'参照動画 '+(index+1),true));
  }else if(scene.generation_mode==='guide'){
   let images=0,videos=0;
   for(const guide of scene.guides||[]){
    if(guide.kind==='video')add(guide.url,'動画ガイド '+(++videos),true);
    else add(guide.url,'画像ガイド '+(++images));
   }
  }else{
   add(scene.source_url,'開始画像');
   if(scene.generation_mode==='fl2v')add(scene.last_source_url,'終了画像');
  }
  if(grid.children.length)parent.append(grid);
 }
 async function editMaterials(original){
  const pid=project.id,cid=original.id;
  await flush();
  if(project?.id!==pid||selectedCutId!==cid)return;
  let scene=structuredClone(project.cuts.find(c=>c.id===cid));
  const modal=dialog('素材設定 · '+(scene.generation_mode==='reference'?'R2V':modeLabel(scene.generation_mode)),finishClose);
  modal.classList.add('videoWideDialog','videoMaterialDialog');
  const summary=node('p','','sub videoMaterialDialogSummary'),layout=node('div',undefined,'videoMaterialLayout');
  const library=node('aside',undefined,'videoMaterialLibrary'),detail=node('section',undefined,'videoMaterialDetail'),report=node('p','','sub videoMaterialSaveStatus');
  const close=modal.querySelector('.videoDebugHead button');
  report.setAttribute('role','status');layout.append(library,detail);modal.append(summary,layout,report);
  const drafts=new Map();
  let timer,writing=null,busy=false,selected,pendingClip=null,rangeSave=null,rangeTimer;
  const isCurrent=()=>project?.id===pid&&project.cuts.some(c=>c.id===cid);
  const commit=operations=>{if(!isCurrent())throw Error('対象のシーンが見つかりません。');return change('materials',{cut_id:cid,operations});};
  function queue(key,operation){
   drafts.set(key,operation);clearTimeout(timer);
   timer=setTimeout(()=>flushEdits().catch(()=>{}),400);
  }
  async function flushEdits(){
   clearTimeout(timer);
   if(writing){await writing;return flushEdits();}
   if(!drafts.size)return;
   const batch=[...drafts];
   report.textContent='';
   writing=(async()=>{
    try{
     await commit(batch.map(([,operation])=>operation));
     for(const [key,operation] of batch)if(drafts.get(key)===operation)drafts.delete(key);
     if(!drafts.size)report.textContent='保存しました';
    }catch(error){report.textContent='保存できません：'+error.message;throw error;}
    finally{writing=null;}
   })();
   await writing;
   if(drafts.size)await flushEdits();
  }
  async function flushRange(){
   clearTimeout(rangeTimer);
   const save=rangeSave;rangeSave=null;
   if(save)await save();
  }
  async function finishClose(){
   if(busy)return;
   try{
    await flushRange();
    if(pendingClip)await applyPendingClip();
   }catch{return;}
   busy=close.disabled=true;layout.inert=true;
   try{await flushEdits();modal.close();}
   catch{}
   finally{busy=close.disabled=false;layout.inert=false;}
  }
  async function mutate(operations,next=selected,onCommit){
   if(busy||!modal.open)throw Error('素材設定を変更できません。');
   busy=close.disabled=true;layout.inert=true;
   try{
    await flushEdits();report.textContent='';
    const result=await commit(typeof operations==='function'?await operations():operations);
    onCommit?.();
    scene=structuredClone(result.project.cuts.find(c=>c.id===cid));
    selected=next;
    renderMaterials();
    report.textContent='保存しました';
   }catch(error){report.textContent='保存できません：'+error.message;throw error;}
   finally{busy=close.disabled=false;layout.inert=false;}
  }
  const perform=(operations,next)=>mutate(operations,next).catch(()=>{});
  const guideId=item=>item.id||item.asset||'legacy';
  const fixed=(key,title,description)=>({key,title,description,fixed:true,items:[{url:scene[key+'_url'],description:scene[description]}]});
  function groups(){
   switch(scene.generation_mode){
    case 'reference':return [
     {key:'references',title:'参照画像',prefix:'Picture',items:scene.references,limit:9},
     {key:'reference_videos',title:'参照動画',prefix:'Video',items:scene.reference_videos||[],limit:3,video:true},
    ];
    case 'guide':return [
     {key:'guide_image',title:'画像ガイド',prefix:'Picture',items:scene.guides.filter(g=>g.kind==='image'),limit:9},
     {key:'guide_video',title:'動画ガイド',prefix:'Video',items:scene.guides.filter(g=>g.kind==='video'),limit:3,video:true},
    ];
    case 'fl2v':return [fixed('source','開始画像','first_frame_description'),fixed('last_source','終了画像','last_frame_description')];
    default:return [fixed('source','開始画像','first_frame_description')];
   }
  }
  function refOperation(refs){
   return {action:'references',references:refs.map(({url,...ref})=>ref),scene_context:scene.scene_context||'',prompt_override:scene.prompt_override||''};
  }
  function chooseVideoFrame(add){
   const picker=dialog('動画から1コマ選ぶ'),actions=node('div',undefined,'videoActions'),report=node('p','','sub');
   report.setAttribute('role','status');
   const fileInput=node('input');fileInput.type='file';fileInput.accept='video/*,.mp4,.webm,.mov,.mkv';fileInput.hidden=true;
   function openFramePicker(url,local=false){
    if(!picker.open){if(local)URL.revokeObjectURL(url);return;}
    const player=node('video',undefined,'videoMaterialPreview');
    player.controls=true;player.playsInline=true;player.preload='auto';
    const time=node('input');time.type='number';time.min=0;time.step='0.001';time.disabled=true;
    const close=picker.querySelector('.videoDebugHead button');
    const capture=button('このコマを参照画像にする',async()=>{
     if(player.seeking||player.readyState<2)return;
     player.pause();capture.disabled=close.disabled=true;
     try{
      if(!player.videoWidth||!player.videoHeight||Math.max(player.videoWidth,player.videoHeight)>8192)throw Error('画像は縦横8192px以下にしてください。');
      const canvas=node('canvas');canvas.width=player.videoWidth;canvas.height=player.videoHeight;
      canvas.getContext('2d').drawImage(player,0,0);
      const png=canvas.toDataURL('image/png');
      if(png.length>26_666_700)throw Error('PNGに変換すると20MBを超えます。');
      await add([{image_data:png}]);
      picker.close();
     }catch(error){report.textContent=error.message;capture.disabled=false;}
     finally{close.disabled=false;}
    },'primarySmall');
    capture.disabled=true;
    const sync=()=>{
     if(document.activeElement!==time)time.value=player.currentTime.toFixed(3);
     capture.disabled=close.disabled||player.seeking||player.readyState<2;
    };
    player.onloadedmetadata=()=>{
     if(Number.isFinite(player.duration)&&player.duration>0){time.max=player.duration;time.disabled=false;}
     sync();
    };
    player.onloadeddata=player.ontimeupdate=player.onseeking=player.onseeked=sync;
    player.onerror=()=>{report.textContent='動画を再生できません。対応する動画ファイルを選んでください。';capture.disabled=true;};
    time.onchange=()=>{
     if(!Number.isFinite(time.valueAsNumber))return;
     player.pause();
     player.currentTime=Math.max(0,Math.min(time.valueAsNumber,player.duration));
    };
    picker.addEventListener('cancel',event=>{if(close.disabled)event.preventDefault();});
    picker.addEventListener('close',()=>{
     player.pause();player.removeAttribute('src');player.load();if(local)URL.revokeObjectURL(url);
    },{once:true});
    actions.remove();picker.append(player);field(picker,'再生位置（秒）',time);picker.append(capture,report);
    player.src=url;
   }
   const fromProject=button('プロジェクト内から選択',async()=>{
    try{await editVideoClip(scene,'frame',item=>openFramePicker(item.url));}
    catch(error){report.textContent=error.message;}
   },'mutedSmall');
   const fromFile=button('ファイルから取り込む',()=>fileInput.click(),'mutedSmall');
   fileInput.onchange=()=>{
    const file=fileInput.files[0];
    if(file)openFramePicker(URL.createObjectURL(file),true);
   };
   actions.append(fromProject,fromFile,fileInput);picker.append(actions,report);
  }
  function chooseImages(group,index=null){
   const replacing=index!==null,single=group.fixed||replacing;
   const limit=single?1:group.limit-group.items.length;
   const picker=dialog(replacing?'画像を変更':group.fixed?group.title+'を選択':'画像を追加');
   const feedback=node('p','','sub'),actions=node('div',undefined,'videoActions'),input=node('input');
   feedback.setAttribute('role','status');input.type='file';input.accept='image/png,image/jpeg,image/webp';input.multiple=!single;input.hidden=true;
   async function add(sources){
    if(sources.length>limit)throw Error('選べる画像の上限を超えています。');
    let operations;
    if(group.fixed)operations=[{action:group.key,source:sources[0]}];
    else if(group.key==='references'){
     const refs=replacing?scene.references.map((ref,i)=>{
      if(i!==index)return ref;
      const {role,description,retention}=ref;
      return {role,description,retention,...sources[0]};
     }):[...scene.references,...sources.map(source=>({...source,role:'character',description:'',retention:''}))];
     operations=[refOperation(refs)];
    }else if(replacing){
     operations=[{action:'replace_guide_image',guide_id:guideId(group.items[index]),source:sources[0]}];
    }else operations=sources.map(source=>({action:'media',kind:'guide_image',source}));
    await mutate(operations,{key:group.key,index:index??(group.fixed?0:group.items.length)});
    picker.close();
   }
   const gallery=button('ギャラリーから選択',()=>video.pickGallery(source=>add([source])),'mutedSmall');
   const file=button('ファイルから取り込む',()=>input.click(),'mutedSmall');
   input.onchange=async()=>{
    const files=[...input.files];input.value='';
    if(!files.length)return;
    gallery.disabled=file.disabled=true;
    try{
     if(files.length>limit)throw Error('選べる画像の上限を超えています。');
     const sources=[];
     for(const item of files)sources.push((await readFile(item)).source);
     if(picker.open)await add(sources);
    }catch(error){feedback.textContent=error.message;}
    finally{gallery.disabled=file.disabled=false;}
   };
   const fromVideo=button('動画から1コマ選ぶ',()=>chooseVideoFrame(add),'mutedSmall');
   actions.append(gallery,file,fromVideo,input);picker.append(actions,feedback);
  }
  async function chooseClip(group,index=null){
   try{
    await flushRange();await flushEdits();
    if(!modal.open)return;
    const kind=group.key==='reference_videos'?'reference_video':'guide_video',replacing=index!==null;
    const original=replacing?groups().find(entry=>entry.key===group.key).items[index]:null;
    if(replacing&&!original)throw Error('対象の動画素材が見つかりません。');
    const picker=dialog(replacing?'動画を変更':'動画を追加'),actions=node('div',undefined,'videoActions'),input=node('input'),feedback=node('p','','sub');
    feedback.setAttribute('role','status');
    input.type='file';input.accept='video/mp4,video/webm,video/quicktime,video/x-matroska';input.hidden=true;
    function setRange(source){
     if(!modal.open)return;
     const reference=kind==='reference_video';
     pendingClip={...source,key:group.key,kind,reference,index:index??group.items.length,original,
      url:source.file?URL.createObjectURL(source.file):source.item.url,
      start:'0',end:'',sourceDuration:null,description:original?.description||''};
     selected={key:group.key,index:pendingClip.index};
     picker.close();renderMaterials();
    }
    const fromProject=button('プロジェクト内から選択',async()=>{
     try{await editVideoClip(scene,kind,item=>setRange({item}));}
     catch(error){report.textContent=error.message;}
    },'mutedSmall');
    const fromFile=button('ファイルから取り込む',()=>input.click(),'mutedSmall');
    input.onchange=()=>{
     const file=input.files[0];
     if(!file)return;
     if(file.size>100000000){feedback.textContent='動画は100MB以下で指定してください。';input.value='';return;}
     setRange({file});
    };
    actions.append(fromProject,fromFile,input);picker.append(actions,feedback);
   }catch(error){report.textContent=error.message;}
  }
  function clearPendingClip(){
   if(pendingClip?.file)URL.revokeObjectURL(pendingClip.url);
   pendingClip=null;
  }
  async function applyPendingClip(){
   const draft=pendingClip;
   if(!draft)return;
   const minimum=draft.reference?2:5/24;
   const start=Number(draft.start),duration=Number(draft.end)-start;
   if(draft.start===''||draft.end===''||!Number.isFinite(start)||start<0||start>86400||
      !Number.isFinite(duration)||duration<minimum-1e-8||duration>15+1e-8){
    selected={key:draft.key,index:draft.index};renderMaterials();
    const error=Error('使用区間の開始と長さを確認してください。');
    report.textContent=error.message;throw error;
   }
   await mutate(async()=>{
    const operation={action:'media',kind:draft.kind,start,duration:Math.min(15,Math.max(minimum,duration)),description:draft.description};
    if(draft.original){operation.action='replace_clip';operation.asset=draft.original.asset;}
    if(draft.file){operation.label=draft.file.name;operation.video_data=await readVideoFile(draft.file);}
    else operation.video_id=draft.item.id;
    return [operation];
   },{key:draft.key,index:draft.index},clearPendingClip);
  }
  const maxClipSeconds=15;
  function renderClipRange(values,{first,last,limit,minimum,mediaLabel},save){
   const section=node('div',undefined,'videoMaterialClipRange');
   const row=node('div',undefined,'videoMaterialRangeControls'),start=node('input'),end=node('input');
   for(const [input,key,label] of [[start,'start','使用区間の開始（秒）'],[end,'end','使用区間の終了（秒）']]){
    input.type='number';input.min=first;input.max=last;input.step='any';input.value=values[key];input.required=true;
    input.setAttribute('aria-label',label);
    input.oninput=()=>{values[key]=input.value;rangeSave=commitRange;};
    input.onchange=()=>{clearTimeout(rangeTimer);rangeTimer=setTimeout(()=>flushRange().catch(()=>{}),300);};
    input.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();flushRange().catch(()=>{});}};
   }
   async function commitRange(){
    const from=Number(values.start),to=Number(values.end),length=to-from;
    const hasRange=values.start!==''&&values.end!==''&&Number.isFinite(length);
    const exceedsTotal=hasRange&&limit<maxClipSeconds&&length>limit+1e-8;
    if(!hasRange||from<first-1e-8||to>last+1e-8||length<minimum-1e-8||length>limit+1e-8){
     report.textContent='使用区間は '+minimum.toFixed(3).replace(/0+$/,'').replace(/\.$/,'')+'〜'+limit.toFixed(3).replace(/0+$/,'').replace(/\.$/,'')+' 秒の範囲で指定してください。';
     if(exceedsTotal)report.textContent+='（'+mediaLabel+'の合計時間は最大'+maxClipSeconds+'秒までです）';
     rangeSave=commitRange;
     throw Error(report.textContent);
    }
    try{await save(from,Math.min(limit,Math.max(minimum,length)));}
    catch(error){rangeSave=commitRange;throw error;}
   }
   const reset=button('全編に戻す',()=>{
    values.start=String(first);values.end=String(last);
    start.value=values.start;end.value=values.end;
    rangeSave=commitRange;flushRange().catch(()=>{});
   },'mutedSmall');
   reset.disabled=last-first>limit+1e-8||last-first<minimum-1e-8;
   if(reset.disabled)reset.title='素材の長さ制限内で使用区間を指定してください。';
   row.append(start,node('span','～'),end,reset);
   section.append(node('h4','使用区間（秒）'),row);detail.append(section);
  }
  function clipLimit(group,excluded){
   const used=group.items.reduce((sum,item)=>sum+(item===excluded?0:(item.frames||0)),0);
   return maxClipSeconds-used/24;
  }
  function renderPendingClip(draft,group,tools){
   tools.append(button('取り消す',()=>{rangeSave=null;clearTimeout(rangeTimer);clearPendingClip();renderMaterials();},'mutedSmall'));
   const preview=node('video',undefined,'videoMaterialPreview');
   preview.src=draft.url;preview.controls=true;preview.playsInline=true;preview.preload='metadata';
   detail.append(preview);
   const limit=clipLimit(group),minimum=draft.reference?2:5/24;
   if(draft.sourceDuration===null){
    preview.onloadedmetadata=()=>{
     if(draft!==pendingClip||!Number.isFinite(preview.duration)||preview.duration<=0)return;
     draft.sourceDuration=preview.duration;
     const original=draft.original;
     const previousStart=original?.start||0,previousEnd=original?.end??(previousStart+(original?.duration||0));
     const originalWasWhole=original&&previousStart===(original.source_offset||0)&&Math.abs(previousEnd-previousStart-original.source_duration)<1e-6;
     if(original&&!originalWasWhole&&previousEnd<=preview.duration&&previousEnd-previousStart<=limit){
      draft.start=String(previousStart);draft.end=String(previousEnd);
     }else draft.end=String(Math.min(preview.duration,limit));
     renderMaterials();
     if(Number(draft.end)-Number(draft.start)>=minimum-1e-8)applyPendingClip().catch(()=>{});
    };
    preview.onerror=()=>{report.textContent='動画を読み込めませんでした。';};
    return;
   }
   renderClipRange(draft,{first:0,last:draft.sourceDuration,limit,minimum,mediaLabel:group.title},()=>applyPendingClip());
   const description=node('textarea');description.rows=3;description.maxLength=4000;
   description.value=draft.description;description.oninput=()=>{draft.description=description.value;};
   field(detail,'補足説明（LLMへの指示・任意）',description);
  }
  function remove(group,item,index){
   const next={key:group.key,index:Math.max(0,Math.min(index,group.items.length-2))};
   const operation=group.fixed?(group.key==='source'?{action:'clear_source'}:{action:'remove_media',kind:'last_source'}):
    group.key==='references'?refOperation(scene.references.filter((_,i)=>i!==index)):
    group.key==='reference_videos'?{action:'remove_media',kind:'reference_video',asset:item.asset}:
    {action:'remove_media',kind:'guide',guide_id:guideId(item)};
   return perform([operation],next);
  }
  function renderMaterials(){
   const all=groups();
   if(pendingClip){
    const group=all.find(entry=>entry.key===pendingClip.key);
    const pending={url:pendingClip.url,pending:true};
    if(pendingClip.original){
     pendingClip.index=group.items.findIndex(item=>item.asset===pendingClip.original.asset);
     group.items=group.items.map((item,index)=>index===pendingClip.index?pending:item);
    }else{
     pendingClip.index=group.items.length;
     group.items=[...group.items,pending];
    }
   }
   if(!selected)selected={key:(all.find(group=>group.items.some(item=>item.url))||all[0]).key,index:0};
   const group=all.find(item=>item.key===selected.key)||all[0];
   selected.index=Math.max(0,Math.min(selected.index,group.items.length-1));
   const item=group.items[selected.index];
   summary.textContent=scene.title+' / '+materialSummary(scene);
   detail.querySelector('video')?.pause();
   library.replaceChildren();detail.replaceChildren();
   for(const entry of all){
    const panel=node('section',undefined,'videoMaterialGroup'),heading=node('div',undefined,'videoMaterialGroupHead'),grid=node('div',undefined,'videoMaterialGrid');
    heading.append(node('h4',entry.title));
    if(entry.limit)heading.append(node('span',entry.items.length+' / '+entry.limit,'sub'));
    entry.items.forEach((material,index)=>{
     const label=entry.fixed?entry.title:entry.prefix+' '+(index+1);
     const card=button('',async()=>{try{await flushRange();selected={key:entry.key,index};renderMaterials();}catch{}},'videoMaterialCard');
     card.setAttribute('aria-pressed',String(entry.key===group.key&&index===selected.index));
     if(material.pending&&!pendingClip.item)card.append(node('span','動画','videoMaterialCardEmpty'));
     else if(material.url){
      const image=node('img');image.src=material.pending?videoThumbnail(pendingClip.item.id):material.url+(entry.video?'&thumbnail=1':'');
      image.alt='';image.loading='lazy';card.append(image);
     }else card.append(node('span','未設定','videoMaterialCardEmpty'));
     card.append(node('span',label));grid.append(card);
    });
    if(!entry.fixed&&entry.items.length<entry.limit&&entry.key!==pendingClip?.key){
     const label=entry.video?'動画を追加':'画像を追加';
     const add=button('',()=>entry.video?chooseClip(entry):chooseImages(entry),'videoMaterialCard videoMaterialAdd');
     const icon=node('span','＋');icon.setAttribute('aria-hidden','true');
     add.append(icon,node('span',label));grid.append(add);
    }
    panel.append(heading,grid);library.append(panel);
   }
   const heading=node('div',undefined,'videoMaterialDetailHead'),tools=node('div',undefined,'videoActions');
   const label=group.fixed?group.title:group.prefix+' '+(selected.index+1);
   heading.append(node('h4',item?label+' の設定':group.title),tools);detail.append(heading);
   if(item?.pending){
    renderPendingClip(pendingClip,group,tools);return;
   }
   if(item?.url){
    const index=selected.index;
    const replace=button('変更',()=>group.video?chooseClip(group,index):chooseImages(group,index),'mutedSmall');
    replace.disabled=group.video&&!!pendingClip;tools.append(replace);
    if(!group.fixed){
     for(const [direction,arrow,title] of [[-1,'↑','前に移動'],[1,'↓','後ろに移動']]){
      const move=button(arrow,()=>perform([{action:'move_material',kind:group.key,index,direction}],{key:group.key,index:index+direction}),'mutedSmall');
      move.title=title;move.setAttribute('aria-label',title);move.disabled=index+direction<0||index+direction>=group.items.length;tools.append(move);
     }
    }
    const trash=button('',()=>remove(group,item,index),'mutedSmall');
    trash.title='素材を外す';trash.setAttribute('aria-label',trash.title);
    const trashIcon=deleteProjectButton?.querySelector('svg');
    trash.append(trashIcon?trashIcon.cloneNode(true):window.sceneLabStudio.icon('close'));tools.append(trash);
    const preview=node(group.video?'video':'img',undefined,'videoMaterialPreview');preview.src=item.url;
    if(group.video){preview.controls=true;preview.playsInline=true;preview.preload='none';preview.poster=item.url+'&thumbnail=1';}
    else preview.alt=label;
    detail.append(preview);
    if(group.key==='references'){
     const role=node('select');
     for(const [value,name] of [['character','キャラクター'],['background','背景・場所'],['clothing','衣装'],['prop','小物'],['style','画風・スタイル'],['other','その他']])role.add(new Option(name,value));
     role.value=item.role;
     role.onchange=()=>{item.role=role.value;queue('references',refOperation(scene.references));};
     field(detail,'種別',role);
    }
    if(scene.generation_mode==='guide'){
     const position=node('input');position.type='number';position.min=-(9999/24).toFixed(6);position.max=(9999/24).toFixed(6);position.step='any';position.value=Number((item.frame_idx/24).toFixed(6));
     position.oninput=()=>{if(position.value===''||!position.validity.valid)return;item.frame_idx=Math.round(position.valueAsNumber*24);queue('position:'+guideId(item),{action:'guide_position',guide_id:guideId(item),frame_idx:item.frame_idx});};
     position.onblur=()=>{if(position.value===''||!position.validity.valid)position.value=Number((item.frame_idx/24).toFixed(6));};
     field(detail,'配置位置（秒）',position);
     detail.append(node('p','0秒は先頭、負の値は末尾から数えます。','sub'));
    }
    if(group.video){
     const reference=group.key==='reference_videos';
     const first=item.source_asset?(item.source_offset||0):(item.start||0);
     const last=Number((first+(item.source_duration||item.duration)).toFixed(6));
     const values={start:String(item.start||0),end:String(item.end??Number(((item.start||0)+item.duration).toFixed(6)))};
     renderClipRange(values,{first,last,limit:clipLimit(group,item),minimum:reference?2:5/24,mediaLabel:group.title},async(start,duration)=>{
      if(start===Number(item.start||0)&&Math.abs(start+duration-Number(item.end??((item.start||0)+item.duration)))<1e-6)return;
      await mutate([{action:'clip_range',kind:reference?'reference_video':'guide_video',asset:item.asset,start,duration}]);
     });
    }
    const description=node('textarea');description.maxLength=4000;description.rows=3;description.value=item.description||'';description.placeholder='例：黒髪の人物。顔と髪型を維持する。';
    description.oninput=()=>{
     item.description=description.value;
     if(group.fixed){scene[group.description]=description.value;queue(group.description,{action:'material_fields',[group.description]:description.value});}
     else if(group.key==='references')queue('references',refOperation(scene.references));
     else if(group.key==='reference_videos')queue('description:'+item.asset,{action:'reference_video_description',asset:item.asset,description:description.value});
     else queue('description:'+guideId(item),{action:'guide_description',guide_id:guideId(item),description:description.value});
    };
    field(detail,'補足説明（LLMへの指示・任意）',description);
   }else{
    detail.append(node('p',group.fixed?'画像が設定されていません。':'左の一覧から素材を選択または追加してください。','sub videoMaterialEmpty'));
    if(group.fixed)detail.append(button('画像を選択',()=>chooseImages(group),'mutedSmall'));
   }
   if(scene.generation_mode!=='reference'){
    const fit=node('select');fit.add(new Option('余白追加（Contain）','contain'));fit.add(new Option('中央クロップ（Cover）','cover'));fit.value=scene.frame_fit||'contain';
    fit.onchange=()=>{scene.frame_fit=fit.value;queue('frame_fit',{action:'material_fields',frame_fit:fit.value});};
    field(detail,'画像の合わせ方',fit);
   }
  }
  function guardUnload(event){if(drafts.size||busy||pendingClip||rangeSave){event.preventDefault();event.returnValue='';}}
  window.addEventListener('beforeunload',guardUnload);
  modal.addEventListener('cancel',event=>{event.preventDefault();finishClose();});
  modal.addEventListener('close',()=>{clearTimeout(timer);clearTimeout(rangeTimer);detail.querySelector('video')?.pause();clearPendingClip();window.removeEventListener('beforeunload',guardUnload);},{once:true});
  renderMaterials();
 }
 if(renameProjectButton)renameProjectButton.onclick=renameProject;
 if(deleteProjectButton)deleteProjectButton.onclick=run(deleteProject);
 menu.onchange=run(async()=>{const id=menu.value;try{await load(id);}catch(error){menu.value=project?.id||'';throw error;}});
 byId('videoProjectPreview').onclick=run(preview);byId('videoProjectExport').onclick=run(exportProject);byId('videoProjectCreate').onclick=run(createProject);
 new MutationObserver(()=>{if(byId('videoStatus').textContent)status.textContent=byId('videoStatus').textContent;}).observe(byId('videoStatus'),{childList:true,characterData:true,subtree:true});
 window.addEventListener('beforeunload',event=>{if(drafts.size||saving){event.preventDefault();event.returnValue='';}});
 window.addEventListener('video-busy-change',()=>{if(deleteProjectButton)deleteProjectButton.disabled=!project||!!window.videoBusy;content.querySelectorAll('[data-project-generate]').forEach(b=>b.disabled=!!window.videoBusy||promptBusy);content.querySelectorAll('[data-prompt-create]').forEach(b=>b.disabled=!!window.videoBusy||promptBusy);content.querySelectorAll('[data-project-delete]').forEach(b=>b.disabled=project.cuts.length===1||!!window.videoBusy);});
 window.addEventListener('video-project-change',async event=>{if(!project||event.detail.project_id!==project.id)return;try{await flush();project=(await api('/api/video-project?id='+encodeURIComponent(project.id))).project;render();}catch(error){status.textContent=error.message;}});
 window.addEventListener('app-view-change',async event=>{if(event.detail!=='video'||initialized)return;initialized=true;try{const items=await refreshMenu();let id;try{id=localStorage.getItem('scenelab_video_project');}catch{}if(items.some(item=>item.id===id))await load(id);}catch(error){initialized=false;status.textContent=error.message;}});
})();
