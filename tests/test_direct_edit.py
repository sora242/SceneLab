import io,json,re,subprocess,sys,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import app
class DirectEditTests(unittest.TestCase):
 def request(self,body,backend='qwen21'):
  handler=object.__new__(app.Handler);handler.path='/chat';raw=json.dumps(body).encode();handler.headers={'Content-Length':str(len(raw))};handler.rfile=io.BytesIO(raw)
  replies=[];errors=[];handler.send_bytes=lambda code,data,kind:replies.append((code,json.loads(data)));handler.send_exception=lambda error:errors.append(str(error))
  token=app.IMAGE_PROMPT.set(None)
  try:
   with patch.object(app,'LAST_IMAGE',None),patch.object(app.model_registry,'get',return_value={'backend':backend}),patch.object(app,'call_llm',return_value={'reply':'Edited','prompt':'Expanded prompt'}) as llm,patch.object(app,'generate_image',return_value={'filename':'out.png'}) as generate,patch.object(app,'save_gallery_image',return_value={'url':'/gallery-image?id=test','info':{'gallery_id':'test'}}),patch.object(app,'commit_llm_request'):
    handler.handle_post();return replies,errors,llm,generate
  finally:app.IMAGE_PROMPT.reset(token)
 def body(self,**patches):
  return {'from_edit':True,'chat_action':'direct','direct_prompt':'  Change the background.\nKeep the person.  ','source_image':{'gallery_id':'source'},'edit_model':'qwen21_turbo','width':640,'height':640,'history':[{'role':'user','content':'Change'}],**patches}
 def test_direct_full_edit_keeps_literal_prompt_and_source_without_llm(self):
  body=self.body();replies,errors,llm,generate=self.request(body)
  self.assertEqual(errors,[]);llm.assert_not_called();generate.assert_called_once()
  args=generate.call_args.args;self.assertEqual(args[0],body['direct_prompt']);self.assertEqual(args[3:5],('full',body['source_image']));self.assertEqual(args[9],'qwen21_turbo')
  self.assertEqual(replies[0][1]['final_prompt'],body['direct_prompt'])
 def test_direct_mask_and_rectangle_edit(self):
  body=self.body(mask='mask-data',marked_image={'color':'red','image_data':'outline-data'})
  replies,errors,llm,generate=self.request(body);self.assertEqual(errors,[]);llm.assert_not_called();self.assertEqual(generate.call_args.args[3],'inpaint');self.assertEqual(generate.call_args.args[5],'mask-data');self.assertEqual(generate.call_args.args[6],body['marked_image'])
  region={'x':.1,'y':.1,'width':.4,'height':.4}
  replies,errors,llm,generate=self.request(self.body(edit_region=region,edit_model='flux3'),backend='flux3')
  self.assertEqual(errors,[]);llm.assert_not_called();self.assertEqual(generate.call_args.kwargs['edit_region'],region)
 def test_missing_source_and_empty_prompt_do_not_generate(self):
  for body in [self.body(source_image=None),self.body(direct_prompt='  ')]:
   replies,errors,llm,generate=self.request(body);self.assertTrue(errors);llm.assert_not_called();generate.assert_not_called()
 def test_standard_edit_still_uses_llm(self):
  replies,errors,llm,generate=self.request(self.body(chat_action='generate',direct_prompt=None))
  self.assertEqual(errors,[]);llm.assert_called_once();self.assertEqual(generate.call_args.args[0],'Expanded prompt')
 def test_embedded_javascript_syntax(self):
  import shutil
  if not shutil.which('node'):self.skipTest('Node.js unavailable')
  for script in re.findall(r'<script>(.*?)</script>',app.HTML,re.S):
   result=subprocess.run(['node','--check'],input=script,capture_output=True,text=True,encoding="utf-8")
   self.assertEqual(result.returncode,0,result.stderr)
