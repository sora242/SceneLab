import base64,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video,video_media,video_projects as projects
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')
class LastFrameTests(unittest.TestCase):
 def test_extracts_once_and_reuses_exact_cached_image(self):
  with tempfile.TemporaryDirectory() as d,patch.object(video,'DATA',Path(d)),patch.object(video_media.video_export,'find_python',return_value='python'):
   vid='vid_'+'a'*32;video.path_for(vid).write_bytes(b'mp4')
   def run(command,**kwargs):Path(command[-1]).write_bytes(PNG);return SimpleNamespace(returncode=0)
   with patch.object(video_media.subprocess,'run',side_effect=run) as worker:
    self.assertEqual(video_media.last_frame_path(vid).read_bytes(),PNG)
    self.assertEqual(video_media.last_frame_path(vid).read_bytes(),PNG);self.assertEqual(worker.call_count,1)
    self.assertIn('--last',worker.call_args.args[0])
 def test_first_frame_preserves_input_thumbnail_and_has_its_own_cache(self):
  with tempfile.TemporaryDirectory() as d,patch.object(video,'DATA',Path(d)),patch.object(video_media.video_export,'find_python',return_value='python'):
   vid='vid_'+'a'*32
   video.path_for(vid).write_bytes(b'mp4')
   video.path_for(vid,'.png').write_bytes(b'input image')
   def run(command,**kwargs):
    Path(command[-1]).write_bytes(PNG)
    return SimpleNamespace(returncode=0)
   with patch.object(video_media.subprocess,'run',side_effect=run) as worker:
    first=video_media.first_frame_path(vid)
    self.assertEqual(first.name,vid+'.start.png')
    self.assertEqual(first.read_bytes(),PNG)
    self.assertEqual(video_media.first_frame_path(vid),first)
    self.assertEqual(worker.call_count,1)
    self.assertIn('--first',worker.call_args.args[0])
   self.assertEqual(video.path_for(vid,'.png').read_bytes(),b'input image')
 def test_source_selection_copies_frame_into_scene_owned_image(self):
  with tempfile.TemporaryDirectory() as d,patch.object(projects,'DATA',Path(d)),patch.object(video_media,'last_frame_path') as frame:
   path=Path(d)/'frame.png';path.write_bytes(PNG);frame.return_value=path
   p=projects.create({'title':'Frame'},{});pid=p['id'];cid=p['cuts'][0]['id'];vid='vid_'+'b'*32
   p=projects.change({'project_id':pid,'cut_id':cid,'action':'source','source':{'video_last_frame':vid}},{})['project']
   self.assertEqual(projects.source(pid,cid),PNG)
   frame.assert_called_once_with(vid)
 def test_failed_extraction_does_not_leave_cache(self):
  with tempfile.TemporaryDirectory() as d,patch.object(video,'DATA',Path(d)),patch.object(video_media.video_export,'find_python',return_value='python'):
   vid='vid_'+'a'*32;video.path_for(vid).write_bytes(b'mp4')
   with patch.object(video_media.subprocess,'run',return_value=SimpleNamespace(returncode=1)):
    with self.assertRaises(ValueError):video_media.last_frame_path(vid)
   self.assertFalse(video.path_for(vid,'.end.png').exists());self.assertFalse(video.path_for(vid,'.end.tmp.png').exists())
 def test_missing_or_invalid_video_id_rejected(self):
  with tempfile.TemporaryDirectory() as d,patch.object(video,'DATA',Path(d)):
   for vid in ['../bad','vid_'+'a'*32]:
    with self.assertRaises(ValueError):video_media.last_frame_path(vid)
if __name__=='__main__':unittest.main()
