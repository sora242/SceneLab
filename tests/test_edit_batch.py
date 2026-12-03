import sys,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from contextlib import nullcontext
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import app
import test_direct_edit as direct_tests
class EditBatchTests(unittest.TestCase):
 def test_normal_and_direct_repeat_original_edit_without_llm(self):
  case=direct_tests.DirectEditTests()
  for direct in (False,True):
   with patch.dict(app.REQUEST_REPLIES,{},clear=True),patch.dict(app.REQUEST_STAGES,{},clear=True):
    body=case.body(chat_action='direct' if direct else 'generate',progress_id='edit-batch-test',mask='original-mask',marked_image={'color':'red','image_data':'original-outline'},edit_strength=.55)
    replies,errors,llm,first=case.request(body)
    self.assertEqual(errors,[])
    self.assertEqual(llm.call_count,0 if direct else 1)
    original=first.call_args
    for i in range(2):
     # Changing the current UI source/model must not create progressive edits.
     replies,errors,llm,repeat=self.repeat(case,'edit-batch-test')
     self.assertEqual(errors,[]);llm.assert_not_called()
     self.assertEqual(repeat.call_args.args,original.args)
     self.assertEqual(repeat.call_args.kwargs['profile_override'],{'backend':'qwen21'})
     self.assertEqual(repeat.call_args.kwargs['image_references'],[])
 def repeat(self,case,batch):
  import io,json
  handler=object.__new__(app.Handler);handler.path='/api/edit-from-prompt';raw=json.dumps({'image_batch_id':batch,'source_image':{'gallery_id':'new-result'},'prompt':'wrong','model':'wrong'}).encode();handler.headers={'Content-Length':str(len(raw))};handler.rfile=io.BytesIO(raw)
  replies=[];errors=[];handler.send_bytes=lambda code,data,kind:replies.append((code,json.loads(data)));handler.send_exception=lambda err:errors.append(str(err))
  with patch.object(app,'call_llm') as llm,patch.object(app,'generate_image',return_value={'filename':'result.png'}) as generate,patch.object(app,'save_gallery_image',return_value={'url':'/gallery-image?id=result'}):handler.handle_post()
  return replies,errors,llm,generate
 def test_missing_or_expired_batch_is_not_generated(self):
  case=direct_tests.DirectEditTests()
  with patch.dict(app.REQUEST_REPLIES,{},clear=True):
   replies,errors,llm,generate=self.repeat(case,'missing');self.assertTrue(errors);generate.assert_not_called();llm.assert_not_called()
 def test_automatic_and_fixed_seeds_use_frozen_profile(self):
  token=app.IMAGE_PROMPT.set(None)
  try:
   profile={'backend':'qwen21','capabilities':{'edit':True},'seed':None}
   def render(*args):return app.generation_seed(args[8])
   with patch.object(app.model_registry,'get',side_effect=AssertionError('Must use frozen profile')),patch.object(app.model_registry,'ensure_ready'),patch.object(app,'image_resources',return_value=nullcontext()),patch.object(app,'generate_qwen_image',side_effect=render),patch.object(app.secrets,'randbelow',side_effect=[101,202]):
    values=[app.generate_image('same',640,640,'full',{'gallery_id':'source'},profile_override=profile) for _ in range(2)]
    self.assertEqual(values,[101,202])
    profile['seed']=123
    self.assertEqual([app.generate_image('same',640,640,'full',{'gallery_id':'source'},profile_override=profile) for _ in range(2)],[123,123])
  finally:app.IMAGE_PROMPT.reset(token)
