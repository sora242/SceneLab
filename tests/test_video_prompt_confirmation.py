import base64,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video
PNG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII='
class PromptConfirmationTests(unittest.TestCase):
 def body(self):return {'generation_mode':'i2v','duration':6,'motion_request':'Wave','prompt':'Use the current image.','image_data':PNG,'llm_prompt_source':{'mode':'i2v','duration':4,'request':'Wave','shot_count':''}}
 def test_changed_settings_need_per_request_confirmation(self):
  with self.assertRaisesRegex(ValueError,'確認'):video.start(self.body(),{})
 def test_approved_request_reaches_job_with_current_settings(self):
  old_active=video.ACTIVE
  with patch.object(video,'status',return_value={'ready':True}),patch.object(video.threading,'Thread'):
   try:
    job=video.start({**self.body(),'confirm_prompt_changes':True},{})
    self.assertEqual(job['settings']['duration'],6);self.assertEqual(job['settings']['prompt'],'Use the current image.')
    self.assertTrue(job['settings']['prompt_changes_confirmed'])
   finally:
    if video.WORK.locked():video.WORK.release()
    if video.ACTIVE!=old_active:video.JOBS.pop(video.ACTIVE,None)
    video.ACTIVE=old_active
 def test_confirmation_does_not_bypass_missing_image(self):
  body=self.body();body.pop('image_data')
  with self.assertRaises(ValueError):video.start({**body,'confirm_prompt_changes':True},{})

 def test_fl2v_endpoint_changes_can_be_confirmed_without_regenerating_prompt(self):
  body={**self.body(),'generation_mode':'fl2v','duration':6,'last_source':{'image_data':PNG},'source_id':'first-new','last_source_id':'last-new','first_frame_description':'New first description','last_frame_description':'New last description','llm_prompt_source':{'mode':'fl2v','duration':6,'request':'Wave','shot_count':'','source_id':'first-old','last_source_id':'last-old','first_frame_description':'Old first description','last_frame_description':'Old last description'}}
  self.assertTrue(video.prompt_warnings(body))
  with self.assertRaisesRegex(ValueError,'確認'):video.start(body,{})
  old_active=video.ACTIVE
  with patch.object(video,'status',return_value={'ready':True}),patch.object(video.threading,'Thread') as worker:
   try:
    job=video.start({**body,'confirm_prompt_changes':True},{})
    self.assertEqual(job['settings']['prompt'],body['prompt'])
    self.assertTrue(job['settings']['prompt_changes_confirmed'])
    worker.return_value.start.assert_called_once()
   finally:
    if video.WORK.locked():video.WORK.release()
    if video.ACTIVE!=old_active:video.JOBS.pop(video.ACTIVE,None)
    video.ACTIVE=old_active
