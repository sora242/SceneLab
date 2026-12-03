import io,json,struct,sys,tempfile,unittest,zlib,importlib.util
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import media_tools as tools
HAS_AV=bool(importlib.util.find_spec('av') and importlib.util.find_spec('numpy'))
HAS_PIL=bool(importlib.util.find_spec('PIL'))
def chunk(kind,payload):return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
def png():
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'tEXt',b'prompt\x00secret workflow')+chunk(b'eXIf',b'secret EXIF')+chunk(b'IDAT',zlib.compress(b'\0\xff\0\0'))+chunk(b'IEND',b'')
class MediaSettingsTests(unittest.TestCase):
 def test_default_off_and_persistence(self):
  with tempfile.TemporaryDirectory() as d,patch.object(tools,'SETTINGS',Path(d)/'settings.json'):
   self.assertFalse(tools.settings()['remove_metadata']);self.assertEqual(tools.response_image(png(),'image/png'),png())
   tools.configure({'remove_metadata':True});self.assertNotIn(b'secret',tools.response_image(png(),'image/png'))
   self.assertTrue(tools.settings()['remove_metadata'])
   with self.assertRaises(ValueError):tools.configure({'remove_metadata':'yes'})
   tools.configure({'remove_metadata':False});self.assertEqual(tools.response_image(png(),'image/png'),png())
 def test_png_is_lossless_and_rejects_broken_data(self):
  original=png();clean=tools.strip_image(original);self.assertNotIn(b'secret',clean)
  def chunks(raw):
   offset=8;result={}
   while offset<len(raw):
    size=int.from_bytes(raw[offset:offset+4],'big');result[raw[offset+4:offset+8]]=raw[offset+8:offset+8+size];offset+=size+12
   return result
  self.assertEqual(chunks(original)[b'IDAT'],chunks(clean)[b'IDAT']);self.assertEqual(chunks(original)[b'IHDR'],chunks(clean)[b'IHDR'])
  with self.assertRaises(ValueError):tools.strip_image(original[:-20])
 def test_common_http_image_response_and_streamed_sources(self):
  import app,video
  with patch.object(tools,'settings',return_value={'remove_metadata':True}):
   handler=object.__new__(app.Handler);handler.wfile=io.BytesIO();handler.send_response=Mock();handler.send_header=Mock();handler.end_headers=Mock()
   app.Handler.send_bytes(handler,200,png(),'image/png')
   self.assertNotIn(b'secret',handler.wfile.getvalue())
   with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'source.png';path.write_bytes(png());handler.wfile=io.BytesIO();handler.headers={};video.serve_path(handler,path,'image/png')
    self.assertNotIn(b'secret',handler.wfile.getvalue());self.assertEqual(path.read_bytes(),png())
 def test_mp4_range_delivery_uses_clean_copy_and_off_uses_original(self):
  import video
  with tempfile.TemporaryDirectory() as d:
   original=Path(d)/'video.mp4';clean=Path(d)/'clean.mp4';original.write_bytes(b'original');clean.write_bytes(b'0123456789')
   handler=Mock(headers={'Range':'bytes=2-5'},wfile=io.BytesIO())
   with patch.object(tools,'settings',return_value={'remove_metadata':True}),patch.object(tools,'clean_video_path',return_value=clean):video.serve_path(handler,original)
   self.assertEqual(handler.wfile.getvalue(),b'2345');handler.send_response.assert_called_once_with(206)
   self.assertIn(('Content-Range','bytes 2-5/10'),[c.args for c in handler.send_header.call_args_list])
   handler=Mock(headers={},wfile=io.BytesIO())
   with patch.object(tools,'settings',return_value={'remove_metadata':False}):video.serve_path(handler,original)
   self.assertEqual(handler.wfile.getvalue(),b'original')
 def test_export_download_uses_clean_copy(self):
  import video_export as export
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);folder=root/'export';folder.mkdir();(folder/'output.mp4').write_bytes(b'original');clean=root/'clean.mp4';clean.write_bytes(b'clean')
   handler=Mock(wfile=io.BytesIO())
   with patch.object(export,'folder',return_value=folder),patch.object(export,'state',return_value={'status':'completed','project_title':'Test'}),patch.object(tools,'settings',return_value={'remove_metadata':True}),patch.object(tools,'clean_video_path',return_value=clean):export.download(handler,'project','export')
   self.assertEqual(handler.wfile.getvalue(),b'clean');self.assertFalse(clean.exists())
