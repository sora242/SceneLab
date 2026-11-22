(()=>{
 const el=id=>document.getElementById(id),notice=el('videoStatus');
 let source=null,pendingSource=false,polling=false,ready=false,checkSerial=0,results=new Set(),sharedState=null,videoProgressTimer=null;
 let referenceEditor;
 const presets={hair:'A single continuous shot. The camera stays completely still. A gentle breeze softly sways the character\'s hair. The character blinks once naturally. Keep the original composition and illustration style. Subtle motion only. No cuts.',smile:'A single continuous shot with a fixed camera. The character gradually gives a small, gentle smile and blinks naturally. Subtle breathing and a slight sway of the hair. Keep the original composition and illustration style. No cuts.',turn:'A single continuous shot with a fixed camera. The character slowly turns their head slightly toward the camera, then gives a gentle smile. Small, natural movement. Keep the original illustration style. No cuts.'};
 const fields=['videoMode','videoTurboVariant','videoPrompt','videoSize','videoDuration','videoSteps','videoSeed'];
 function save(){try{localStorage.setItem('scenelab_video_settings',JSON.stringify({...Object.fromEntries(fields.map(id=>[id,el(id).value])),sampling_version:'h3_turbo8'}));}catch{}}
 try{const saved=JSON.parse(localStorage.getItem('scenelab_video_settings')||'{}');for(const id of fields)if(typeof saved[id]==='string')el(id).value=saved[id];if(saved.sampling_version!=='h3_turbo8'){el('videoSteps').value='8';save();}}catch{}
 function presetText(key,mode=el('videoMode').value){return mode==='reference'?'Use <Picture 1> as a visual reference for the character and illustration style. '+presets[key].replace('Keep the original composition and illustration style.','Keep the character appearance and illustration style.'):presets[key];}
 function syncModeUI(resetSteps=false){const reference=el('videoMode').value==='reference';const variant=el('videoTurboVariant').value,steps=({'off':'20','4step':'4','8step':'8'})[variant];if(resetSteps)el('videoSteps').value=steps;el('videoModeBadge').textContent=reference?'MiniMax H3 Turbo · R2V':'MiniMax H3 Turbo · I2V';el('videoSourceTitle').textContent=reference?'1. 参照画像':'1. 開始画像';el('videoMethodHelp').textContent=reference?'画像を見た目の参考として渡し、新しい構図や動きを生成します。最初のフレームは画像に固定しません。最大9枚の画像を使用できます。':'画像を動画の最初のフレームに指定して、その状態から動かします。';el('videoTurboHint').textContent=variant==='off'?'Turbo不使用。基盤モデルで生成します。':(reference?'参照方式専用':'初期フレーム用')+'Turbo LoRA（'+steps+' Steps版）・強度1.0。';el('videoSource').alt=reference?'動画の参照画像':'動画の開始画像';if(referenceEditor){referenceEditor.root.hidden=!reference;referenceEditor.refresh();}if(source)el('videoSourceHint').textContent=reference?'この画像を見た目の参考として使います。':'この画像を動画の最初のフレームに使います。';}
 if(!el('videoPrompt').value)el('videoPrompt').value=presetText('hair');
 el('videoMode').onchange=()=>{const key=Object.keys(presets).find(k=>el('videoPrompt').value===presetText(k,'i2v')||el('videoPrompt').value===presetText(k,'reference'));const reference=el('videoMode').value==='reference';el('videoTurboVariant').value=reference?'4step':'8step';if(reference&&source)referenceEditor?.setFirst(source,el('videoSource').src);syncModeUI(true);if(key)el('videoPrompt').value=presetText(key);referenceEditor?.refresh();save();check();};
 el('videoTurboVariant').onchange=()=>{syncModeUI(true);save();check();};
 syncModeUI();
 fields.forEach(id=>el(id).addEventListener('input',save));
 document.querySelectorAll('[data-video-duration]').forEach(button=>button.onclick=()=>{el('videoDuration').value=button.dataset.videoDuration;save();});
 document.querySelectorAll('[data-video-preset]').forEach(btn=>btn.onclick=()=>{el('videoPrompt').value=presetText(btn.dataset.videoPreset);save();});
 async function api(url,body){const response=await fetch(url,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await readApiResponse(response);if(!response.ok){const error=new Error(data.error||'処理に失敗しました。');error.status=response.status;throw error;}return data;}
 function busy(value){if(value&&!window.videoBusy){sharedState=[send,directSend,consult,editSend].map(button=>[button,button.disabled]);sharedState.forEach(([button])=>button.disabled=true);startProgress('動画を生成中…','MiniMax H3');videoProgressTimer=progressTimer;}else if(!value&&window.videoBusy){sharedState?.forEach(([button,disabled])=>button.disabled=disabled);sharedState=null;if(videoProgressTimer===progressTimer)stopProgress();videoProgressTimer=null;}window.videoBusy=value;el('videoGenerate').disabled=value||pendingSource||!ready;el('videoGenerate').textContent=value?'動画を生成中…':'動画を生成';window.dispatchEvent(new Event('video-busy-change'));}
 function setSource(value,url){source=value;if(el('videoMode').value==='reference')referenceEditor?.setFirst(value,url);el('videoSource').src=url;el('videoSource').hidden=false;syncModeUI();}
 async function openVideoLastFrame(onSelect){
  const previous=document.activeElement,modal=document.createElement('dialog');modal.className='videoProjectDialog';
  const head=document.createElement('div');head.className='videoDebugHead';const title=document.createElement('h2');title.textContent='動画の最終フレームを選ぶ';
  const close=document.createElement('button');close.type='button';close.className='secondary';close.textContent='閉じる';close.onclick=()=>modal.close();head.append(title,close);
  const theme=document.createElement('select'),scenes=document.createElement('div'),grid=document.createElement('div'),state=document.createElement('p');grid.className='videoGalleryGrid';scenes.className='videoLastFrameScenes';state.className='editorHelp';state.setAttribute('role','status');
  const label=document.createElement('label');label.className='videoLabel';label.append(document.createTextNode('動画プロジェクト'),theme);
  const sceneTitle=document.createElement('h3');sceneTitle.textContent='シーン';const candidateTitle=document.createElement('h3');candidateTitle.textContent='候補（最終フレーム）';
  modal.append(head,label,sceneTitle,scenes,candidateTitle,state,grid);document.body.append(modal);modal.showModal();
  onBackdropClick(modal);
  modal.addEventListener('close',()=>{modal.remove();if(previous?.isConnected)previous.focus({preventScroll:true});},{once:true});
  let project=null,serial=0;
  function showScene(scene,index){
   grid.replaceChildren();for(const button of scenes.children)button.setAttribute('aria-pressed',String(button.dataset.sceneId===scene.id));
   state.textContent=scene.takes.length?'最終フレームのサムネイルをクリックすると、この画像を使用します。':'このシーンには生成した動画がありません。';
   for(const [n,id] of scene.takes.entries()){
    const item=project.video_items[id];if(!item)continue;
    const choice=document.createElement('button');choice.type='button';choice.className='videoGalleryChoice';choice.setAttribute('aria-label','シーン'+(index+1)+' 候補'+(n+1)+'の最終フレームを使用');
    const image=document.createElement('img');image.src='/video-source?id='+encodeURIComponent(id)+'&last=1';image.alt='シーン'+(index+1)+' 候補'+(n+1)+'の最終フレーム';image.loading='lazy';
    const caption=document.createElement('span');caption.textContent='候補 '+(n+1)+(scene.adopted_video_id===id?' · 採用中':'')+' · '+displayDateTime(item.created_at);
    choice.append(image,caption);choice.onclick=async()=>{choice.disabled=true;try{await onSelect({video_last_frame:id},image.src);modal.close();}catch(e){state.textContent=e.message;choice.disabled=false;}};grid.append(choice);
   }
  }
  async function loadTheme(){const ticket=++serial;scenes.replaceChildren();grid.replaceChildren();state.textContent='シーンを読み込んでいます…';try{const data=await api('/api/video-project?id='+encodeURIComponent(theme.value));if(ticket!==serial||!modal.isConnected)return;project=data.project;
   project.cuts.forEach((scene,index)=>{const button=document.createElement('button');button.type='button';button.className='videoLastFrameScene';button.dataset.sceneId=scene.id;button.setAttribute('aria-pressed','false');
    const id=scene.adopted_video_id||scene.takes[0];if(id){const image=document.createElement('img');image.src='/video-source?id='+encodeURIComponent(id)+'&last=1';image.alt='';image.loading='lazy';button.append(image);}
    const text=document.createElement('span');text.textContent='シーン '+(index+1)+' · '+scene.title+'（'+scene.takes.length+'候補）';button.append(text);button.onclick=()=>showScene(scene,index);scenes.append(button);
   });const index=project.cuts.findIndex(scene=>scene.takes.length);if(index>=0)showScene(project.cuts[index],index);else state.textContent='このプロジェクトには動画候補がありません。';
  }catch(e){if(ticket===serial)state.textContent=e.message;}}
  theme.onchange=loadTheme;
  try{state.textContent='動画一覧を読み込んでいます…';const data=await api('/api/video-projects');if(!modal.isConnected)return;for(const item of data.projects)theme.add(new Option(item.title,item.id));let current;try{current=localStorage.getItem('scenelab_video_project');}catch{}if(data.projects.some(p=>p.id===current))theme.value=current;if(data.projects.length)await loadTheme();else state.textContent='保存した動画プロジェクトがありません。';}catch(e){state.textContent=e.message;}
 }
 async function openVideoGallery(onSelect=null){
  const previousFocus=document.activeElement,modal=document.createElement('dialog');modal.className='videoGalleryDialog';modal.setAttribute('aria-labelledby','videoGalleryTitle');
  const head=document.createElement('div');head.className='videoDebugHead';
  const title=document.createElement('h2');title.id='videoGalleryTitle';title.textContent='画像を選ぶ';
  const close=document.createElement('button');close.className='secondary';close.type='button';close.textContent='閉じる';close.onclick=()=>modal.close();head.append(title,close);
  const actions=document.createElement('div');actions.className='videoActions';
  const refresh=document.createElement('button');refresh.className='mutedSmall';refresh.type='button';refresh.textContent='一覧を更新';
  const count=document.createElement('span');count.className='sub';
  const lastFrame=document.createElement('button');lastFrame.type='button';lastFrame.className='secondary';lastFrame.textContent='動画の最終フレーム';
  lastFrame.onclick=()=>openVideoLastFrame(async(value,url)=>{if(typeof onSelect==='function')await onSelect(value,url);else setSource(value,url);modal.close();});
  actions.append(lastFrame,refresh,count);
  const state=document.createElement('p');state.className='editorHelp';state.setAttribute('role','status');
  const grid=document.createElement('div');grid.className='videoGalleryGrid';
  modal.append(head,actions,state,grid);document.body.append(modal);
  modal.addEventListener('close',()=>{modal.remove();if(previousFocus?.isConnected)previousFocus.focus({preventScroll:true});},{once:true});
  onBackdropClick(modal);
  async function load(){
   refresh.disabled=true;state.textContent='画像一覧を読み込んでいます…';
   try{
    if(typeof galleryOrderWrite!=='undefined')await galleryOrderWrite;
    const data=await api('/api/gallery');if(!modal.isConnected)return;
    const images=[...data.images].reverse().filter(image=>image.info?.gallery_id);grid.replaceChildren();count.textContent=images.length+'枚';
    state.textContent=images.length?'画像をクリックすると動画に使う画像に設定します。':'ギャラリーに画像がありません。画像を生成・インポートするか、画像ファイルを選んでください。';
    for(const [index,image] of images.entries()){
     const id=image.info.gallery_id,meta=image.metadata||{},caption=meta.user_instruction||meta.final_prompt||meta.original_filename||'画像 '+(images.length-index);
     const choice=document.createElement('button');choice.type='button';choice.className='videoGalleryChoice';choice.setAttribute('aria-label',caption);choice.setAttribute('aria-pressed',String(source?.gallery_id===id));choice.title=caption;
     const thumbnail=document.createElement('img');thumbnail.src=image.url;thumbnail.alt='';thumbnail.loading='lazy';thumbnail.decoding='async';
     const label=document.createElement('span');label.textContent=(image.favorite?'★ ':'')+caption;
     choice.append(thumbnail,label);choice.onclick=async()=>{try{if(typeof onSelect==='function')await onSelect({gallery_id:id},image.url);else{setSource({gallery_id:id},image.url);notice.textContent='ギャラリーの画像を動画の入力に設定しました。';}modal.close();}catch(error){state.textContent=error.message;}};grid.append(choice);
    }
   }catch(error){if(modal.isConnected)state.textContent='画像一覧を取得できませんでした：'+error.message;}
   finally{refresh.disabled=false;}
  }
  refresh.onclick=load;modal.showModal();await load();
 }
 el('videoGalleryOpen').onclick=()=>openVideoGallery();

 el('videoUseSelected').onclick=()=>{if(!currentSourceInfo?.gallery_id){notice.textContent='チャットや編集画面のギャラリーで画像を選択するか、上の一覧から選んでください。';return;}const id=currentSourceInfo.gallery_id;setSource({gallery_id:id},'/gallery-image?id='+encodeURIComponent(id));};
 el('videoChooseFile').onclick=()=>el('videoFile').click();
 el('videoFile').onchange=async()=>{const file=el('videoFile').files[0];if(!file)return;pendingSource=true;busy(!!window.videoBusy);let url;try{if(file.size>20_000_000)throw new Error('画像ファイルは20MB以下にしてください。');url=URL.createObjectURL(file);const img=new Image();img.src=url;await img.decode();if(!img.naturalWidth||Math.max(img.naturalWidth,img.naturalHeight)>8192)throw new Error('画像は縦横8192px以下にしてください。');const canvas=document.createElement('canvas');canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;canvas.getContext('2d').drawImage(img,0,0);const png=canvas.toDataURL('image/png');if(png.length>26_666_700)throw new Error('PNGへの変換後に20MBを超える画像です。小さくして再度選択してください。');setSource({image_data:png},png);notice.textContent='画像を読み込みました。';}catch(e){notice.textContent=e.message;}finally{if(url)URL.revokeObjectURL(url);pendingSource=false;el('videoFile').value='';busy(!!window.videoBusy);}};
 referenceEditor=window.createVideoReferenceEditor(el('videoReferenceEditor'),{},openVideoGallery);
 referenceEditor.bind(()=>el('videoPrompt').value,()=>el('videoMode').value);
 referenceEditor.root.hidden=el('videoMode').value!=='reference';
 el('videoPrompt').addEventListener('input',()=>referenceEditor.refresh());
 document.querySelectorAll('[data-video-preset]').forEach(btn=>btn.addEventListener('click',()=>referenceEditor.refresh()));
 // Build a shareable review image locally from the saved MP4 and its own metadata.
 function videoDebugText(item){
  return `${item.model || 'MiniMax H3'}\n動画ID: ${item.id}\n方式: ${({reference:'画像・動画参照',fl2v:'開始・終了画像',guide:'画像・動画ガイド',i2v:'開始画像'}[item.generation_mode]||'開始画像')}\n作成日時: ${displayDateTime(item.created_at)}\nサイズ: ${item.width} × ${item.height}\n長さ: 約${Number(item.actual_duration).toFixed(3)}秒 / ${item.frames}フレーム / 24fps\nSeed: ${item.seed}\nSteps: ${item.steps}${item.lora?'\nLoRA: '+item.lora+' / 強度 '+item.lora_strength:''}\n\n生成プロンプト:\n${item.prompt || ''}`;
 }
 function videoDebugWait(media,event,signal){
  return new Promise((resolve,reject)=>{
   let timer;
   const cleanup=()=>{clearTimeout(timer);media.removeEventListener(event,done);media.removeEventListener('error',failed);signal.removeEventListener('abort',aborted);};
   const done=()=>{cleanup();resolve();};
   const failed=()=>{cleanup();reject(new Error('動画を読み取れませんでした。動画を再生できるか確認してください。'));};
   const aborted=()=>{cleanup();reject(new DOMException('Closed','AbortError'));};
   media.addEventListener(event,done,{once:true});media.addEventListener('error',failed,{once:true});signal.addEventListener('abort',aborted,{once:true});
   timer=setTimeout(()=>{cleanup();reject(new Error('動画の読み取りがタイムアウトしました。もう一度お試しください。'));},30000);
   if(signal.aborted)aborted();
  });
 }
 function videoDebugLines(ctx,text,width){
  const lines=[];
  for(const paragraph of String(text).replace(/\r\n?/g,'\n').split('\n')){
   let line='';
   for(const character of paragraph){
    if(line&&ctx.measureText(line+character).width>width){const space=line.lastIndexOf(' ');if(space>line.length/2){lines.push(line.slice(0,space));line=line.slice(space+1);}else{lines.push(line);line='';}}
    line+=character;
   }
   lines.push(line);
  }
  return lines;
 }
 async function showVideoDebug(item,trigger){
  const previousFocus=document.activeElement,controller=new AbortController(),signal=controller.signal;
  const modal=document.createElement('dialog');modal.className='videoDebugDialog';modal.setAttribute('aria-labelledby','videoDebugTitle');
  const head=document.createElement('div');head.className='videoDebugHead';
  const title=document.createElement('h2');title.id='videoDebugTitle';title.textContent='時刻付きコマ一覧・プロンプト';
  const close=document.createElement('button');close.type='button';close.className='secondary';close.textContent='閉じる';close.onclick=()=>modal.close();head.append(title,close);
  const hint=document.createElement('p');hint.className='sub';hint.textContent='先頭から末尾までを12コマで確認します。保存するPNGには、時刻・フレーム番号・生成時の参照画像・生成プロンプト・設定がまとめて入ります。';
  const actions=document.createElement('div');actions.className='videoActions';
  const download=document.createElement('a');download.className='secondary videoDebugDownload';download.textContent='一覧＋プロンプトをPNGで保存';download.hidden=true;download.download=item.id+'_debug.png';
  const copy=document.createElement('button');copy.className='secondary';copy.textContent='プロンプト・設定をコピー';copy.type='button';
  const state=document.createElement('p');state.className='editorHelp';state.setAttribute('role','status');state.textContent='動画を読み込んでいます…';
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(videoDebugText(item));state.textContent='プロンプト・設定をコピーしました。';}catch{state.textContent='コピーできませんでした。下のプロンプト・設定を選択してコピーしてください。';}};
  actions.append(download,copy);
  const preview=document.createElement('img');preview.className='videoDebugPreview';preview.alt='時刻付き12コマ一覧・生成プロンプト・生成設定';preview.hidden=true;
  const details=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('pre');summary.textContent='プロンプト・設定をテキストで見る';text.textContent=videoDebugText(item);details.append(summary,text);
  modal.append(head,hint,actions,state,preview,details);document.body.append(modal);
  const media=document.createElement('video');media.preload='auto';media.muted=true;media.playsInline=true;
  let objectUrl=null;
  modal.addEventListener('close',()=>{controller.abort();media.removeAttribute('src');media.load();if(objectUrl)URL.revokeObjectURL(objectUrl);modal.remove();if(previousFocus?.isConnected)previousFocus.focus({preventScroll:true});},{once:true});
  onBackdropClick(modal);
  modal.showModal();trigger.disabled=true;
  try{
   const loaded=videoDebugWait(media,'loadeddata',signal);media.src=item.url;media.load();await loaded;
   if(!Number.isFinite(media.duration)||media.duration<=0||!media.videoWidth||!media.videoHeight)throw new Error('動画の長さやサイズを取得できませんでした。');
   const count=Math.max(1,Math.min(Number(item.frames)||Math.round(media.duration*24),Math.round(media.duration*24)));
   const indices=[...new Set(Array.from({length:Math.min(12,count)},(_,i)=>Math.round(i*(count-1)/Math.max(1,Math.min(12,count)-1))))];
   const tile=320,gap=8,margin=20,rowHeight=356,gridTop=104,width=1344,rows=Math.ceil(indices.length/4);
   const canvas=document.createElement('canvas');canvas.width=width;
   let ctx=canvas.getContext('2d');if(!ctx)throw new Error('コマ一覧の画像を作成できませんでした。');
   const font='20px "Yu Gothic", "Meiryo", sans-serif';ctx.font=font;
   const promptLines=videoDebugLines(ctx,item.prompt||'',width-margin*2);
   const referenceCount=item.generation_mode==='fl2v'?2:Math.min(9,item.reference_files?.length||item.reference_count||0);
   const referenceImages=[];
   for(let i=0;i<referenceCount;i++){
    signal.throwIfAborted();state.textContent=`生成時の参照画像を読み込み中… ${i+1} / ${referenceCount}`;
    const response=await fetch('/video-source?id='+encodeURIComponent(item.id)+(item.generation_mode==='fl2v'?(i===0?'':'&end=1'):'&reference='+(i+1)),{signal});
    if(!response.ok)throw new Error('生成時の参照画像 '+(i+1)+' を読み込めませんでした。');
    const image=await createImageBitmap(await response.blob());referenceImages.push(image);
   }
   const referenceTop=gridTop+rows*rowHeight+64,referenceRows=Math.ceil(referenceCount/4);
   const promptTop=gridTop+rows*rowHeight+94+(referenceCount?48+referenceRows*rowHeight:0);canvas.height=promptTop+promptLines.length*28+28;
   ctx=canvas.getContext('2d');ctx.fillStyle='#171b22';ctx.fillRect(0,0,width,canvas.height);ctx.fillStyle='#eef3fa';ctx.font='bold 26px "Yu Gothic", "Meiryo", sans-serif';ctx.fillText('動画デバッグ — 時刻付きコマ一覧',margin,38);
   ctx.font='18px "Yu Gothic", "Meiryo", sans-serif';ctx.fillStyle='#c0ccd9';ctx.fillText(`${item.model||'MiniMax H3'} | ${item.width} × ${item.height} | 24fps | ${count} frames | ${media.duration.toFixed(3)}s`,margin,68);ctx.fillText(`${item.id} | ${displayDateTime(item.created_at)}`,margin,92);
   for(let k=0;k<indices.length;k++){
    signal.throwIfAborted();state.textContent=`コマ一覧を作成中… ${k+1} / ${indices.length}`;
    const index=indices[k],target=Math.min(index/24+0.00001,Math.max(0,media.duration-0.001));
    if(Math.abs(media.currentTime-target)>0.0001){const seeked=videoDebugWait(media,'seeked',signal);media.currentTime=target;await seeked;}
    const x=margin+(k%4)*(tile+gap),y=gridTop+Math.floor(k/4)*rowHeight,scale=Math.min(tile/media.videoWidth,tile/media.videoHeight),w=media.videoWidth*scale,h=media.videoHeight*scale;
    ctx.fillStyle='#0e1116';ctx.fillRect(x,y,tile,tile);ctx.drawImage(media,x+(tile-w)/2,y+(tile-h)/2,w,h);
    ctx.fillStyle='#eef3fa';ctx.font='18px monospace';ctx.fillText(`Frame ${String(index).padStart(3,'0')}   ${(index/24).toFixed(3)}s`,x+6,y+344);
   }
   ctx.fillStyle='#c0ccd9';ctx.font='18px "Yu Gothic", "Meiryo", sans-serif';
   ctx.fillText(`Seed: ${item.seed} | Steps: ${item.steps} | 長さ指定: ${item.duration}秒${item.lora?' | Turbo LoRA: '+item.lora_strength:''}`,margin,gridTop+rows*rowHeight+32);
   if(referenceCount){
    ctx.fillStyle='#eef3fa';ctx.font='bold '+font;ctx.fillText(item.generation_mode==='reference'?'生成時の参照画像（Picture順）':item.generation_mode==='fl2v'?'生成時の開始・終了画像':'生成時の開始画像',margin,referenceTop);
    referenceImages.forEach((image,i)=>{
     const x=margin+(i%4)*(tile+gap),y=referenceTop+18+Math.floor(i/4)*rowHeight,scale=Math.min(tile/image.width,tile/image.height),w=image.width*scale,h=image.height*scale;
     ctx.fillStyle='#0e1116';ctx.fillRect(x,y,tile,tile);ctx.drawImage(image,x+(tile-w)/2,y+(tile-h)/2,w,h);
     ctx.fillStyle='#eef3fa';ctx.font='18px monospace';ctx.fillText(item.generation_mode==='reference'?'Picture '+(i+1):item.generation_mode==='fl2v'?(i===0?'Picture 1 - Initial frame':'Picture 2 - Final frame'):'Initial frame',x+6,y+344);image.close();
    });
   }
   ctx.fillStyle='#eef3fa';ctx.font='bold '+font;ctx.fillText('生成プロンプト',margin,promptTop-26);ctx.font=font;
   promptLines.forEach((line,i)=>ctx.fillText(line,margin,promptTop+i*28));
   const blob=await new Promise((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error('PNGを作成できませんでした。')),'image/png'));
   signal.throwIfAborted();objectUrl=URL.createObjectURL(blob);preview.src=objectUrl;preview.hidden=false;download.href=objectUrl;download.hidden=false;state.textContent='コマ一覧・生成時の参照画像・プロンプトをまとめました。PNGをAIに添付して確認できます。';
  }catch(error){if(!signal.aborted)state.textContent='コマ一覧を作成できませんでした：'+error.message;}
  finally{media.removeAttribute('src');media.load();trigger.disabled=false;}
 }

 function render(item){if(results.has(item.id))return;results.add(item.id);el('videoEmpty').hidden=true;const card=document.createElement('article');card.className='videoResult';const v=document.createElement('video');v.controls=true;v.preload='none';v.src=item.url;const text=document.createElement('p');text.className='sub';text.textContent=`${displayDateTime(item.created_at)} ｜ ${item.width} × ${item.height} ｜ 約${item.actual_duration.toFixed(2)}秒`;const links=document.createElement('div');links.className='videoActions';for(const [label,url,filename] of [['動画を保存',item.url,item.id+'.mp4'],[item.generation_mode==='reference'?'参照画像を保存':'開始画像を保存','/video-source?id='+item.id,item.id+'.png']]){const a=document.createElement('a');a.textContent=label;a.href=url;a.download=filename;links.append(a);}const debug=document.createElement('button');debug.type='button';debug.className='mutedSmall';debug.textContent='コマ一覧・プロンプトを見る';debug.onclick=()=>showVideoDebug(item,debug);links.append(debug);const details=document.createElement('details'),summary=document.createElement('summary'),pre=document.createElement('pre');summary.textContent='プロンプト・生成設定';pre.textContent=item.prompt+`\n\nSeed: ${item.seed}\nSteps: ${item.steps}\n長さ指定: ${item.duration}秒 / ${item.frames}フレーム`;details.append(summary,pre);card.append(v,text,links,details);el('videoResults').prepend(card);}
 async function check(){const ticket=++checkSerial,mode=el('videoMode').value,variant=el('videoTurboVariant').value;ready=false;busy(!!window.videoBusy);el('videoCheck').disabled=true;el('videoReadiness').textContent='選択中の方式を確認しています…';try{const data=await api('/api/video/status?mode='+encodeURIComponent(mode)+'&variant='+encodeURIComponent(variant));if(ticket!==checkSerial)return;ready=data.ready;el('videoReadiness').textContent=data.ready?'選択中の方式に必要なノードとモデルが揃っています。':'準備が必要です。\n'+(data.missing_nodes.length?'必要ノード：'+data.missing_nodes.join(', ')+'\n':'')+(data.missing_files.length?'必要モデル：'+data.missing_files.join(', '):'');}catch(e){if(ticket===checkSerial)el('videoReadiness').textContent='ComfyUIに接続できません。設定の接続先と起動状態を確認してください。 '+e.message;}finally{if(ticket===checkSerial){el('videoCheck').disabled=false;busy(!!window.videoBusy);}}}
 el('videoCheck').onclick=check;
 async function poll(id){if(polling)return;polling=true;busy(true);try{for(;;){let data;try{data=await api('/api/video/job?id='+encodeURIComponent(id));}catch(e){if(e.status===400||e.status===404){notice.textContent='生成処理を確認できません。SceneLabを再起動した場合は保存済み動画とComfyUIのキューを確認してください。';break;}notice.textContent='状態を確認できません。接続が戻るまで再確認します。 '+e.message;await new Promise(r=>setTimeout(r,5000));continue;}notice.textContent=data.stage;if(videoProgressTimer===progressTimer)updateProgress(data.stage,'MiniMax H3');if(data.status==='completed'){render(data.video);if(data.project_warning)notice.textContent+=' '+data.project_warning;window.dispatchEvent(new CustomEvent('video-project-change',{detail:{project_id:data.video.project_id}}));notifyImageCompletion('動画の生成が完了しました。');break;}if(data.status==='error'){notice.textContent='生成エラー：'+data.error;break;}await new Promise(r=>setTimeout(r,2000));}}finally{polling=false;busy(false);}}
 el('videoGenerate').onclick=async()=>{if(window.videoBusy||pendingSource)return;if(send.disabled||progressTimer!==null||window.explorationBusy||window.inspirationBusy||window.galleryImportBusy){notice.textContent='実行中の処理が終わってから生成してください。';return;}if(!source&&!(el('videoMode').value==='reference'&&referenceEditor.values().references.length)){notice.textContent='動画に使う画像を選んでください。';return;}if(!el('videoPrompt').value.trim()){notice.textContent='動きを入力してください。';return;}for(const id of ['videoDuration','videoSteps'])if(!el(id).reportValidity())return;busy(true);notice.textContent='生成を開始しています…';try{save();const [width,height]=el('videoSize').value.split(',').map(Number);const data=await api('/api/video/generate',{...source,...(el('videoMode').value==='reference'?(()=>{const v=referenceEditor.values();if(!v.references.length)delete v.references;return v;})():{}),generation_mode:el('videoMode').value,turbo_variant:el('videoTurboVariant').value,prompt:el('videoPrompt').value,width,height,duration:el('videoDuration').value,steps:el('videoSteps').value,seed:el('videoSeed').value.trim()});poll(data.id);}catch(e){notice.textContent='生成エラー：'+e.message;busy(false);}};
 window.sceneLabVideo={
  referenceEditor:window.createVideoReferenceEditor,
  currentSource:()=>source?{source:{...source},url:el('videoSource').src}:null,
  currentSettings:()=>{const [width,height]=el('videoSize').value.split(',').map(Number);return {width,height,generation_mode:el('videoMode').value,turbo_variant:el('videoTurboVariant').value,duration:el('videoDuration').value,steps:el('videoSteps').value,seed:el('videoSeed').value.trim()};},
  pickGallery:openVideoGallery,
  debug:showVideoDebug,
  openEditor:image=>{addImages([image]);selectAsSource(image.info,image.url,null,true);},
  generateCut:async(project,cut,confirmPromptChanges=false)=>{
   if(window.videoBusy||send.disabled||progressTimer!==null||window.explorationBusy||window.inspirationBusy||window.galleryImportBusy)throw new Error('実行中の処理が終わってから生成してください。');
   busy(true);notice.textContent='シーンの動画を生成しています…';
   try{const data=await api('/api/video/generate',{project_id:project.id,cut_id:cut.id,confirm_prompt_changes:confirmPromptChanges,frame_fit:cut.frame_fit||'contain',sampler_name:cut.sampler_name||'',scheduler:cut.scheduler||'',generation_mode:cut.generation_mode||'i2v',turbo_variant:cut.turbo_variant||((cut.generation_mode||'i2v')==='reference'?'4step':'8step'),project_source:{project_id:project.id,cut_id:cut.id},last_source:cut.last_source_id?{project_source:{project_id:project.id,asset:cut.last_source_id}}:null,reference_videos:cut.reference_videos||[],guides:cut.guides||[],...(cut.references?.length?{references:cut.references}:{}),scene_context:cut.scene_context||'',prompt_override:cut.prompt_override||'',motion_request:cut.motion_request||'',source_id:cut.source_id||null,last_source_id:cut.last_source_id||null,first_frame_description:cut.first_frame_description||'',last_frame_description:cut.last_frame_description||'',prompt_shot_count:cut.prompt_shot_count||'',llm_prompt_source:cut.llm_prompt_source||null,prompt:cut.prompt,width:cut.width,height:cut.height,duration:cut.duration,steps:cut.steps,seed:cut.seed});window.dispatchEvent(new CustomEvent('video-project-change',{detail:{project_id:project.id}}));poll(data.id);return data;}
   catch(error){busy(false);throw error;}
  }
 };
 el('videoTab').onclick=()=>showView('video');
 let initialized=false;
 window.addEventListener('app-view-change',async event=>{if(event.detail!=='video')return;if(initialized)return;initialized=true;check();try{const data=await api('/api/videos');for(const item of [...data.videos].reverse())render(item);if(data.active?.status==='running')poll(data.active.id);else if(data.active?.status==='error')notice.textContent='前回の生成エラー：'+data.active.error;}catch(e){notice.textContent=e.message;initialized=false;}});
 busy(false);
})();
