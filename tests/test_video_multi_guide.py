import base64,json,sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video,video_projects as projects,video_media
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')
class MultiGuideTests(unittest.TestCase):
 def test_mixed_maximum_inputs_chain_without_overwriting(self):
  guides=[{'kind':'image','frame_idx':i} for i in range(9)]+[{'kind':'video','frame_idx':i*80,'frames':73} for i in range(3)]
  cfg=video.settings({'generation_mode':'guide','prompt':'Continue','duration':15,'guides':guides})
  names=[f'image-{i}.png' for i in range(9)]+[f'video-{i}.mp4' for i in range(3)]
  wf=video.build(cfg,[],{'guides':names})
  self.assertEqual(wf['8']['inputs']['conditioning'],['133',0]);self.assertNotIn('first_frame',wf['6']['inputs'])
  for i,guide in enumerate(guides):
   node=wf[str(111+i*2)]['inputs']
   self.assertEqual(node['positive'],['6',0] if i==0 else [str(109+i*2),0])
   self.assertEqual(node['latent'],['6',1]);self.assertEqual(node['frame_idx'],guide['frame_idx'])
   linked=wf[node['image'][0]]
   if guide['kind']=='image':self.assertEqual(linked['inputs']['image'],names[i])
   else:self.assertEqual(wf[linked['inputs']['video'][0]]['inputs']['file'],names[i])
 def test_limits_and_invalid_placement(self):
  for guides in [[{'kind':'image'}]*10,[{'kind':'video','frames':5}]*4,[{'kind':'video','frames':124}]*3]:
   with self.assertRaises(ValueError):video.settings({'prompt':'Test','generation_mode':'guide','guides':guides})
  for idx in [999,-999]:
   with self.assertRaises(ValueError):video.start({'generation_mode':'guide','prompt':'Test','guides':[{'kind':'image','frame_idx':idx,'source':{}}]}, {})
 def test_scene_add_position_remove_and_independence(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'Guides'},{});pid=p['id'];cid=p['cuts'][0]['id']
   def change(action,**kw):return projects.change({'project_id':pid,'cut_id':cid,'action':action,**kw},{})['project']
   for i in range(9):p=change('media',kind='guide_image',source={'image_data':'data:image/png;base64,'+base64.b64encode(PNG).decode()})
   guides=p['cuts'][0]['guides'];self.assertEqual(len({g['id'] for g in guides}),9)
   self.assertTrue(all(g.get('url') for g in guides))
   with self.assertRaises(ValueError):change('media',kind='guide_image',source={})
   target=guides[4]['id'];p=change('guide_position',guide_id=target,frame_idx=48)
   self.assertEqual([g['frame_idx'] for g in p['cuts'][0]['guides']],[0,0,0,0,48,0,0,0,0])
   p=change('remove_media',kind='guide',guide_id=guides[0]['id']);self.assertEqual(len(p['cuts'][0]['guides']),8)
   self.assertEqual(next(g for g in p['cuts'][0]['guides'] if g['id']==target)['frame_idx'],48)
   p=projects.change({'project_id':pid,'action':'add','after_cut_id':cid},{})['project'];self.assertEqual(p['cuts'][1]['guides'],[])
 def test_total_video_duration_and_count_checked_when_adding(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)):
   p=projects.create({'title':'Clips'},{});pid=p['id'];cid=p['cuts'][0]['id'];counter=0
   def imported(*args,**kw):
    nonlocal counter
    counter+=1;asset='clip_'+format(counter,'032x');path=video_media.asset_path(pid,asset);path.write_bytes(b'clip');path.with_suffix('.png').write_bytes(PNG)
    return {'asset':asset,'frames':124,'duration':124/24}
   with patch.object(video_media,'import_clip',side_effect=imported):
    for i in range(2):projects.change({'project_id':pid,'cut_id':cid,'action':'media','kind':'guide_video'},{})
    with self.assertRaises(ValueError):projects.change({'project_id':pid,'cut_id':cid,'action':'media','kind':'guide_video'},{})
   self.assertEqual(len(projects.get(pid)['cuts'][0]['guides']),2)
   self.assertFalse(video_media.asset_path(pid,'clip_'+format(3,'032x')).exists())
 def test_multiple_assets_snapshot_and_upload(self):
  from contextlib import nullcontext
  from io import BytesIO
  guides=[{'kind':'image','frame_idx':0},{'kind':'image','frame_idx':24},{'kind':'video','frame_idx':48,'frames':22}]
  cfg=video.settings({'generation_mode':'guide','prompt':'Continue','guides':guides});cfg['_guides_bytes']=[PNG,PNG,b'clip'];cfg['_thumbnail_bytes']=PNG
  uploads=[];graphs=[]
  def http(url,body=None,**kw):
   if url.endswith('/prompt'):graphs.append(body['prompt']);return {'prompt_id':'pid'}
   return {'pid':{'outputs':{'15':{'videos':[{'filename':'out.mp4'}]}}}}
  bridge={'image_resources':lambda *a:nullcontext(),'upload_bytes_to_comfy':lambda data,name:(uploads.append(data) or name),'http_json':http,'comfy_url':lambda:'http://local','release_comfy_vram':lambda:None}
  with tempfile.TemporaryDirectory() as d,patch.object(video,'fit_frame',side_effect=lambda raw,cfg:raw) as image_fit,patch.object(video,'fit_guide_video',side_effect=lambda raw,cfg:raw) as clip_fit,patch.object(video,'DATA',Path(d)),patch.object(video,'JOBS',{}),patch.object(video,'WORK',threading.Lock()),patch.object(video.time,'sleep'),patch.object(video.urllib.request,'urlopen',return_value=BytesIO(b'mp4')):
   jid='vid_'+'a'*32;video.JOBS[jid]={'id':jid,'status':'running'};video.WORK.acquire();video.run(jid,cfg,[],bridge)
   self.assertEqual(video.JOBS[jid]['status'],'completed',video.JOBS[jid]);self.assertEqual(uploads,[PNG,PNG,b'clip']);self.assertEqual(image_fit.call_count,2);self.assertEqual(clip_fit.call_count,1)
   saved=json.loads(video.path_for(jid,'.json').read_bytes());self.assertEqual(len(saved['guides']),3)
   self.assertTrue(video.path_for(jid,'.guide_2.mp4').is_file());self.assertEqual(graphs[0]['8']['inputs']['conditioning'],['115',0])