class MetadataSettingsUITests(unittest.TestCase):
 def test_toggle_refreshes_enlarged_images_and_persists(self):
  import shutil,subprocess
  if not shutil.which('node'):self.skipTest('Node.js unavailable')
  source=(Path(__file__).resolve().parents[1]/'app/model_settings.js').read_text(encoding='utf-8')
  code=source[source.index(' function mediaToolsCard(){'):source.index(' function button(text,action)')]
  script=r"""
const assert=require('assert'),images=[{src:'/gallery-image?id=chosen',getAttribute(){return this.src}},{src:'/image?filename=example.png',getAttribute(){return this.src}}];let enabled=false,calls=[];
const location={href:'http://localhost:8000/',origin:'http://localhost:8000'};
function node(){return {children:[],attrs:{},classList:{toggle(){}},append(...items){this.children.push(...items)},setAttribute(k,v){this.attrs[k]=v}};}
const document={createElement:()=>node(),createTextNode:text=>({textContent:text}),querySelectorAll:()=>images};const button=(text,action)=>{const b=node();b.textContent=text;b.onclick=action;return b};
const api=async(path,body)=>{calls.push({path,body});if(body)enabled=body.remove_metadata;return {remove_metadata:enabled}};
"""+code+r"""
(async()=>{const card=mediaToolsCard();await Promise.resolve();await Promise.resolve();const toggle=card.children.flatMap(e=>[e,...e.children||[]]).find(e=>e.id==='removeMediaMetadata');assert.equal(toggle.type,'checkbox');assert.equal(toggle.checked,false);toggle.checked=true;await toggle.onchange();assert(enabled);assert.equal(toggle.checked,true);assert(images.every(i=>i.src.includes('_media_policy=')));toggle.checked=false;await toggle.onchange();assert(!enabled);assert.equal(toggle.checked,false);assert.equal(calls.filter(c=>c.body).length,2);console.log('Metadata settings toggle and image refresh verified');})().catch(e=>{console.error(e);process.exitCode=1});
"""
  result=subprocess.run(['node','-e',script],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)

@unittest.skipUnless(HAS_PIL,'Pillow required')
class ImagePixelTests(unittest.TestCase):
 def test_png_jpeg_webp_pixels_unchanged(self):
  from PIL import Image
  for fmt in ('PNG','JPEG','WEBP'):
   buf=io.BytesIO();image=Image.new('RGB',(32,24),'red');exif=Image.Exif();exif[0x010e]='secret description'
   image.save(buf,format=fmt,exif=exif);raw=buf.getvalue();clean=tools.strip_image(raw)
   self.assertNotIn(b'secret',clean)
   with Image.open(io.BytesIO(raw)) as a,Image.open(io.BytesIO(clean)) as b:self.assertEqual(a.convert('RGB').tobytes(),b.convert('RGB').tobytes())
@unittest.skipUnless(HAS_AV,'PyAV and NumPy required')
class VideoMetadataTests(unittest.TestCase):
 def test_remux_tags_packets_pixels_audio_and_cache(self):
  import av,numpy as np
  from fractions import Fraction
  import media_tools_worker,video_export
  with tempfile.TemporaryDirectory() as d,patch.object(tools,'CACHE',Path(d)/'cache'),patch.object(video_export,'find_python',return_value=sys.executable):
   original=Path(d)/'original.mp4'
   with av.open(str(original),'w') as out:
    out.metadata.update(prompt='secret prompt',workflow='secret workflow',title='secret title',creation_time='2020-01-01T00:00:00Z')
    vs=out.add_stream('libx264',rate=24);vs.width=32;vs.height=32;vs.pix_fmt='yuv420p';vs.metadata['title']='secret stream'
    audio=out.add_stream('aac',rate=48000);audio.layout='stereo'
    for i in range(12):
     frame=av.VideoFrame.from_ndarray(np.full((32,32,3),i*15,dtype=np.uint8),format='rgb24');frame.pts=i;frame.time_base=Fraction(1,24)
     for packet in vs.encode(frame):out.mux(packet)
    for packet in vs.encode():out.mux(packet)
    samples=av.AudioFrame.from_ndarray(np.zeros((2,24000),dtype=np.float32),format='fltp',layout='stereo');samples.sample_rate=48000;samples.pts=0;samples.time_base=Fraction(1,48000)
    for packet in audio.encode(samples):out.mux(packet)
    for packet in audio.encode():out.mux(packet)
   before=original.read_bytes();target=tools.clean_video_path(original);self.assertEqual(tools.clean_video_path(original),target)
   self.assertEqual(original.read_bytes(),before)
   with av.open(str(target)) as clean:
    self.assertFalse({'prompt','workflow','title','comment','creation_time','encoder'} & set(clean.metadata))
    for stream in clean.streams:self.assertNotIn('secret',str(stream.metadata))
   for kind in ('video','audio'):
    decoded=[]
    for path in (original,target):
     with av.open(str(path)) as source:decoded.append([(f.pts,bytes(f.to_ndarray())) for f in source.decode(**{kind:0})])
    self.assertEqual(decoded[0],decoded[1])
