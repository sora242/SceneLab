import sys,base64,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video,video_projects as projects
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')
class MultiReferenceTests(unittest.TestCase):
 def body(self,n=2):return {'generation_mode':'reference','prompt':'[Shot 1] The girl smiles in the cafe.','references':[{'image_data':'data:image/png;base64,'+base64.b64encode(PNG).decode(),'role':'character' if i==0 else 'background','description':'Girl' if i==0 else 'Cafe','retention':''} for i in range(n)]}
 def test_nine_ordered_independent_loaders(self):
  cfg=video.settings(self.body(9));wf=video.build(cfg,[f'{i}.png' for i in range(9)])
  for i in range(9):
   socket=wf['6']['inputs'][f'ref_images.ref_image_{i}'];self.assertEqual(wf[socket[0]]['inputs']['image'],f'{i}.png')
  self.assertNotIn('first_frame',wf['6']['inputs'])
 def test_reference_image_limits(self):
  for n in [0,10]:
   with self.assertRaises(ValueError):video.settings(self.body(n))
 def test_picture_numbers_pass_through_unchanged_for_testing(self):
  b=self.body();b['prompt']='  Use <Picture 3> and <Picture 0>.\n'
  cfg=video.settings(b)
  self.assertEqual(video.compose_prompt(b),b['prompt'])
  self.assertEqual(cfg['prompt'],b['prompt'])
  self.assertEqual(video.build(cfg,['a.png','b.png'])['6']['inputs']['prompt'],b['prompt'])
 def test_subjects_can_share_one_picture(self):
  b=self.body(1);b['references'][0]['description']='<Subject 1> is the girl on the left in <Picture 1>.\n<Subject 2> is the girl on the right in <Picture 1>.'
  final=video.settings(b)['prompt'];self.assertEqual(final,b['prompt']);self.assertNotIn('overall_soundscape',final)
 def test_preview_equals_generation_and_override(self):
  b=self.body();b['scene_context']='They arrived earlier.'
  self.assertEqual(video.compose_prompt(b),video.settings(b)['prompt']);self.assertEqual(video.compose_prompt(b),b['prompt'])
  b['prompt_override']='Use <Picture 2>. [Shot 1] The cafe is empty.'
  self.assertEqual(video.settings(b)['prompt'],b['prompt'])
  b['prompt']='  First line.\n\nSecond line.  \n'
  cfg=video.settings(b);self.assertEqual(cfg['prompt'],b['prompt']);self.assertEqual(cfg['user_prompt'],b['prompt'])
  self.assertEqual(video.build(cfg,['a.png','b.png'])['6']['inputs']['prompt'],b['prompt'])
 def test_project_persists_images_and_descriptions(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   b=self.body();p=projects.create({'title':'複数参照テスト'},{});cid=p['cuts'][0]['id']
   p=projects.change({'project_id':p['id'],'cut_id':cid,'action':'references','references':b['references'],'scene_context':'Earlier.','prompt_override':''},{})['project']
   refs=projects.get(p['id'])['cuts'][0]['references'];self.assertEqual(len(refs),2);self.assertEqual(refs[1]['description'],'Cafe');self.assertEqual(video.source_bytes(refs[1],{}),PNG)
if __name__=='__main__':unittest.main()
