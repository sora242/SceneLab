import copy,io,json,sys,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from contextlib import nullcontext
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import app
import test_direct_edit as direct
class GenerationSnapshotTests(unittest.TestCase):
 def test_chat_repeats_use_original_model_character_size_and_prompt(self):
  case=direct.DirectEditTests();character={'id':'first','name':'First','images':[]}
  for action in ('generate','direct'):
   character['name']='First'
   with patch.dict(app.REQUEST_REPLIES,{},clear=True),patch.dict(app.REQUEST_STAGES,{},clear=True),patch.object(app,'get_character',return_value=character):
    refs=[{'role':'style','image_data':'data:image/png;base64,cGl4ZWxz'}]
    body={'from_edit':False,'chat_action':action,'direct_prompt':'original direct','generation_model':'original-model','selected_character_id':'first','width':640,'height':832,'history':[{'role':'user','content':'original request'}],'image_references':refs,'progress_id':'frozen-test'}
    replies,errors,llm,first=case.request(body);self.assertEqual(errors,[]);self.assertEqual(llm.call_count,action!='direct')
    original=copy.deepcopy(first.call_args.args);character['name']='Changed outside'
    handler=object.__new__(app.Handler);handler.path='/api/generate-from-prompt'
    changed={'image_batch_id':'frozen-test','model':'inspire-model','selected_character_id':'second','width':1024,'height':1024,'prompt':'wrong prompt','image_references':[]}
    raw=json.dumps(changed).encode();handler.headers={'Content-Length':str(len(raw))};handler.rfile=io.BytesIO(raw);handler.send_bytes=Mock();handler.send_exception=Mock()
    token=app.IMAGE_PROMPT.set(None)
    try:
     with patch.object(app,'generate_image',return_value={'filename':'next.png'}) as generated,patch.object(app,'save_gallery_image',return_value={'url':'/gallery-image?id=next'}),patch.object(app,'call_llm') as repeat_llm,patch.object(app,'get_character',side_effect=AssertionError('Must use saved character')):
      handler.handle_post();handler.send_exception.assert_not_called();repeat_llm.assert_not_called()
      self.assertEqual(generated.call_args.args[0],original[0]);self.assertEqual(generated.call_args.args[1:3],(640,832));self.assertEqual(generated.call_args.args[9],'original-model')
      self.assertEqual(generated.call_args.args[8]['name'],original[8]['name']);self.assertEqual(generated.call_args.kwargs['image_references'],refs)
      self.assertEqual(generated.call_args.kwargs['profile_override'],{'backend':'qwen21'})
    finally:app.IMAGE_PROMPT.reset(token)
 def test_client_captures_controls_before_waiting_for_saves(self):
  import shutil,subprocess
  if not shutil.which('node'):self.skipTest('Node.js unavailable')
  source=(Path(__file__).resolve().parents[1]/'app/app.py').read_text(encoding='utf-8')
  a=source.index("async function submit(fromEdit=false,chatAction='generate'){")
  b=source.index(' if(!fromEdit)saveImageSize();',a)
  prefix=source[a:b].replace('async function submit(','async function snapshotForTest(',1)
  script=r"""
const assert=require('assert');let selectedCharacterId='original-character';const references=[{description:'original reference'}];const chatHistory=[],editHistory=[];const add=()=>{},send={disabled:false},currentSourceInfo={gallery_id:'original-source'},status={};
const input={value:'original prompt'},editInput={value:'edit prompt'},generationModel={value:'original-model',selectedOptions:[{text:'Original'}]},editModel={value:'edit-model',selectedOptions:[{text:'Edit'}]},widthInput={value:640},heightInput={value:832},editStrength={value:.7};
const snapDim=input=>input.value,syncStrength=x=>x,getCount=()=>3,usesEditRectangle=()=>false;const window={imageReferenceSettings:()=>({image_references:references}),flushParameterSaves:async()=>{generationModel.value='inspire-model';selectedCharacterId='other-character';references[0].description='changed';widthInput.value=1024;input.value='changed prompt';}};
"""+prefix+r"""
 return {initial,text,count,width,height};}
(async()=>{const value=await snapshotForTest();assert.equal(value.initial.generation_model,'original-model');assert.equal(value.initial.character_id,'original-character');assert.equal(value.initial.references.image_references[0].description,'original reference');assert.equal(value.width,640);assert.equal(value.text,'original prompt');console.log('Before-await control snapshot verified');})().catch(e=>{console.error(e);process.exitCode=1});
"""
  result=subprocess.run(['node','-e',script],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
 def test_explore_and_inspire_freeze_profiles_per_batch(self):
  for mode in ('explore','inspire'):
   profile={'backend':'qwen21','capabilities':{'edit':True},'seed':None,'sampling':{'cfg':1},'image_modifiers':{'keywords':'original'}}
   calls=[]
   def render(*args):calls.append(copy.deepcopy(args));return {'filename':'image.png'}
   token=app.IMAGE_PROMPT.set(None)
   try:
    with patch.dict(app.MODE_IMAGE_BATCHES,{},clear=True),patch.object(app.model_registry,'get',side_effect=lambda *args:copy.deepcopy(profile)) as get,patch.object(app.model_registry,'ensure_ready'),patch.object(app,'image_resources',return_value=nullcontext()),patch.object(app,'generate_qwen_image',side_effect=render):
     with app.mode_image_batch(mode,'session','group1'):app.generate_image('one',640,640,'new',character={'name':'First'},model='model',parameter_mode=mode)
     profile['sampling']['cfg']=9;profile['image_modifiers']['keywords']='changed'
     with app.mode_image_batch(mode,'session','group1'):app.generate_image('two',640,640,'new',character={'name':'Other'},model='model',parameter_mode=mode)
     self.assertEqual(get.call_count,1);self.assertEqual(calls[1][8]['sampling']['cfg'],1);self.assertEqual(calls[1][8]['image_modifiers']['keywords'],'original');self.assertEqual(calls[1][7]['name'],'First')
     with app.mode_image_batch(mode,'session','group2'):app.generate_image('three',640,640,'new',character={'name':'Other'},model='model',parameter_mode=mode)
     self.assertEqual(get.call_count,2);self.assertEqual(calls[2][8]['sampling']['cfg'],9)
   finally:app.IMAGE_PROMPT.reset(token)
