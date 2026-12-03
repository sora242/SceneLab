import shutil,subprocess,unittest
from pathlib import Path
class GallerySideDeleteTests(unittest.TestCase):
 def test_selection_order_confirmation_and_anchor_safety(self):
  if not shutil.which('node'):self.skipTest('Node.js unavailable')
  source=(Path(__file__).resolve().parents[1]/'app/gallery_select_delete.js').read_text(encoding='utf-8')
  script=r"""
const assert=require('assert');const created=[],events={};let approved=false,confirmation,requests=[];
function element(){const e={dataset:{},children:[],classList:{toggle(){}},append(...items){this.children.push(...items)},before(){},setAttribute(){},addEventListener(){}};created.push(e);return e;}
const cleanup=element();cleanup.id='deleteNonFavorites';
const document={getElementById:id=>created.find(e=>e.id===id),createElement:()=>element(),head:{append(){}}};
const window={addEventListener:(name,fn)=>events[name]=fn,dispatchEvent(){}};const MutationObserver=class{observe(){}};const CustomEvent=class{};
let thumbs=['a','b','c'].map(id=>({dataset:{galleryId:id},classList:{toggle(){}},remove(){thumbs=thumbs.filter(t=>t!==this)}}));
const gallery={before(){},classList:{toggle(){}},querySelectorAll:()=>thumbs,addEventListener(){}};
const galleryItems=new Map(['a','b','c'].map(id=>[id,{favorite:id==='c'}]));let currentSourceInfo=null,totalImages=3,promptModalItem=null;
const galleryCount={},emptyGallery={style:{}},status={};const refreshGalleryCopyButtons=()=>{};const clearSelectedIfDeleted=id=>{if(currentSourceInfo?.gallery_id===id)currentSourceInfo=null};const closePromptModal=()=>{};
const appConfirm=async(message,options)=>{confirmation={message,options};return approved};const fetch=async(url,body)=>{requests.push(JSON.parse(body.body).gallery_id);return {ok:true}};const readApiResponse=async()=>({});
"""+source+r"""
(async()=>{const right=document.getElementById('deleteGalleryRight'),left=document.getElementById('deleteGalleryLeft');assert(right.disabled&&left.disabled);
currentSourceInfo={gallery_id:'b'};events['studio-image-selection']();assert(!right.disabled&&!left.disabled);
await right.onclick();assert(confirmation.options.warning.includes('1'));assert.equal(requests.length,0);
thumbs=[thumbs[2],thumbs[1],thumbs[0]];approved=true;await right.onclick();assert.deepEqual(requests,['a']);assert(galleryItems.has('b'));assert(galleryItems.has('c'));assert(right.disabled&&!left.disabled);
await left.onclick();assert.deepEqual(requests,['a','c']);assert.equal(currentSourceInfo.gallery_id,'b');assert.equal(totalImages,1);assert(confirmation.options.warning.includes('1'));assert(right.disabled&&left.disabled);
currentSourceInfo=null;events['studio-image-selection']();assert(right.disabled&&left.disabled);console.log('No selection, cancellation, favorites, DOM order and selected-image exclusion verified.');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
  result=subprocess.run(['node','-e',script],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
