import base64,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video
import video_projects as projects
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')

class ReferenceVideoTests(unittest.TestCase):
 def test_reference_uses_its_checkpoint_lora_and_reference_socket(self):
  cfg=video.settings({'generation_mode':'reference','prompt':'Walk slowly.'})
  wf=video.build(cfg,'ref.png')
  self.assertEqual(cfg['steps'],4)
  self.assertIn('ref2va',wf['1']['inputs']['unet_name'])
  self.assertEqual(wf['16']['inputs']['lora_name'],video.REFERENCE_LORA)
  self.assertEqual(wf['6']['class_type'],'MiniMaxH3ReferenceToVideo')
  self.assertNotIn('first_frame',wf['6']['inputs'])
  self.assertEqual(wf['6']['inputs']['ref_images.ref_image_0'],['5',0])
  self.assertEqual(wf['6']['inputs']['vae'],['3',0])
  self.assertEqual(wf['6']['inputs']['audio_vae'],['4',0])
  self.assertEqual(wf['6']['inputs']['ref_image_size'],'match')
  self.assertEqual(wf['10']['inputs']['steps'],4)
  self.assertEqual(wf['8']['inputs']['model'],['16',0])
  self.assertEqual(cfg['prompt'],'Walk slowly.')
  self.assertEqual(cfg['user_prompt'],'Walk slowly.')

 def test_initial_frame_four_step_variant_uses_its_own_lora(self):
  cfg=video.settings({'generation_mode':'i2v','turbo_variant':'4step','prompt':'Blink once.'})
  wf=video.build(cfg,'source.png')
  self.assertEqual(cfg['steps'],4)
  self.assertEqual(cfg['lora'],video.I2V_FOUR_STEP_LORA)
  self.assertEqual(wf['16']['inputs']['lora_name'],video.I2V_FOUR_STEP_LORA)
  self.assertEqual(wf['6']['class_type'],'MiniMaxH3ImageToVideo')
  with self.assertRaises(ValueError):video.settings({'generation_mode':'reference','turbo_variant':'6step','prompt':'test'})

 def test_reference_eight_step_selects_ref2v_model_and_readiness_file(self):
  cfg=video.settings({'generation_mode':'reference','turbo_variant':'8step','prompt':'Walk slowly.'})
  workflow=video.build(cfg,'ref.png')
  self.assertEqual(cfg['steps'],8)
  self.assertIn('ref2va',workflow['1']['inputs']['unet_name'])
  self.assertEqual(workflow['6']['class_type'],'MiniMaxH3ReferenceToVideo')
  self.assertEqual(workflow['16']['inputs']['lora_name'],video.REFERENCE_EIGHT_STEP_LORA)
  self.assertEqual(workflow['10']['inputs']['steps'],8)
  self.assertEqual(workflow['10']['inputs']['scheduler'],'simple')
  self.assertEqual(workflow['9']['inputs']['sampler_name'],'euler')
  self.assertEqual(video.mode_config('reference','8step')['files']['turbo_lora'][2],video.REFERENCE_EIGHT_STEP_LORA)
  cut=projects.new_cut(1,{'generation_mode':'reference','turbo_variant':'8step'})
  self.assertEqual((cut['turbo_variant'],cut['steps']),('8step',8))

 def test_off_variant_uses_the_base_model_without_a_lora(self):
  for mode in ('i2v','reference'):
   cfg=video.settings({'generation_mode':mode,'turbo_variant':'off','prompt':'Move.'})
   graph=video.build(cfg,'image.png')
   self.assertEqual(cfg['steps'],20)
   self.assertEqual(cfg['lora'],'')
   self.assertNotIn('16',graph)
   self.assertEqual(graph['8']['inputs']['model'],['1',0])
   self.assertEqual(graph['10']['inputs']['model'],['1',0])
   self.assertNotIn('turbo_lora',video.mode_config(mode,'off')['files'])

 def test_configured_model_reaches_the_workflow_and_readiness(self):
  with tempfile.TemporaryDirectory() as folder,patch.object(video,'MODEL_SETTINGS_FILE',Path(folder)/'models.json'):
   info={'UNETLoader':{'input':{'required':{'unet_name':[['my-ref2va.safetensors']]}}}}
   video.save_model_settings({'key':'ref2v_model','filename':'my-ref2va.safetensors'},info)
   cfg=video.settings({'generation_mode':'reference','turbo_variant':'off','prompt':'Move.'})
   self.assertEqual(video.build(cfg,'image.png')['1']['inputs']['unet_name'],'my-ref2va.safetensors')
   self.assertEqual(video.model_settings(info)['fields']['ref2v_model']['value'],'my-ref2va.safetensors')
   self.assertNotIn('my-ref2va.safetensors',video.model_settings(info)['checks']['reference']['off']['missing_files'])

 def test_explicit_reference_prompt_is_not_prefixed_twice(self):
  prompt='Use the character in <Picture 1>. Turn around.'
  cfg=video.settings({'generation_mode':'reference','prompt':prompt})
  self.assertEqual(cfg['prompt'],prompt)
  with self.assertRaises(ValueError):video.settings({'generation_mode':'unknown','prompt':'test'})

 def test_initial_frame_mode_remains_eight_step_and_unchanged_prompt(self):
  cfg=video.settings({'prompt':'Blink once.'});wf=video.build(cfg,'source.png')
  self.assertEqual(cfg['generation_mode'],'i2v')
  self.assertEqual(cfg['prompt'],'Blink once.')
  self.assertEqual(cfg['steps'],8)
  self.assertEqual(wf['6']['class_type'],'MiniMaxH3ImageToVideo')
  self.assertEqual(wf['6']['inputs']['first_frame'],['5',0])
  self.assertEqual(wf['16']['inputs']['lora_name'],video.TURBO_LORA)

 def test_missing_reference_files_do_not_block_initial_frame_mode(self):
  import json
  info={}
  for name in ['video_minimax_h3_i2v.json','video_minimax_h3_reference.json']:
   for node in json.loads((video.HERE/'workflows'/name).read_bytes()).values():
    info.setdefault(node['class_type'],{'input':{'required':{}}})
  info['MiniMaxH3SigmaShift']={'input':{'required':{}}}
  for loader,field,name in video.FILES.values():
   options=info[loader]['input']['required'].setdefault(field,[[]])[0]
   options.append(name)
  bridge={'comfy_url':lambda:'http://localhost:8188','http_json':lambda *a,**k:info}
  self.assertTrue(video.status(bridge,'i2v','8step')['ready'])
  self.assertIn(video.I2V_FOUR_STEP_LORA,video.status(bridge,'i2v','4step')['missing_files'])
  info.update({name:{'input':{'required':{}}} for name in ['LoadVideo','GetVideoComponents']})
  reference=video.status(bridge,'reference','4step')
  self.assertEqual(reference['missing_nodes'],[])
  self.assertIn(video.REFERENCE_LORA,reference['missing_files'])

 def test_project_remembers_mode_and_keeps_user_prompt(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(projects,'DATA',Path(tmp)):
   p=projects.create({'title':'参照動画テスト'},{'get_previous_image_bytes':lambda _:PNG})
   cid=p['cuts'][0]['id'];pid=p['id']
   result=projects.change({'project_id':pid,'cut_id':cid,'action':'edit','patch':{'generation_mode':'reference','turbo_variant':'4step','steps':4,'prompt':'Smile gently.'}}, {})['project']
   self.assertEqual(result['cuts'][0]['generation_mode'],'reference')
   result=projects.change({'project_id':pid,'cut_id':cid,'action':'references','references':[{'image_data':'data:image/png;base64,'+base64.b64encode(PNG).decode(),'role':'character','description':'A person','retention':''}]}, {})['project']
   cfg=video.settings({**result['cuts'][0],'seed':''})
   projects.prepare_generation(pid,cid,cfg,PNG)
   cut=projects.get(pid)['cuts'][0]
   self.assertEqual(cut['generation_mode'],'reference')
   self.assertEqual(cut['prompt'],'Smile gently.')
   self.assertEqual(cut['steps'],4)

if __name__=='__main__':unittest.main()
