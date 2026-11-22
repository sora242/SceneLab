import io,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video,video_projects
try:
 from PIL import Image
 from video_frame_fit_worker import fit_image
except ImportError:Image=None
class FrameFitSettingsTests(unittest.TestCase):
 def test_default_and_cover_persistence(self):
  self.assertEqual(video_projects.cut_settings({})['frame_fit'],'contain')
  self.assertEqual(video_projects.cut_settings({'frame_fit':'cover'})['frame_fit'],'cover')
  with self.assertRaises(ValueError):video_projects.cut_settings({'frame_fit':'stretch'})
@unittest.skipIf(Image is None,'Pillow is unavailable in this Python')
class FrameFitPixelTests(unittest.TestCase):
 def source(self,size):
  image=Image.new('RGB',size,'red');buf=io.BytesIO();image.save(buf,format='PNG');return buf.getvalue()
 def test_portrait_contain_adds_side_bars(self):
  image=Image.open(io.BytesIO(fit_image(self.source((100,200)),640,640,'contain')))
  self.assertEqual(image.size,(640,640));self.assertEqual(image.getpixel((0,320)),(0,0,0));self.assertEqual(image.getpixel((320,320)),(255,0,0))
 def test_landscape_contain_adds_top_bottom_bars(self):
  image=Image.open(io.BytesIO(fit_image(self.source((200,100)),640,640,'contain')))
  self.assertEqual(image.getpixel((320,0)),(0,0,0));self.assertEqual(image.getpixel((320,320)),(255,0,0))
 def test_cover_fills_canvas_without_distortion_or_bars(self):
  image=Image.open(io.BytesIO(fit_image(self.source((100,200)),640,640,'cover')))
  self.assertEqual(image.size,(640,640));self.assertEqual(image.getpixel((0,0)),(255,0,0))
 def test_pipeline_worker_and_same_size_passthrough(self):
  import video_export
  from unittest.mock import patch
  raw=self.source((100,200))
  with patch.object(video_export,'find_python',return_value=sys.executable):
   fitted=video.fit_frame(raw,{'width':640,'height':640,'frame_fit':'contain'})
  self.assertEqual(Image.open(io.BytesIO(fitted)).size,(640,640))
  self.assertEqual(video.fit_frame(fitted,{'width':640,'height':640}),fitted)

 def test_video_guide_contain_cover_and_frame_timing(self):
  import importlib.util
  if not importlib.util.find_spec('av'):self.skipTest('PyAV unavailable')
  import av
  from fractions import Fraction
  from video_frame_fit_worker import fit_video
  source=io.BytesIO()
  with av.open(source,'w',format='mp4') as out:
   encoder=out.add_stream('libx264',rate=24);encoder.width=80;encoder.height=160;encoder.pix_fmt='yuv420p'
   image=Image.new('RGB',(80,160),'red');image.paste('green',(0,0,80,40));image.paste('blue',(0,120,80,160))
   for i in range(22):
    frame=av.VideoFrame.from_image(image);frame.pts=i;frame.time_base=Fraction(1,24)
    for packet in encoder.encode(frame):out.mux(packet)
   for packet in encoder.encode():out.mux(packet)
  raw=source.getvalue()
  for mode in ('contain','cover'):
   import video_export
   from unittest.mock import patch
   with patch.object(video_export,'find_python',return_value=sys.executable):
    fitted=video.fit_guide_video(raw,{'width':320,'height':320,'frame_fit':mode})
   with av.open(io.BytesIO(fitted)) as result:
    frames=list(result.decode(video=0));self.assertEqual(len(frames),22)
    self.assertEqual((frames[0].width,frames[0].height),(320,320))
    self.assertAlmostEqual(float(frames[-1].time),21/24,places=5)
    pixels=frames[0].to_image()
    if mode=='contain':
     self.assertLess(max(pixels.getpixel((5,160))),15)
     self.assertGreater(pixels.getpixel((160,5))[1],80)
     self.assertGreater(pixels.getpixel((160,315))[2],200)
    else:
     self.assertGreater(pixels.getpixel((5,160))[0],200)
     self.assertGreater(pixels.getpixel((160,5))[0],200)
  self.assertEqual(fit_video(raw,80,160,'contain'),raw)
