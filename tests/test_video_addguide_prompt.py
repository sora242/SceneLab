import base64,json,re,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video_prompt as vp,video_projects as projects,video
PNG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII='
from h3_prompt_fixture import use_official_fixture

class AddGuidePromptTests(unittest.TestCase):
 def setUp(self):
  use_official_fixture(self)
 def body(self):
  return {'generation_mode':'guide','duration':12,'shot_count':1,'request':'同じ女性が歩き始め、途中で振り返り、最後はカメラに向かって微笑む。カメラは固定。','guides':[{'kind':'image','id':'private-a','frame_idx':0,'description':'アニメ調の若い女性が正面を向いて立っている。','source':{'image_data':'private pixels'}},{'kind':'video','id':'private-b','asset':'private-video','frame_idx':72,'frames':90,'description':'女性がゆっくり右へ歩きながら振り返る。'},{'kind':'image','id':'private-c','frame_idx':240,'description':'同じ女性がカメラに向かって笑顔で立っている。'}]}
 def output(self):
  text=(vp.ROOT/'addguide/examples.md').read_text(encoding='utf-8')
  return re.search(r'```text\n(.*?)\n```',text,re.S)[1]
 def test_real_skill_and_captured_json(self):
  system=vp.system_prompt('guide')
  for path in ['addguide/SKILL.md','addguide/examples.md',*vp.OFFICIAL,'common/motion.md','common/camera.md','common/multi-shot.md']:
   self.assertIn(((vp.OFFICIAL_ROOT if path in vp.OFFICIAL else vp.ROOT)/path).read_text(encoding='utf-8'),system)
  self.assertNotIn((vp.ROOT/'i2v/SKILL.md').read_text(encoding='utf-8'),system)
  llm=Mock(return_value=self.output());result=vp.generate(self.body(),{'llm_text':llm})
  self.assertTrue(result['valid']);self.assertEqual(result['warnings'],[]);llm.assert_called_once()
  user=json.loads(llm.call_args.args[0][1]['content']);self.assertEqual(user['mode'],'AddGuide')
  self.assertEqual(user['guides'],[{'picture':1,'time_seconds':0,'description':self.body()['guides'][0]['description']},{'movie':1,'time_seconds':3,'duration_seconds':3.75,'description':self.body()['guides'][1]['description']},{'picture':2,'time_seconds':10,'description':self.body()['guides'][2]['description']}])
  self.assertEqual(user['shot_count'],1);self.assertNotIn('private',llm.call_args.args[0][1]['content'])
 def test_optional_shots_description_negative_position_and_bounds(self):
  body={'generation_mode':'guide','duration':6,'request':'Continue','guides':[{'kind':'image','frame_idx':-1}]}
  user,_,_=vp.inputs(body);self.assertNotIn('shot_count',user);self.assertEqual(user['guides'][0]['description'],'')
  self.assertGreater(user['guides'][0]['time_seconds'],0)
  for patch in [{'frame_idx':1000},{'description':'x'*4001}]:
   with self.assertRaises(ValueError):vp.inputs({**body,'guides':[{**body['guides'][0],**patch}]})
 def test_description_save_apply_and_changes_confirmation(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'Guide','settings':{'generation_mode':'guide'}},{});pid=p['id'];cid=p['cuts'][0]['id'];ids={'project_id':pid,'cut_id':cid}
   projects.change({**ids,'action':'edit','patch':{'duration':12,'motion_request':self.body()['request'],'prompt_shot_count':1}},{})
   p=projects.change({**ids,'action':'media','kind':'guide_image','source':{'image_data':PNG}},{})['project'];gid=p['cuts'][0]['guides'][0]['id']
   p=projects.change({**ids,'action':'guide_description','guide_id':gid,'description':'A woman stands.'},{})['project']
   body={**self.body(),**ids,'guides':p['cuts'][0]['guides']}
   c=projects.change({**body,'action':'apply_prompt','prompt':self.output()},{})['project']['cuts'][0]
   self.assertEqual(c['guides'][0]['description'],'A woman stands.');self.assertEqual(video.prompt_warnings(c),[])
   changed=json.loads(json.dumps(c));changed['guides'][0]['description']='Changed'
   self.assertTrue(video.prompt_warnings(changed))
   projects.change({**ids,'action':'guide_description','guide_id':gid,'description':'Changed'},{})
   with self.assertRaises(ValueError):projects.change({**body,'action':'apply_prompt','prompt':self.output()},{})
 def test_bad_reference_output_warns_without_rewriting(self):
  text=self.output().replace('the woman','<Picture 1>',1)
  with self.assertLogs('scenelab.h3_prompt',level='WARNING'):
   result=vp.generate(self.body(),{'llm_text':lambda *a,**k:text})
  self.assertTrue(result['valid']);self.assertEqual(result['prompt'],text);self.assertTrue(result['warnings'])
