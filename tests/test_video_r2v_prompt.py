import base64,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video_prompt as vp,video,video_projects as projects
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')
R2V='subject_definitions:\n<Subject 1> is the woman in <Picture 1>.\n<Subject 2> is the street in <Picture 2>.\n\nsummary:\n[reference generation] The woman runs through the referenced street.\n\nretention_analysis:\n<Subject 1>: fully_preserved - Preserve identity.\n<Subject 2>: fully_preserved - Preserve the street.\n\ndetailed_description:\nThe visual style follows the references. [Shot 1] <Subject 1> runs through <Subject 2>. The camera tracks backward in front of her.\n\noverall_soundscape:\nFootsteps and quiet ambient sound.\n\nnon_diegetic_music:\nN/A'
from h3_prompt_fixture import use_official_fixture

class R2VPromptTests(unittest.TestCase):
 def setUp(self):
  use_official_fixture(self)
 def body(self):return {'generation_mode':'reference','duration':12,'request':'女性が街を全力で走る。カメラは正面から追跡する。','references':[{'role':'character','description':'黒髪ロングの女性。顔と髪型を維持する。','image_data':'secret pixels','url':'secret url'},{'role':'background','description':'ネオンが輝く夜の繁華街。街並みを維持する。','gallery_id':'private-id'}]}
 def test_user_json_matches_requested_format_without_pixels_or_identifiers(self):
  messages=[];body=self.body();result=vp.generate(body,{'llm_text':lambda m,**kw:(messages.extend(m) or R2V)})
  self.assertTrue(result['valid']);self.assertEqual(result['prompt'],R2V)
  user=json.loads(messages[1]['content']);self.assertEqual(user,{'mode':'R2V','duration_seconds':12,'references':[{'picture':1,'role':'character','description':body['references'][0]['description']},{'picture':2,'role':'background','description':body['references'][1]['description']}],'request':body['request']})
  self.assertNotIn('secret',str(messages));self.assertNotIn('private-id',str(messages))
 def test_uses_only_r2v_custom_skill_with_shared_files_and_both_official_guides(self):
  system=vp.system_prompt('reference')
  self.assertIn((vp.ROOT/'r2v/SKILL.md').read_text(encoding='utf-8'),system)
  self.assertNotIn((vp.ROOT/'i2v/SKILL.md').read_text(encoding='utf-8'),system)
  self.assertLess(system.index('Full-Reference Mode Rewrite Output Format Guide'),system.index('# Video Prompt Writing Guide'))
  self.assertNotIn('{{official_h3_skill}}',system)
  official=['h3-prompt-writing/SKILL.md','h3-prompt-writing/references/ref-en.txt','h3-prompt-writing/references/base-en.txt']
  custom=['r2v/SKILL.md','common/motion.md','common/camera.md','common/creative-direction.md','common/multi-shot.md','r2v/examples.md']
  expected=(vp.ROOT/'r2v/system_prompt.txt').read_text(encoding='utf-8').replace('{{official_h3_skill}}','\n\n'.join((vp.OFFICIAL_ROOT/f).read_text(encoding='utf-8') for f in official)).replace('{{scenelab_h3_skills}}','\n\n'.join((vp.ROOT/f).read_text(encoding='utf-8') for f in custom if f not in vp.OPTIONAL_CUSTOM or (vp.ROOT/f).is_file()))
  self.assertEqual(system,expected)
 def test_all_six_roles_and_optional_empty_description(self):
  self.assertEqual(set(video.REFERENCE_ROLES),{'character','background','clothing','prop','style','other'})
  refs=[{'role':role} for role in video.REFERENCE_ROLES]
  inventory=vp.reference_inventory({'references':refs});self.assertEqual([r['picture'] for r in inventory],list(range(1,7)));self.assertTrue(all(r['description']=='' for r in inventory))
  with self.assertRaises(ValueError):vp.reference_inventory({'references':[{'role':'unknown'}]})
 def test_bad_format_undeclared_labels_and_shots_are_rejected(self):
  refs=vp.reference_inventory(self.body())
  for text in [R2V.replace('summary:','unknown:'),R2V.replace('<Picture 2>','<Picture 3>'),R2V.replace('through <Subject 2>','through <Subject 3>')]:
   with self.assertRaises(ValueError):vp.validate_reference_prompt(text,12,refs)
  multi=R2V.replace('in front of her.','in front of her. [Shot 2] At 00:06.000, the camera cuts to her side.')
  self.assertEqual(vp.validate_reference_prompt(multi,12,refs),multi)
  with self.assertRaises(ValueError):vp.validate_reference_prompt(multi,12,refs,1)
  with self.assertRaises(ValueError):vp.validate_reference_prompt(multi.replace('00:06.000','00:12.000'),12,refs)
 def test_movie_references_are_numbered_separately_and_send_only_description(self):
  body=self.body();body['references']=body['references'][:1];body['reference_videos']=[{'asset':'private-video','project_id':'private-project','description':'動画の動作だけを参考にする。'}]
  movie_prompt=R2V.replace('<Picture 2>','<Video 1>')
  captured=[];result=vp.generate(body,{'llm_text':lambda m,**kw:(captured.extend(m) or movie_prompt)})
  self.assertTrue(result['valid']);user=json.loads(captured[1]['content'])
  self.assertEqual(user['references'],[{'picture':1,'role':'character','description':body['references'][0]['description']},{'movie':1,'description':'動画の動作だけを参考にする。'}])
  self.assertNotIn('private-video',str(captured));self.assertNotIn('private-project',str(captured))
  self.assertNotIn('role',user['references'][1])
  with self.assertRaises(ValueError):vp.validate_reference_prompt(movie_prompt.replace('<Video 1>','<Video 2>'),12,user['references'])
 def test_video_only_inventory_and_change_detection(self):
  body={'reference_videos':[{'asset':'clip-a','description':''}]}
  self.assertEqual(vp.reference_inventory(body),[{'movie':1,'description':''}])
  first=vp.reference_signature(body);body['reference_videos'][0]['description']='New instruction'
  self.assertNotEqual(first,vp.reference_signature(body))
  for clips in [[{}]*4,[{'description':'a'*4001}]]:
   with self.assertRaises(ValueError):vp.reference_inventory({'reference_videos':clips})
 def test_browser_integer_serialization_does_not_change_video_signature(self):
  body=self.body();body['references']=body['references'][:1];body['reference_videos']=[{'project_id':'project','asset':'clip','start':0.0,'frames':48,'description':'Use motion'}]
  browser=json.loads(json.dumps(body),parse_float=lambda value:int(float(value)) if float(value).is_integer() else float(value))
  self.assertEqual(vp.reference_signature(body),vp.reference_signature(browser))
  browser['reference_videos'][0]['start']=1.25
  self.assertNotEqual(vp.reference_signature(body),vp.reference_signature(browser))
 def test_video_description_is_saved_and_used_by_llm(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)),patch('video_media.import_clip',return_value={'asset':'clip_'+'a'*32,'frames':48,'duration':2}):
   p=projects.create({'title':'Video note','settings':{'generation_mode':'reference'}},{});pid=p['id'];cid=p['cuts'][0]['id']
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'media','kind':'reference_video','description':'Use the walking motion.'},{})['project']
   clip=p['cuts'][0]['reference_videos'][0];self.assertEqual(clip['description'],'Use the walking motion.')
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'reference_video_description','asset':clip['asset'],'description':'Preserve the stopping timing.'},{})['project']
   inventory=vp.reference_inventory(p['cuts'][0]);self.assertEqual(inventory,[{'movie':1,'description':'Preserve the stopping timing.'}])
   with self.assertRaises(ValueError):projects.change({'project_id':pid,'cut_id':cid,'action':'reference_video_description','asset':clip['asset'],'description':'x'*4001},{})
 def test_apply_persists_reference_mapping_and_detects_later_changes(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'R2V','settings':{'generation_mode':'reference'}},{});pid=p['id'];cid=p['cuts'][0]['id']
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'edit','patch':{'duration':12,'motion_request':self.body()['request']}},{})['project']
   refs=[{**ref,'image_data':'data:image/png;base64,'+base64.b64encode(PNG).decode()} for ref in self.body()['references']]
   for ref in refs:ref.pop('gallery_id',None)
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'references','references':refs},{})['project'];cut=p['cuts'][0]
   apply={**self.body(),'references':cut['references'],'project_id':pid,'cut_id':cid,'action':'apply_prompt','prompt':R2V}
   p=projects.change(apply,{})['project'];self.assertEqual(p['cuts'][0]['prompt'],R2V)
   changed={**p['cuts'][0],'references':list(reversed(p['cuts'][0]['references']))}
   with self.assertRaises(ValueError):video.start(changed,{})
   changed['references'][0]['description']='Changed note'
   with self.assertRaises(ValueError):video.start(changed,{})

 def test_retention_all_four_markers_are_accepted(self):
  user,shots,interval=vp.inputs(self.body())
  for marker in vp.RETENTION_MARKERS:
   self.assertEqual(vp.output_warnings(R2V.replace('fully_preserved',marker),user,shots,interval),[])
 def test_invalid_marker_logs_without_retry_or_rewriting(self):
  from unittest.mock import Mock
  output='  '+R2V.replace('fully_preserved','motion_preserved')+'\n'
  llm=Mock(return_value=output)
  with self.assertLogs('scenelab.h3_prompt',level='WARNING') as logs:
   result=vp.generate(self.body(),{'llm_text':llm})
  llm.assert_called_once();self.assertTrue(result['valid']);self.assertEqual(result['prompt'],output)
  self.assertTrue(any('motion_preserved' in warning for warning in result['warnings']))
  self.assertTrue(any('motion_preserved' in line for line in logs.output))
 def test_unknown_field_warns_without_rejecting(self):
  output=R2V+'\nextra_field: Unexpected'
  with self.assertLogs('scenelab.h3_prompt',level='WARNING'):
   result=vp.generate(self.body(),{'llm_text':lambda *a,**kw:output})
  self.assertTrue(result['valid']);self.assertEqual(result['prompt'],output)
  self.assertTrue(any('extra_field' in warning for warning in result['warnings']))
 def test_invalid_format_is_saved_with_warnings_and_does_not_block_generation(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'Warnings','settings':{'generation_mode':'i2v'}},{})
   pid=p['id'];cid=p['cuts'][0]['id']
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'edit','patch':{'duration':6,'motion_request':'Wave'}},{})['project']
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'apply_prompt','generation_mode':'i2v','duration':6,'request':'Wave','prompt':'Not the official format.'},{})['project']
   cut=p['cuts'][0];self.assertEqual(cut['prompt'],'Not the official format.');self.assertTrue(cut['prompt_warnings'])
   self.assertEqual(video.prompt_warnings(cut),[])
   self.assertTrue(projects.read(pid)['cuts'][0]['prompt_warnings'])
