import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import user_workflows as workflow,model_registry as registry,lora_keywords
class WorkflowNegativeTests(unittest.TestCase):
 def model(self):
  return {'id':'custom_test','custom':True,'label':'Workflow','backend':'user_workflow','files':{},'sampling':{},'capabilities':{'generate':True,'edit':False},'required_nodes':[],'graph':{'p':{'class_type':'CLIPTextEncode','inputs':{'text':'positive'}},'n':{'class_type':'CLIPTextEncode','inputs':{'text':'default negative'}},'s':{'class_type':'KSampler','inputs':{'positive':['p',0],'negative':['n',0],'seed':1}},'o':{'class_type':'SaveImage','inputs':{'images':['s',0]}}},'bindings':{'prompt':['p','text'],'seed':['s','seed'],'negative_prompt':['n','text']},'output_node':'o'}
 def test_default_is_preserved_and_extra_is_applied_once(self):
  model=self.model();original=copy.deepcopy(model['graph']);model['image_modifiers']={'negative_prompt':'  blurry, bad hands  ','keywords':'  detailed lighting  '}
  result=workflow.build(model,'final positive',640,640,123)
  self.assertEqual(result['n']['inputs']['text'],'default negative\nblurry, bad hands');self.assertEqual(result['p']['inputs']['text'],'final positive\ndetailed lighting');self.assertEqual(result['s']['inputs']['seed'],123)
  self.assertEqual(lora_keywords.apply(result,model),result);self.assertEqual(model['graph'],original)
  model['image_modifiers']['negative_prompt']='';self.assertEqual(workflow.build(model,'text',640,640,1)['n']['inputs']['text'],'default negative')
  del model['bindings']['negative_prompt'];model['image_modifiers']['negative_prompt']='ignored without binding';self.assertEqual(workflow.build(model,'text',640,640,1)['n']['inputs']['text'],'default negative')
 def test_wrong_type_duplicate_or_disconnected_input_is_rejected(self):
  for binding in [['s','seed'],['p','text'],['unused','text']]:
   model=self.model();model['graph']['unused']={'class_type':'CLIPTextEncode','inputs':{'text':'unconnected'}};model['bindings']['negative_prompt']=binding
   with self.assertRaises(ValueError):workflow.validate(model['graph'],model['bindings'],model['output_node'])
 def test_mode_values_and_existing_binding_update_persist(self):
  with tempfile.TemporaryDirectory() as d,patch.object(registry,'SETTINGS',Path(d)/'settings.json'),patch.object(registry,'CUSTOM_MODELS',Path(d)/'custom.json'):
   model=self.model();registry.CUSTOM_MODELS.write_bytes(json.dumps([model]).encode())
   # Use the ordinary custom-model loader and update API; no ComfyUI is contacted.
   result=registry.manage_custom({'action':'update_workflow_bindings','id':model['id'],'bindings':model['bindings']},'http://unused')
   self.assertTrue(result['saved'])
   for mode,value in [('chat','chat negative'),('explore','explore negative'),('inspire','inspire negative')]:
    registry.save_modifiers({'id':model['id'],'parameter_mode':mode,'modifiers':{'keywords':'','negative_prompt':value,'loras':[]}})
   for mode in ('chat','explore','inspire'):
    profile=registry.get(model['id'],mode);graph=workflow.build(profile,'positive',640,640,1)
    self.assertEqual(graph['n']['inputs']['text'],'default negative\n'+mode+' negative')
   bindings={k:v for k,v in model['bindings'].items() if k!='negative_prompt'}
   registry.manage_custom({'action':'update_workflow_bindings','id':model['id'],'bindings':bindings},'http://unused')
   with self.assertRaises(ValueError):registry.save_modifiers({'id':model['id'],'parameter_mode':'chat','modifiers':{'keywords':'','negative_prompt':'no input','loras':[]}})
 def test_custom_workflow_keywords_are_allowed_without_negative_binding_but_lora_is_not(self):
  self.assertEqual(lora_keywords.validate({'keywords':'','negative_prompt':'bad','loras':[]},'user_workflow')['negative_prompt'],'bad')
  value=lora_keywords.validate({'keywords':'extra','negative_prompt':'','loras':[]},'user_workflow')
  model=self.model();del model['bindings']['negative_prompt'];model['image_modifiers']=value
  graph=workflow.build(model,'prompt',640,640,1);self.assertEqual(graph['p']['inputs']['text'],'prompt\nextra');self.assertEqual(graph['n']['inputs']['text'],'default negative')
  with self.assertRaises(ValueError):lora_keywords.validate({'keywords':'','negative_prompt':'','loras':[{}]},'user_workflow')
