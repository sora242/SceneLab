import base64,json,re,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video_prompt as vp, video_projects as projects,video
PNG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII='
from h3_prompt_fixture import use_official_fixture

class FL2VPromptTests(unittest.TestCase):
 def setUp(self):
  use_official_fixture(self)
 def setup_scene(self):
  p=projects.create({'title':'FL2V','settings':{'generation_mode':'fl2v'}},{})
  ids={'project_id':p['id'],'cut_id':p['cuts'][0]['id']}
  projects.change({**ids,'action':'source','source':{'image_data':PNG}},{})
  projects.change({**ids,'action':'last_source','source':{'image_data':PNG}},{})
  p=projects.change({**ids,'action':'edit','patch':{'duration':6,'motion_request':'同じ女性がゆっくり振り返る。カメラは固定。人物と画風を維持する。','first_frame_description':'女性が正面を向いて立っている開始画像。','last_frame_description':'同じ女性が後ろを向いている終了画像。','prompt_shot_count':1}},{})['project']
  c=p['cuts'][0]
  return ids,c,{**ids,'generation_mode':'fl2v','duration':6,'shot_count':1,'request':c['motion_request'],'first_frame_description':c['first_frame_description'],'last_frame_description':c['last_frame_description'],'first_source':{'project_source':{'project_id':p['id'],'asset':c['source_id']}},'last_source':{'project_source':{'project_id':p['id'],'asset':c['last_source_id']}}}
 def example(self):
  text=(vp.ROOT/'fl2v/examples.md').read_text(encoding='utf-8')
  return text[text.index('How the reference pictures'):text.index('## FL2V / 8 seconds')].strip()
 def test_system_uses_fl2v_skill_and_shared_files_only(self):
  system=vp.system_prompt('fl2v')
  for path in ['fl2v/SKILL.md','fl2v/examples.md',*vp.OFFICIAL,'common/motion.md','common/camera.md','common/multi-shot.md']:
   self.assertIn(((vp.OFFICIAL_ROOT if path in vp.OFFICIAL else vp.ROOT)/path).read_text(encoding='utf-8'),system)
  self.assertNotIn((vp.ROOT/'i2v/SKILL.md').read_text(encoding='utf-8'),system)
  self.assertNotIn('{{',system)
 def test_capture_json_apply_and_warn_on_endpoint_changes(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   ids,c,body=self.setup_scene();llm=Mock(return_value=self.example())
   result=vp.generate(body,{'llm_text':llm});llm.assert_called_once()
   user=json.loads(llm.call_args.args[0][1]['content'])
   self.assertEqual(user,{'mode':'FL2V','duration_seconds':6,'shot_count':1,'first_frame':{'picture':1,'description':body['first_frame_description']},'last_frame':{'picture':2,'description':body['last_frame_description']},'request':body['request']})
   self.assertEqual(result['warnings'],[])
   c=projects.change({**body,'action':'apply_prompt','prompt':result['prompt']},{})['project']['cuts'][0]
   self.assertEqual(video.prompt_warnings(c),[])
   self.assertTrue(video.prompt_warnings({**c,'last_frame_description':'Changed'}))
   with self.assertRaises(ValueError):projects.change({**body,'action':'apply_prompt','last_frame_description':'Changed','prompt':result['prompt']},{})
 def test_missing_endpoint_does_not_call_llm(self):
  llm=Mock()
  with self.assertRaises(ValueError):vp.generate({'generation_mode':'fl2v','duration':6,'request':'Turn'},{'llm_text':llm})
  llm.assert_not_called()
 def test_fl2v_bad_alignment_is_warning_only_and_i2v_warnings_remain(self):
  user={'mode':'FL2V','duration_seconds':6}
  self.assertTrue(vp.output_warnings(self.example().replace('6.00-second','8.00-second'),user))
  i2v=vp.FIRST_LINE+'\n\nintegrated_multimodal_description: [Shot 1] Wave.\n\noverall_soundscape: N/A\n\nnon_diegetic_music: N/A'
  user={'mode':'I2V','duration_seconds':6}
  self.assertEqual(vp.output_warnings(i2v,user),[])
  for output in [i2v.replace('overall_soundscape:','unknown:'),i2v.replace('[Shot 1]','[Shot 2]'),i2v.replace('Wave.','Use <Picture 2>.'),i2v.replace('Wave.','Wave. [Shot 2] At 00:08.000, stop.')]:
   self.assertTrue(vp.output_warnings(output,user))

 def test_actual_generation_payload_preserves_fl2v_provenance_after_regeneration(self):
  import shutil,subprocess
  if not shutil.which('node'):self.skipTest('Node.js is unavailable')
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   ids,c,body=self.setup_scene()
   projects.change({**ids,'action':'edit','patch':{'duration':8}},{})
   body['duration']=8
   prompt=self.example().replace('6.00-second','8.00-second')
   c=projects.change({**body,'action':'apply_prompt','prompt':prompt},{})['project']['cuts'][0]
   js=(Path(__file__).resolve().parents[1]/'app/video.js').read_text(encoding='utf-8')
   expression=js.split("generateCut:async",1)[1].split("api('/api/video/generate',",1)[1].split(');window.dispatchEvent',1)[0]
   script='const project='+json.dumps({'id':ids['project_id']})+';const cut='+json.dumps(c)+';const confirmPromptChanges=false;console.log(JSON.stringify('+expression+'));'
   payload=json.loads(subprocess.check_output(['node','-e',script],encoding='utf-8'))
   self.assertEqual(video.prompt_warnings(payload),[])
   for key in ('source_id','last_source_id','first_frame_description','last_frame_description'):
    self.assertEqual(payload[key],c[key])
    changed={**payload,key:'Changed'}
    self.assertTrue(video.prompt_warnings(changed))
