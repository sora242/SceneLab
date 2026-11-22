import base64,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video,video_projects as projects,video_media
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')
class AdditionalModesTests(unittest.TestCase):
 def test_fl2v_wires_end_image_and_preserves_literal_prompt(self):
  b={'generation_mode':'fl2v','prompt':'  Turn.\n','turbo_variant':'4step'}
  cfg=video.settings(b);wf=video.build(cfg,'first.png',{'last_source':'last.png'})
  self.assertEqual(wf['6']['inputs']['first_frame'],['5',0]);self.assertEqual(wf['6']['inputs']['last_frame'],['110',0])
  self.assertEqual(wf['110']['inputs']['image'],'last.png');self.assertEqual(wf['6']['inputs']['prompt'],b['prompt'])
  self.assertEqual(wf['16']['inputs']['lora_name'],video.I2V_FOUR_STEP_LORA)
 def test_video_only_reference_and_mixed_inputs_have_independent_sockets(self):
  cfg=video.settings({'generation_mode':'reference','prompt':'Follow <Video 1>.'})
  for images in [[],['one.png','two.png']]:
   wf=video.build(cfg,images,{'reference_videos':['a.mp4','b.mp4','c.mp4']})
   for i in range(3):
    socket=wf['6']['inputs'][f'ref_videos.ref_video_{i}'];loader=wf[socket[0]]['inputs']['video'][0]
    self.assertEqual(wf[loader]['inputs']['file'],['a.mp4','b.mp4','c.mp4'][i])
   self.assertEqual(len([k for k in wf['6']['inputs'] if k.startswith('ref_images.')]),len(images))
 def test_guides_feed_guider_and_keep_latent_path(self):
  for kind in ['image','video']:
   cfg=video.settings({'generation_mode':'guide','prompt':'Continue.','guides':[{'kind':kind,'frame_idx':0,'frames':22}]})
   wf=video.build(cfg,[],{'guides':['guide.png' if kind=='image' else 'guide.mp4']})
   self.assertNotIn('first_frame',wf['6']['inputs']);self.assertEqual(wf['111']['class_type'],'MiniMaxH3AddGuide')
   self.assertEqual(wf['8']['inputs']['conditioning'],['111',0]);self.assertEqual(wf['111']['inputs']['latent'],['6',1])
 def test_missing_end_image_and_out_of_range_guide_rejected_before_queue(self):
  with self.assertRaises(ValueError):video.start({'generation_mode':'fl2v','prompt':'Test'}, {})
  for position in [-1000,1000]:
   with self.assertRaises(ValueError):video.start({'generation_mode':'guide','prompt':'Test','guide':{'kind':'image','frame_idx':position,'source':{}}}, {})
 def test_scene_end_image_and_guide_are_independent(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'Modes'},{});pid=p['id'];a=p['cuts'][0]['id']
   body={'project_id':pid,'cut_id':a,'action':'last_source','source':{'image_data':'data:image/png;base64,'+base64.b64encode(PNG).decode()}}
   p=projects.change(body,{})['project'];last=p['cuts'][0]['last_source_id']
   body.update(action='media',kind='guide_image');p=projects.change(body,{})['project']
   p=projects.change({'project_id':pid,'action':'add','after_cut_id':a},{})['project'];b=p['cuts'][1]
   self.assertIsNone(b['last_source_id']);self.assertEqual(b['guides'],[]);self.assertEqual(b['reference_videos'],[])
   self.assertEqual(p['cuts'][0]['last_source_id'],last)
   cfg=video.settings({'generation_mode':'guide','prompt':'Test'})
   projects.prepare_generation(pid,a,cfg,PNG)
   self.assertIsNone(projects.get(pid)['cuts'][0]['source_id'])
 def test_jobs_snapshot_video_and_guide_inputs_without_serializing_bytes(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'Snapshot'},{});pid=p['id'];cid=p['cuts'][0]['id']
   asset='clip_'+'a'*32;path=video_media.asset_path(pid,asset);path.write_bytes(b'video bytes');path.with_suffix('.png').write_bytes(PNG)
   clip={'asset':asset,'project_id':pid,'frames':48,'duration':2}
   bodies=[{'generation_mode':'reference','reference_videos':[clip],'references':[]}, {'generation_mode':'guide','guide':{**clip,'frames':39,'kind':'video','frame_idx':0}}]
   for body in bodies:
    with patch.object(video,'status',return_value={'ready':True}),patch.object(video.threading,'Thread') as thread:
     try:
      job=video.start({**body,'prompt':'  Continue.\n','project_id':pid,'cut_id':cid,'motion_request':'Turn'},{})
      json.dumps(job)
      self.assertEqual(job['settings']['motion_request'],'Turn')
      self.assertEqual(job['settings']['material_snapshot']['guides' if body['generation_mode']=='guide' else 'reference_videos'][0]['asset'],asset)
      args=thread.call_args.kwargs['args'];cfg,raw=args[2],args[3]
      self.assertEqual(raw,[])
      self.assertEqual(cfg['prompt'],'  Continue.\n')
      self.assertNotIn('_thumbnail_bytes',job['settings'])
      self.assertEqual(cfg['_reference_video_bytes'] if body['generation_mode']=='reference' else cfg['_guides_bytes'],[b'video bytes'])
     finally:
      if video.WORK.locked():video.WORK.release()
 def test_worker_uploads_only_selected_inputs_and_saves_each_mode(self):
  from contextlib import nullcontext
  from io import BytesIO
  for mode in ['fl2v','reference','guide']:
   with tempfile.TemporaryDirectory() as d,patch.object(video,'fit_frame',side_effect=lambda raw,cfg:raw),patch.object(video,'fit_guide_video',side_effect=lambda raw,cfg:raw),patch.object(video,'DATA',Path(d)),patch.object(video.time,'sleep'),patch.object(video.urllib.request,'urlopen',return_value=BytesIO(b'mp4')):
    cfg=video.settings({'generation_mode':mode,'prompt':'Continue.','guides':[{'kind':'video','frame_idx':0,'frames':22}]})
    cfg['_thumbnail_bytes']=PNG
    if mode=='fl2v':cfg['_last_source_bytes']=PNG
    if mode=='reference':cfg['_reference_video_bytes']=[b'refvideo']
    if mode=='guide':cfg['_guides_bytes']=[b'guidevideo']
    captured=[];uploads=[]
    def http(url,body=None,**kwargs):
     if url.endswith('/prompt'):
      captured.append(body['prompt']);return {'prompt_id':'test'}
     return {'test':{'outputs':{'15':{'videos':[{'filename':'out.mp4','type':'output','subfolder':''}]}}}}
    bridge={'image_resources':lambda *args:nullcontext(),'upload_bytes_to_comfy':lambda data,name:(uploads.append((data,name)) or name),'http_json':http,'comfy_url':lambda:'http://local','release_comfy_vram':lambda:None}
    jid='vid_'+'c'*32;video.JOBS[jid]={'id':jid,'status':'running'};video.WORK.acquire()
    video.run(jid,cfg,PNG if mode=='fl2v' else [],bridge)
    self.assertEqual(video.JOBS[jid]['status'],'completed',video.JOBS[jid])
    saved=json.loads(video.path_for(jid,'.json').read_bytes());self.assertEqual(saved['generation_mode'],mode)
    self.assertFalse(any(key.startswith('_') for key in saved));self.assertEqual(len(captured),1)
    if mode=='guide':self.assertEqual(captured[0]['8']['inputs']['conditioning'],['111',0])
    self.assertEqual(len(uploads),2 if mode=='fl2v' else 1)
 def test_media_paths_and_numeric_limits(self):
  for asset in ['../bad','clip_bad']:
   with self.assertRaises(ValueError):video_media.asset_path('project_'+'a'*32,asset)
  for value in ['NaN','inf',-1]:
   with self.assertRaises(ValueError):video_media.number(value,'test',0,15)
if __name__=='__main__':unittest.main()
