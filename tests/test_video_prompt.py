import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video_prompt as vp,video,video_projects as projects
VALID=vp.FIRST_LINE+'\n\nintegrated_multimodal_description: [Shot 1] In the existing framing, the subject waves gently. The camera remains stationary.\n\noverall_soundscape: Quiet ambient sound and faint movement sounds.\n\nnon_diegetic_music: N/A'
from h3_prompt_fixture import use_official_fixture

class VideoPromptTests(unittest.TestCase):
 def setUp(self):
  use_official_fixture(self)
 def body(self,**more):return {'generation_mode':'i2v','request':'カメラ固定で軽く手を振る','duration':4,**more}
 def test_assembles_exact_template_expansion_in_documented_order(self):
  expected=(vp.ROOT/'i2v/system_prompt.txt').read_text(encoding='utf-8').replace('{{official_h3_skill}}','\n\n'.join((vp.OFFICIAL_ROOT/f).read_text(encoding='utf-8') for f in vp.OFFICIAL)).replace('{{scenelab_h3_skills}}','\n\n'.join((vp.ROOT/f).read_text(encoding='utf-8') for f in vp.CUSTOM if f not in vp.OPTIONAL_CUSTOM or (vp.ROOT/f).is_file()))
  self.assertEqual(vp.system_prompt(),expected);self.assertNotIn('{{official',expected)
  self.assertNotIn('Full-Reference Mode Rewrite Output Format Guide',expected)
  self.assertTrue(all(path.startswith(('i2v/','common/')) for path in vp.CUSTOM))
 def test_optional_creative_direction_is_read_each_time_in_order(self):
  with tempfile.TemporaryDirectory() as d,patch.object(vp,'ROOT',Path(d)/'scenelab-h3'):
   root=vp.ROOT;root.mkdir();(root/'i2v').mkdir()
   (root/'i2v/system_prompt.txt').write_bytes(b'{{official_h3_skill}}\n\n{{scenelab_h3_skills}}')
   for index,name in enumerate(vp.CUSTOM):
    if name in vp.OPTIONAL_CUSTOM:continue
    path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(('file '+name).encode())
   before=vp.system_prompt();self.assertNotIn('CREATIVE_SENTINEL',before)
   extra=root/'common/creative-direction.md';extra.write_bytes(b'CREATIVE_SENTINEL')
   after=vp.system_prompt();self.assertLess(after.index('file common/camera.md'),after.index('CREATIVE_SENTINEL'));self.assertLess(after.index('CREATIVE_SENTINEL'),after.index('file common/multi-shot.md'))
   extra.unlink();self.assertEqual(vp.system_prompt(),before)
   root.rename(root.with_name('scenelab-h3-v01'))
   import shutil
   shutil.copytree(root.with_name('scenelab-h3-v01'),root)
   (root/'common/motion.md').write_bytes(b'NEW_VERSION_SENTINEL')
   self.assertIn('NEW_VERSION_SENTINEL',vp.system_prompt())
 def test_missing_required_skill_still_raises(self):
  with tempfile.TemporaryDirectory() as d,patch.object(vp,'ROOT',Path(d)):
   (Path(d)/'i2v').mkdir()
   (Path(d)/'i2v/system_prompt.txt').write_bytes(b'{{official_h3_skill}}\n{{scenelab_h3_skills}}')
   with self.assertRaisesRegex(ValueError,'Skill'):vp.system_prompt()
 def test_missing_official_skill_points_to_setup_before_calling_llm(self):
  (vp.OFFICIAL_ROOT/vp.OFFICIAL[0]).unlink()
  with self.assertRaisesRegex(ValueError, 'Setup.bat'):
   vp.generate(self.body(), {'llm_text': lambda *a, **k: self.fail('must not call LLM')})
 def test_sends_only_system_and_text_request(self):
  captured=[]
  result=vp.generate(self.body(image_data='private image',history=[{'content':'private history'}]),{'llm_text':lambda messages,**kw:(captured.extend(messages) or VALID)})
  self.assertTrue(result['valid']);self.assertEqual([m['role'] for m in captured],['system','user'])
  user=json.loads(captured[1]['content']);self.assertEqual(user,{'mode':'I2V','duration_seconds':4,'request':self.body()['request']})
  self.assertNotIn('private',str(captured));self.assertEqual(result['prompt'],VALID)
 def test_scope_duration_and_shot_conflicts_reject_before_llm(self):
  for body in [self.body(generation_mode='reference'),self.body(duration=3),self.body(request='12秒の動画で走る'),self.body(request='4ショット',shot_count=2),self.body(request='3秒ごとに4ショット',duration=6,shot_count=4)]:
   with self.assertRaises(ValueError):vp.generate(body,{'llm_text':lambda *a,**k:self.fail('must not call LLM')})
 def test_unspecified_count_is_not_inferred_from_timing(self):
  user,count,interval=vp.inputs(self.body(request='3秒ごとにカットする',duration=12))
  self.assertEqual((count,interval),(None,3));self.assertNotIn('shot_count',user)
 def test_unspecified_accepts_multiple_shots_but_keeps_number_and_time_checks(self):
  text=VALID.replace('The camera remains stationary.', 'The camera remains stationary. [Shot 2] At 00:02.000, the camera cuts to the same subject.')
  result=vp.generate(self.body(),{'llm_text':lambda *a,**k:text})
  self.assertTrue(result['valid']);self.assertEqual(result['prompt'],text)
  self.assertTrue(vp.generate(self.body(request='時間に合わせて4ショットにする'),{'llm_text':lambda *a,**k:text})['valid'])
  with self.assertRaises(ValueError):vp.validate_prompt(text,4,1)
  for bad in [text.replace('[Shot 2]','[Shot 3]'),text.replace('00:02.000','00:04.000')]:
   with self.assertRaises(ValueError):vp.validate_prompt(bad,4)
 def test_empty_fenced_bad_fields_and_labels_rejected(self):
  for text in ['', '```text\n'+VALID+'\n```', VALID.replace('overall_soundscape:','other:'),VALID.replace('<Picture 1>','<Picture 2>'),VALID.replace('non_diegetic_music: N/A','non_diegetic_music:')]:
   with self.assertRaises(ValueError):vp.validate_prompt(text,4)
 def test_multi_shot_timestamps_and_count(self):
  text=vp.FIRST_LINE+'\n\nintegrated_multimodal_description: [Shot 1] Begin in the original frame. [Shot 2] At 00:03.000, the camera cuts to the subject. [Shot 3] At 00:06.000, the camera cuts to the same subject. [Shot 4] At 00:09.000, the camera cuts back.\n\noverall_soundscape: Quiet ambient sound.\n\nnon_diegetic_music: N/A'
  user,shots,interval=vp.inputs(self.body(request='12秒、3秒ごとに4ショット',duration=12,shot_count=4));self.assertEqual(shots,4)
  self.assertEqual(vp.validate_prompt(text,12,shots,interval),text)
  for bad in [text.replace('00:09.000','00:12.000'),text.replace('[Shot 3]','[Shot 4]'),text.replace('00:06.000','00:02.000')]:
   with self.assertRaises(ValueError):vp.validate_prompt(bad,12,4,3)
 def test_nonempty_invalid_format_is_returned_with_warning(self):
  result=vp.generate(self.body(),{'llm_text':lambda *a,**k:'Invalid draft'})
  self.assertTrue(result['valid']);self.assertEqual(result['prompt'],'Invalid draft');self.assertTrue(result['warnings'])
 def test_apply_persist_and_manual_edit_clears_origin(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'I2V'},{});pid=p['id'];cid=p['cuts'][0]['id']
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'edit','patch':{'motion_request':self.body()['request']}},{})['project']
   apply={'project_id':pid,'cut_id':cid,'action':'apply_prompt',**self.body(),'prompt':VALID}
   p=projects.change(apply,{})['project'];self.assertEqual(p['cuts'][0]['prompt'],VALID);self.assertEqual(p['cuts'][0]['llm_prompt_source']['duration'],4)
   with self.assertRaises(ValueError):video.start({**p['cuts'][0],'duration':6},{})
   with self.assertRaises(ValueError):projects.change({**apply,'duration':6},{})
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'edit','patch':{'prompt':'Manual literal prompt'}},{})['project'];self.assertIsNone(p['cuts'][0]['llm_prompt_source'])
 def test_shared_llm_plain_text_and_json_callers(self):
  import app
  settings={'url':'http://127.0.0.1:1234/v1','model':'test'}
  with patch.object(app,'current_llm_connection',return_value=settings),patch.object(app,'llm_credentials_for',return_value={}),patch.object(app,'wait_for_llm',return_value={'choices':[{'message':{'content':VALID},'finish_reason':'stop'}]}):
   self.assertEqual(app.llm_text([{'role':'user','content':'test'}],.45),VALID)
  with patch.object(app,'llm_text',return_value='{"reply":"ok","prompt":"test"}'):
   self.assertEqual(app.llm_json([], .45)['prompt'],'test')
