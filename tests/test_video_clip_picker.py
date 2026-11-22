import shutil,subprocess,unittest
from pathlib import Path
class ClipPickerTests(unittest.TestCase):
 def test_scene_candidate_playback_and_selection(self):
  if not shutil.which('node'):self.skipTest('Node.js unavailable')
  js=(Path(__file__).resolve().parents[1]/'app/video_projects.js').read_text(encoding='utf-8')
  source=js[js.index(' async function editVideoClip('):js.index(' function syncSceneLabels')]
  script=r"""
const assert=require('assert');let modal,saved;const requests=[];
function node(tag,text,cls){const e={tag,textContent:text||'',className:cls||'',children:[],dataset:{},style:{},value:'',files:[],isConnected:true,events:{},classList:{add(){}},append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},add(x){this.children.push(x)},setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]},pause(){this.paused=true},load(){},reportValidity(){return true},addEventListener(k,f){this.events[k]=f},close(){this.isConnected=false;this.events.close?.()},querySelector(selector){if(selector==='.videoDebugHead button')return this.querySelector('.videoDebugHead').querySelector('button');return this.querySelectorAll(selector)[0]},querySelectorAll(selector){const all=this.children.flatMap(c=>[c,...c.querySelectorAll?.('*')||[]]);if(selector==='*')return all;if(selector==='video'||selector==='button')return all.filter(c=>c.tag===selector);if(selector==='.videoDebugHead')return all.filter(c=>c.className==='videoDebugHead');if(selector==='[data-video-choice]')return all.filter(c=>c.dataset?.videoChoice);return []}};return e;}
const dialog=()=>{modal=node('dialog');const head=node('div','','videoDebugHead');head.append(node('button','閉じる'));modal.append(head);return modal;};const button=(label,action,cls)=>{const e=node('button',label,cls);e.onclick=action;return e};const field=(host,label,input)=>{input.label=label;host.append(input)};const run=f=>f;const flush=async()=>{};const displayDateTime=x=>x;global.Option=function(label,value){return {textContent:label,value}};
const item=id=>({id,url:id+'.mp4',created_at:'now',actual_duration:6});const project={id:'theme',title:'Current theme',cuts:[{id:'s1',title:'First',takes:['a','b'],adopted_video_id:'a'},{id:'s2',title:'Second',takes:['c']}],video_items:{a:item('a'),b:item('b'),c:item('c')}};
const api=async path=>{requests.push(path);if(path==='/api/video-projects')return {projects:[{id:'theme',title:'Current theme'}]};throw Error('Unexpected API '+path)};
const stageClip=body=>{saved=body};
const videoThumbnail=id=>'/video-source?id='+id+'&first=1';
"""+source+r"""
(async()=>{await editVideoClip({id:'destination'},'reference_video',stageClip);
const picker=modal,all=picker.querySelectorAll('*'),cards=all.filter(e=>e.className.split(' ').includes('videoClipCandidate')),scenes=all.filter(e=>e.className==='videoClipScene');assert.equal(cards.length,3);assert.equal(scenes.length,2);
const videos=picker.querySelectorAll('video');assert(videos.every(v=>v.controls&&v.preload==='none'));assert(videos[0].poster.includes('id=a'));
videos[0].onplay();assert(videos[1].paused);
const confirm=all.find(e=>e.textContent==='決定');assert(confirm.disabled);assert(!all.some(e=>e.tag==='input'));
await cards[1].children.find(e=>e.tag==='button').onclick();assert(!confirm.disabled);assert.equal(modal,picker);
assert.equal(saved,undefined);await confirm.onclick();assert.equal(modal,picker);assert.equal(saved.id,'b');assert.deepEqual(requests,[]);assert(videos.every(v=>v.paused));console.log('Shared picker, confirmation and clip settings OK');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
  result=subprocess.run(['node','-e',script],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
