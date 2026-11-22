import ast, threading, unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
s=(Path(__file__).resolve().parents[1] / 'app' / 'app.py').read_text(encoding='utf-8')
names={'resource_request','manual_unload_access','manual_unload'}
module=ast.Module(body=[n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
class Busy(Exception): pass
class Tests(unittest.TestCase):
 def setUp(self):
  self.ns=dict(contextmanager=contextmanager,RESOURCE_ACTION_LOCK=threading.Lock(),RESOURCE_REQUESTS=0,MANUAL_UNLOAD_RUNNING=False,RequestBusyError=Busy,video=SimpleNamespace(active=lambda:None),REQUEST_STAGES_LOCK=threading.Lock(),MODE_IMAGE_BATCHES={'old':1},STRATA_ELASTIC_PENDING=set(),comfy_url=lambda:'http://localhost:8188',http_json=Mock(return_value={'queue_running':[],'queue_pending':[]}),current_llm_connection=lambda:{'url':'http://localhost','model':'m','unload_provider':'strata_elastic'})
  for name in ['ollama','lmstudio','strata']: self.ns['unload_'+name+'_for_image']=Mock()
  exec(compile(module,'control','exec'),self.ns)
 def test_busy_request_rejects_unload(self):
  with self.ns['resource_request']():
   with self.assertRaises(Busy): self.ns['manual_unload']('comfy')
  self.ns['http_json'].assert_not_called()
 def test_video_rejects_unload(self):
  self.ns['video'].active=lambda:{'status':'running'}
  with self.assertRaises(Busy):self.ns['manual_unload']('llm')
 def test_unload_blocks_new_requests_and_recovers(self):
  with self.ns['manual_unload_access']():
   with self.assertRaises(Busy):
    with self.ns['resource_request']():pass
  with self.ns['resource_request']():pass
 def test_comfy_forces_release(self):
  self.ns['manual_unload']('comfy')
  self.assertEqual(self.ns['http_json'].call_args.args[1],{'unload_models':True,'free_memory':True})
 def test_comfy_queue_rejects(self):
  self.ns['http_json'].return_value={'queue_running':[1],'queue_pending':[]}
  with self.assertRaises(Busy):self.ns['manual_unload']('comfy')
  self.assertEqual(self.ns['http_json'].call_count,1)
 def test_elastic_manual_is_full_unload(self):
  self.ns['manual_unload']('llm')
  self.ns['unload_strata_for_image'].assert_called_once_with(self.ns['current_llm_connection'](),strict=True)
 def test_failure_resets_guard(self):
  self.ns['http_json'].side_effect=OSError('offline')
  with self.assertRaises(OSError):self.ns['manual_unload']('comfy')
  self.assertFalse(self.ns['MANUAL_UNLOAD_RUNNING'])
if __name__ == '__main__':
 unittest.main()
