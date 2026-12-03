import base64
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import video
import video_projects as projects
import video_export as export
import video_export_worker as worker

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')
HAS_AV = bool(importlib.util.find_spec('av') and importlib.util.find_spec('numpy'))


class ExportSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(patch.stopall)
        root = Path(self.temp.name)
        patch.object(projects, 'DATA', root / 'projects').start()
        patch.object(export, 'EXPORT_TEMP', self.temp).start()
        patch.object(video, 'DATA', root / 'videos').start()
        video.DATA.mkdir()
        self.bridge = {'get_previous_image_bytes': lambda _: PNG}
        self.project = projects.create({'title':'書き出しテスト'}, self.bridge)
        self.pid = self.project['id']
        self.project=projects.change({'project_id':self.pid,'action':'add','after_cut_id':self.project['cuts'][0]['id']},self.bridge)['project']

    def adopt(self, index, digit):
        vid = 'vid_' + digit * 32
        video.path_for(vid).write_bytes(b'video')
        video.path_for(vid, '.json').write_bytes(json.dumps({'id': vid, 'width': 640, 'height': 640}).encode())
        projects.attach(self.pid, self.project['cuts'][index]['id'], vid)
        return vid

    def test_empty_selection_and_invalid_ids(self):
        with self.assertRaises(ValueError):
            export.snapshot(self.pid)
        with self.assertRaises(ValueError):
            export.folder(self.pid, '../outside')
        with self.assertRaises(ValueError):
            export.folder('../outside', 'export_'+'a'*32)

    def test_export_is_an_immutable_selection_snapshot(self):
        first = self.adopt(0, 'a')
        second = self.adopt(1, 'b')
        spec = export.snapshot(self.pid)
        self.assertEqual([c['video_id'] for c in spec['cuts']], [first, second])
        self.assertEqual(len(spec['inputs']), 2)
        projects.change({'project_id': self.pid, 'cut_id': self.project['cuts'][1]['id'], 'action': 'move', 'direction': -1}, self.bridge)
        self.assertEqual([c['video_id'] for c in spec['cuts']], [first, second])
        self.assertEqual([c['video_id'] for c in export.snapshot(self.pid)['cuts']], [second, first])

    def test_delivered_export_leaves_no_project_history_or_temporary_copy(self):
        from io import BytesIO
        from unittest.mock import Mock
        eid = 'export_' + 'f' * 32
        target = export.folder(self.pid, eid)
        target.mkdir(parents=True)
        (target / 'state.json').write_text(json.dumps({'status': 'completed', 'project_title': 'Test'}), encoding='utf-8')
        (target / 'output.mp4').write_bytes(b'rendered mp4')
        (target / '.ready').touch()
        handler = Mock(wfile=BytesIO())
        with patch('media_tools.settings',return_value={'remove_metadata':False}):
            export.download(handler, self.pid, eid)
        self.assertEqual(handler.wfile.getvalue(), b'rendered mp4')
        self.assertIn('attachment', next(call.args[1] for call in handler.send_header.call_args_list if call.args[0] == 'Content-Disposition'))
        self.assertFalse(target.exists())
        self.assertFalse((projects.project_dir(self.pid) / 'exports').exists())
        self.assertNotIn('exports', projects.get(self.pid))

    def test_state_replace_retries_transient_windows_access_denied(self):
        target = Path(self.temp.name) / 'state.json'
        error = PermissionError('temporarily busy')
        error.winerror = 5
        original_replace = Path.replace
        with patch.object(Path, 'replace', autospec=True, side_effect=[error, error, target]) as replace:
            worker.save_state(target, {'status': 'running'})
        self.assertEqual(replace.call_count, 3)
        original_replace(target.with_suffix('.tmp'), target)
        self.assertEqual(json.loads(target.read_bytes())['status'], 'running')

    def test_running_export_blocks_removal_of_its_input_until_worker_finishes(self):
        from api_errors import RequestBusyError
        from types import SimpleNamespace
        vid = self.adopt(0, 'a')
        cut = self.project['cuts'][0]
        removal = {'project_id': self.pid, 'cut_id': cut['id'], 'action': 'remove_take', 'video_id': vid}
        with patch.object(export, 'find_python', return_value=sys.executable), patch.object(export.threading, 'Thread') as thread:
            item = export.launch(self.pid)
        try:
            with self.assertRaises(RequestBusyError):
                projects.change(removal, self.bridge)
        finally:
            with patch.object(export.subprocess, 'run', return_value=SimpleNamespace(returncode=1)), patch.object(export.threading, 'Timer'):
                export.run(*thread.call_args.kwargs['args'])
        self.assertEqual(export.state(self.pid, item['id'])['status'], 'error')
        self.assertEqual(projects.change(removal, self.bridge)['project']['cuts'][0]['takes'], [])

    def test_continuous_preview_respects_selected_ranges(self):
        import shutil,subprocess
        if not shutil.which('node'):self.skipTest('Node.js unavailable')
        js=(Path(__file__).resolve().parents[1]/'app/video_projects.js').read_text(encoding='utf-8')
        preview=js[js.index(' async function preview(){'):js.index(' let exportBusy')]
        script="""
const assert=require('assert');let player;
const project={title:'test',cuts:[{title:'a',adopted_video_id:'a',take_ranges:{a:{start:1,end:2}}},{title:'b',adopted_video_id:'b',take_ranges:{b:{start:.5,end:1}}}],video_items:{a:{id:'a',url:'a'},b:{id:'b',url:'b'}}};
const flush=async()=>{};
const node=(tag)=>{const e={append(){},addEventListener(){},play:()=>Promise.resolve(),pause(){this.paused=true},currentTime:0};if(tag==='video')player=e;return e;};
const dialog=()=>node('dialog');const button=(label,fn)=>({onclick:fn});
"""+preview+"""
(async()=>{await preview();player.onloadedmetadata();assert.equal(player.currentTime,1);player.currentTime=2;player.ontimeupdate();assert.equal(player.src,'b');player.onloadedmetadata();assert.equal(player.currentTime,.5);player.currentTime=.1;player.onseeking();assert.equal(player.currentTime,.5);player.currentTime=1;player.ontimeupdate();assert(player.paused);console.log('Preview ranges OK');})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result=subprocess.run(['node','-e',script],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_trim_ranges_validate_persist_per_take_and_snapshot(self):
        first=self.adopt(0,'a');second=self.adopt(1,'b');cid=self.project['cuts'][0]['id']
        for vid in (first,second):
            meta=json.loads(video.path_for(vid,'.json').read_bytes());meta['actual_duration']=6
            video.path_for(vid,'.json').write_bytes(json.dumps(meta).encode())
        def trim(**kw):return projects.change({'project_id':self.pid,'cut_id':cid,'video_id':first,'action':'trim',**kw},self.bridge)
        for start,end in [(-1,3),(3,3),(4,2),(0,7),(float('nan'),3),(0,float('inf'))]:
            with self.assertRaises(ValueError):trim(start=start,end=end)
        trim(start=1,end=4)
        spec=export.snapshot(self.pid)
        self.assertEqual((spec['inputs'][0]['trim_start'],spec['inputs'][0]['trim_end']),(1,4))
        self.assertEqual(spec['cuts'][0]['range'],{'start':1,'end':4})
        projects.attach(self.pid,cid,second,adopt=True)
        self.assertEqual(projects.adopted_range(projects.read(self.pid)['cuts'][0],projects.video_item(second)),{'start':0,'end':6})
        projects.change({'project_id':self.pid,'cut_id':cid,'action':'adopt','video_id':first},self.bridge)
        self.assertEqual(export.snapshot(self.pid)['inputs'][0]['trim_start'],1)
        trim(reset=True)
        self.assertEqual(export.snapshot(self.pid)['inputs'][0]['trim_start'], 0)

    def make_clip(self, path, width, height, color, frames, fps, audio=False):
        import av
        import numpy as np
        from fractions import Fraction
        with av.open(str(path), 'w') as out:
            stream = out.add_stream('libx264', rate=fps)
            stream.width, stream.height, stream.pix_fmt = width, height, 'yuv420p'
            if audio:
                sound = out.add_stream('aac', rate=32000)
                sound.layout = 'mono'
            pixels = np.empty((height,width,3),dtype=np.uint8)
            pixels[:] = color
            for n in range(frames):
                frame = av.VideoFrame.from_ndarray(pixels,format='rgb24')
                frame.pts, frame.time_base = n, Fraction(1,fps)
                for packet in stream.encode(frame):out.mux(packet)
            for packet in stream.encode():out.mux(packet)
            if audio:
                samples = int(frames/fps*32000)
                data = (np.sin(np.arange(samples)*2*np.pi*440/32000)*0.2).astype(np.float32).reshape(1,-1)
                if audio=='delayed':data[:,:samples//2]=0
                frame = av.AudioFrame.from_ndarray(data,format='fltp',layout='mono')
                frame.sample_rate, frame.pts, frame.time_base = 32000,0,Fraction(1,32000)
                for packet in sound.encode(frame):out.mux(packet)
                for packet in sound.encode():out.mux(packet)

    def test_mixed_aspect_fps_and_missing_audio(self):
        import av
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_clip(root/'red.mp4',320,240,(255,0,0),6,24,True)
            self.make_clip(root/'blue.mp4',160,240,(0,0,255),3,12,False)
            spec={'id':'export_'+'a'*32,'width':320,'height':240,'cuts':[{},{}], 'inputs':[{'path':str(root/'red.mp4'),'cut_title':'red'},{'path':str(root/'blue.mp4'),'cut_title':'blue'}]}
            worker.render(spec,root/'out.mp4',root/'state.json')
            with av.open(str(root/'out.mp4')) as out:
                frames=list(out.decode(video=0))
                self.assertEqual(len(frames),12)
                self.assertGreater(frames[0].to_ndarray(format='rgb24')[120,160,0],200)
                last=frames[-1].to_ndarray(format='rgb24')
                self.assertGreater(last[120,160,2],200)
                self.assertLess(last[120,10].max(),20)
            with av.open(str(root/'out.mp4')) as out:
                audio=np.concatenate([f.to_ndarray() for f in out.decode(audio=0)],axis=1)
                self.assertAlmostEqual(float(out.streams.audio[0].duration*out.streams.audio[0].time_base),0.5,places=3)
                self.assertGreater(np.abs(audio[:,2000:10000]).mean(),0.05)
                self.assertLess(np.abs(audio[:,15000:22000]).mean(),0.005)
            state=json.loads((root/'state.json').read_bytes())
            self.assertEqual((state['status'],state['frames'],state['duration']),('completed',12,0.5))

    def test_trimmed_video_and_audio_are_concatenated(self):
        import av,numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.make_clip(root/'red.mp4',320,240,(255,0,0),48,24,'delayed')
            self.make_clip(root/'blue.mp4',320,240,(0,0,255),24,24,False)
            spec={'id':'export_'+'e'*32,'width':320,'height':240,'cuts':[{},{}],'inputs':[{'path':str(root/'red.mp4'),'cut_title':'red','trim_start':1,'trim_end':1.5},{'path':str(root/'blue.mp4'),'cut_title':'blue','trim_start':.25,'trim_end':.75}]}
            worker.render(spec,root/'out.mp4',root/'state.json')
            with av.open(str(root/'out.mp4')) as out:
                frames=list(out.decode(video=0));self.assertEqual(len(frames),24)
                self.assertGreater(frames[11].to_ndarray(format='rgb24')[120,160,0],200)
                self.assertGreater(frames[12].to_ndarray(format='rgb24')[120,160,2],200)
            with av.open(str(root/'out.mp4')) as out:
                audio=np.concatenate([f.to_ndarray() for f in out.decode(audio=0)],axis=1)
                self.assertGreater(np.abs(audio[:,3000:20000]).mean(),.05)
                self.assertLess(np.abs(audio[:,30000:45000]).mean(),.005)
                self.assertAlmostEqual(float(out.streams.audio[0].duration*out.streams.audio[0].time_base),1,places=3)
            self.assertEqual(json.loads((root/'state.json').read_bytes())['duration'],1)

    def test_failure_does_not_publish_partial_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            spec={'id':'export_'+'b'*32,'width':320,'height':240,'inputs':[{'path':str(root/'missing.mp4'),'cut_title':'missing'}]}
            with self.assertRaises(Exception):worker.render(spec,root/'out.mp4',root/'state.json')
            self.assertFalse((root/'out.mp4').exists())
            self.assertFalse((root/'out.partial.mp4').exists())
            self.assertEqual(json.loads((root/'state.json').read_bytes())['status'],'error')


if __name__ == '__main__':
    unittest.main()
