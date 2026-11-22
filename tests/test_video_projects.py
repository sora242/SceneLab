import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import video
import video_projects as projects

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZkAAAAASUVORK5CYII=')


class VideoProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.addCleanup(patch.stopall)
        patch.object(projects, 'DATA', root / 'projects').start()
        patch.object(video, 'DATA', root / 'videos').start()
        video.DATA.mkdir()
        self.bridge = {'get_previous_image_bytes': lambda _: PNG}
        self.project = projects.create({'title': 'テスト作品'}, self.bridge)
        self.pid = self.project['id']
        self.cid = self.project['cuts'][0]['id']
        projects.change({'project_id':self.pid,'cut_id':self.cid,'action':'source','source':{'gallery_id':'img_test'}},self.bridge)
        projects.change({'project_id':self.pid,'action':'add','after_cut_id':self.cid},self.bridge)
        self.project=projects.change({'project_id':self.pid,'action':'add','after_cut_id':projects.get(self.pid)['cuts'][-1]['id']},self.bridge)['project']

    def change(self, action, **extra):
        return projects.change({'action': action, 'project_id': self.pid, 'cut_id': self.cid, **extra}, self.bridge)['project']

    def add_video(self, digit):
        vid = 'vid_' + digit * 32
        video.path_for(vid).write_bytes(b'mp4')
        video.path_for(vid, '.json').write_bytes(json.dumps({'id': vid, 'url': '/video-file?id=' + vid, 'actual_duration': 4.458, 'prompt': 'original prompt', 'seed': 12}).encode())
        return vid

    def test_duplicate_copies_material_and_adopted_candidate(self):
        vid = self.add_video('f')
        video.path_for(vid, '.reference_1.png').write_bytes(PNG)
        projects.attach(self.pid, self.cid, vid)
        source = projects.get(self.pid)['cuts'][0]
        result = self.change('duplicate')
        copied = result['cuts'][1]
        self.assertEqual(copied['title'], source['title'])
        self.assertNotEqual(copied['id'], source['id'])
        self.assertNotEqual(copied['source_id'], source['source_id'])
        self.assertEqual(projects.image_path(self.pid, copied['source_id']).read_bytes(), PNG)
        self.assertNotEqual(copied['takes'], source['takes'])
        self.assertEqual(copied['adopted_video_id'], copied['takes'][0])
        self.assertEqual(video.path_for(copied['takes'][0], '.reference_1.png').read_bytes(), PNG)
        self.change('delete')
        self.assertTrue(video.path_for(copied['takes'][0]).is_file())
        self.assertTrue(projects.image_path(self.pid, copied['source_id']).is_file())

    def test_switching_turbo_resets_scene_sampling(self):
        cut = self.change('edit', patch={'sampler_name': 'euler_ancestral', 'scheduler': 'beta'})['cuts'][0]
        self.assertEqual((cut['sampler_name'], cut['scheduler']), ('euler_ancestral', 'beta'))
        cut = self.change('edit', patch={'turbo_variant': '4step', 'steps': 4})['cuts'][0]
        self.assertEqual((cut['sampler_name'], cut['scheduler']), ('', ''))
        cut = self.change('edit', patch={'sampler_name': 'res_multistep'})['cuts'][0]
        self.assertEqual(cut['sampler_name'], 'res_multistep')

    def test_reuse_candidate_prompt_with_optional_materials(self):
        vid = self.add_video('1')
        metadata = video.path_for(vid, '.json')
        item = json.loads(metadata.read_bytes())
        item.update(generation_mode='fl2v', motion_request='Walk slowly', frame_fit='cover', prompt_shot_count=3,
                    material_snapshot={'first_frame_description': 'Start', 'last_frame_description': 'End'})
        metadata.write_text(json.dumps(item), encoding='utf-8')
        video.path_for(vid, '.reference_1.png').write_bytes(b'candidate-start')
        video.path_for(vid, '.last.png').write_bytes(b'candidate-end')
        projects.attach(self.pid, self.cid, vid)
        before = projects.get(self.pid)['cuts'][0]
        cut = self.change('reuse_take_prompt', video_id=vid, include_materials=False)['cuts'][0]
        self.assertEqual((cut['motion_request'], cut['prompt'], cut['prompt_shot_count']), ('Walk slowly', 'original prompt', 3))
        self.change('edit', patch={'prompt_shot_count': 5})
        self.assertEqual((cut['source_id'], cut['generation_mode']), (before['source_id'], before['generation_mode']))
        cut = self.change('reuse_take_prompt', video_id=vid, include_materials=True)['cuts'][0]
        self.assertEqual((cut['generation_mode'], cut['frame_fit'], cut['prompt_shot_count']), ('fl2v', 'cover', 3))
        self.assertEqual((cut['first_frame_description'], cut['last_frame_description']), ('Start', 'End'))
        self.assertEqual(projects.image_path(self.pid, cut['source_id']).read_bytes(), b'candidate-start')
        self.assertEqual(projects.image_path(self.pid, cut['last_source_id']).read_bytes(), b'candidate-end')
        self.assertEqual(cut['takes'], before['takes'])
        self.assertEqual(cut['adopted_video_id'], before['adopted_video_id'])
        self.assertEqual(json.loads(metadata.read_bytes()), item)

    def test_reuse_shot_count_supports_legacy_history_and_explicit_auto(self):
        vid = self.add_video('5')
        projects.attach(self.pid, self.cid, vid)
        self.change('edit', patch={'prompt_shot_count': 2})
        metadata = video.path_for(vid, '.json')
        item = json.loads(metadata.read_bytes())
        cut = self.change('reuse_take_prompt', video_id=vid)['cuts'][0]
        self.assertEqual(cut['prompt_shot_count'], 2)
        item['llm_prompt_source'] = {'shot_count': '4'}
        metadata.write_text(json.dumps(item), encoding='utf-8')
        cut = self.change('reuse_take_prompt', video_id=vid)['cuts'][0]
        self.assertEqual(cut['prompt_shot_count'], 4)
        item['prompt_shot_count'] = ''
        metadata.write_text(json.dumps(item), encoding='utf-8')
        cut = self.change('reuse_take_prompt', video_id=vid)['cuts'][0]
        self.assertEqual(cut['prompt_shot_count'], '')

    def test_reuse_copies_reference_and_guide_video_snapshots(self):
        import video_media

        for digit, mode in [('3', 'reference'), ('4', 'guide')]:
            with self.subTest(mode=mode):
                vid = self.add_video(digit)
                metadata = video.path_for(vid, '.json')
                item = json.loads(metadata.read_bytes())
                clip = {'asset': 'clip_' + digit * 32, 'project_id': self.pid, 'frames': 56 if mode == 'guide' else 48,
                        'duration': 56/24 if mode == 'guide' else 2, 'start': 1.0, 'description': 'Walk'}
                if mode == 'reference':
                    item.update(references=[{'role': 'character', 'retention': 'Person', 'description': 'Coat'}],
                                reference_videos=[clip], reference_count=1)
                    suffix = '.refvideo_1.mp4'
                    video.path_for(vid, '.reference_1.png').write_bytes(b'reference')
                else:
                    item.update(guides=[{'kind': 'image', 'frame_idx': 1}, {**clip, 'kind': 'video', 'frame_idx': 9}])
                    suffix = '.guide_1.mp4'
                    video.path_for(vid, '.guide_0.png').write_bytes(b'guide')
                item.update(generation_mode=mode, motion_request='Walk slowly')
                metadata.write_text(json.dumps(item), encoding='utf-8')
                video.path_for(vid, suffix).write_bytes(b'clip')
                projects.attach(self.pid, self.cid, vid)
                with patch.object(video_media, 'write_frame_thumbnail', side_effect=lambda source, target: target.write_bytes(PNG)):
                    cut = self.change('reuse_take_prompt', video_id=vid, include_materials=True)['cuts'][0]
                self.assertEqual(cut['generation_mode'], mode)
                copied = cut['reference_videos'][0] if mode == 'reference' else cut['guides'][1]
                self.assertNotEqual(copied['asset'], clip['asset'])
                self.assertEqual(copied['description'], 'Walk')
                self.assertEqual(copied['start'], 1.0)
                self.assertEqual(video_media.asset_path(self.pid, copied['asset']).read_bytes(), b'clip')
                if mode == 'guide':
                    self.assertEqual(copied['frame_idx'], 9)
                    self.assertEqual(cut['guides'][0]['frame_idx'], 1)
                else:
                    self.assertEqual(cut['references'][0]['retention'], 'Person')

    def test_incomplete_candidate_materials_leave_scene_unchanged(self):
        vid = self.add_video('2')
        metadata = video.path_for(vid, '.json')
        item = json.loads(metadata.read_bytes())
        item.update(generation_mode='fl2v', motion_request='Walk slowly')
        metadata.write_text(json.dumps(item), encoding='utf-8')
        video.path_for(vid, '.reference_1.png').write_bytes(b'image')
        projects.attach(self.pid, self.cid, vid)
        before = projects.get(self.pid)
        files = set(projects.project_dir(self.pid).glob('source_*.png'))
        with self.assertRaisesRegex(ValueError, '素材'):
            self.change('reuse_take_prompt', video_id=vid, include_materials=True)
        self.assertEqual(projects.get(self.pid), before)
        self.assertEqual(set(projects.project_dir(self.pid).glob('source_*.png')), files)

    def test_reference_edits_and_reorder_preserve_scene_owned_files(self):
        cut = self.change('materials', operations=[{
            'action': 'references',
            'references': [{'gallery_id': 'img_test'}, {'gallery_id': 'img_test'}],
        }])['cuts'][0]
        assets = [ref['project_source']['asset'] for ref in cut['references']]
        cut = self.change('materials', operations=[{
            'action': 'references', 'references': [{**cut['references'][0], 'description': 'Blue coat'}, cut['references'][1]],
        }, {'action': 'move_material', 'kind': 'references', 'index': 0, 'direction': 1}])['cuts'][0]
        self.assertEqual([ref['project_source']['asset'] for ref in cut['references']], assets[::-1])
        self.assertEqual(cut['references'][1]['description'], 'Blue coat')

    def test_guide_order_moves_within_media_kind_and_image_can_be_replaced(self):
        cut = self.change('materials', operations=[
            {'action': 'media', 'kind': 'guide_image', 'source': {'gallery_id': 'img_test'}, 'description': 'First'},
            {'action': 'media', 'kind': 'guide_image', 'source': {'gallery_id': 'img_test'}, 'description': 'Second'},
        ])['cuts'][0]
        first = cut['guides'][0]
        cut = self.change('materials', operations=[
            {'action': 'replace_guide_image', 'guide_id': first['id'], 'source': {'gallery_id': 'img_test'}},
            {'action': 'move_material', 'kind': 'guide_image', 'index': 0, 'direction': 1},
        ])['cuts'][0]
        self.assertEqual([guide['description'] for guide in cut['guides']], ['Second', 'First'])
        self.assertEqual(cut['guides'][1]['id'], first['id'])
        self.assertNotEqual(cut['guides'][1]['source'], first['source'])

    def test_material_transaction_rolls_back_failed_changes(self):
        before = self.project['cuts'][0]
        files = set(projects.project_dir(self.pid).iterdir())
        with self.assertRaisesRegex(ValueError, 'PNG'):
            self.change('materials', operations=[
                {'action': 'last_source', 'source': {'gallery_id': 'img_test'}},
                {'action': 'source', 'source': {}},
            ])
        self.assertEqual(projects.get(self.pid)['cuts'][0], before)
        self.assertEqual(set(projects.project_dir(self.pid).iterdir()), files)

    def test_material_transaction_changes_only_target_scene(self):
        result = self.change('materials', operations=[
            {'action': 'last_source', 'source': {'gallery_id': 'img_test'}},
            {'action': 'material_fields', 'first_frame_description': 'First frame', 'frame_fit': 'cover'},
        ])
        self.assertTrue(result['cuts'][0]['last_source_id'])
        self.assertEqual(result['cuts'][0]['first_frame_description'], 'First frame')
        self.assertEqual(result['cuts'][0]['frame_fit'], 'cover')
        self.assertEqual(result['cuts'][1:], self.project['cuts'][1:])

    def test_prompt_status_tracks_instruction_and_source_changes(self):
        self.assertEqual(self.project['cuts'][0]['prompt_status'], 'missing')
        p = self.change('edit', patch={'motion_request': 'Wave', 'prompt': 'Wave slowly.'})
        self.assertEqual(p['cuts'][0]['prompt_status'], 'ready')
        p = self.change('edit', patch={'motion_request': 'Jump'})
        self.assertEqual(p['cuts'][0]['prompt_status'], 'stale')
        p = self.change('edit', patch={'motion_request': 'Wave'})
        self.assertEqual(p['cuts'][0]['prompt_status'], 'ready')
        p = self.change('source', source={'gallery_id': 'img_changed'})
        self.assertEqual(p['cuts'][0]['prompt_status'], 'stale')
        p = self.change('edit', patch={'prompt': 'Smile.'})
        self.assertEqual(p['cuts'][0]['prompt_status'], 'ready')

    def test_preparing_generation_with_the_same_source_preserves_prompt_status(self):
        p = self.change('edit', patch={'motion_request': 'Wave', 'prompt': 'Wave slowly.'})
        scene = p['cuts'][0]
        cfg = video.settings(scene)
        projects.prepare_generation(self.pid, self.cid, cfg, PNG)
        self.assertEqual(projects.get(self.pid)['cuts'][0]['prompt_status'], 'ready')

    def test_source_copy_and_reload(self):
        self.assertEqual(len(self.project['cuts']), 3)
        self.assertEqual(projects.source(self.pid, self.cid), PNG)
        self.bridge['get_previous_image_bytes'] = lambda _: b'changed or deleted'
        self.assertEqual(projects.source(self.pid,self.cid), PNG)
        self.assertEqual(projects.get(self.pid)['title'], 'テスト作品')
        self.assertEqual(projects.listing()[0]['id'], self.pid)

    def test_theme_only_creates_one_empty_scene(self):
        p=projects.create({'title':'空のテーマ'},self.bridge)
        self.assertEqual(len(p['cuts']),1)
        scene=p['cuts'][0]
        self.assertIsNone(scene['source_id'])
        self.assertIsNone(scene['source_url'])
        self.assertEqual(scene['references'],[])
        self.assertEqual(scene['prompt'],'')
        with self.assertRaises(ValueError):projects.source(p['id'],scene['id'])
        with self.assertRaises(ValueError):projects.create({'title':'   '},self.bridge)

    def test_insert_at_start_inherits_the_following_scene_settings(self):
        first = self.change('edit', patch={'generation_mode': 'fl2v', 'duration': 8, 'steps': 12, 'seed': 42, 'frame_fit': 'cover', 'prompt': 'Previous prompt'})['cuts'][0]
        result = projects.change({'project_id': self.pid, 'action': 'add'}, self.bridge)['project']
        new, following = result['cuts'][:2]
        self.assertEqual(following['id'], first['id'])
        self.assertEqual({key: new[key] for key in projects.SETTING_KEYS}, {key: first[key] for key in projects.SETTING_KEYS})
        self.assertIsNone(new['source_id'])
        self.assertEqual(new['prompt'], '')
        self.assertEqual(new['takes'], [])

    def test_insert_between_keeps_independent_settings(self):
        first,second,third=self.project['cuts']
        result=projects.change({'project_id':self.pid,'action':'add','after_cut_id':first['id']},self.bridge)
        added=result['added_cut_id']
        self.assertEqual([c['id'] for c in result['project']['cuts']],[first['id'],added,second['id'],third['id']])
        self.assertIsNone(result['project']['cuts'][1]['source_id'])
        projects.change({'project_id':self.pid,'cut_id':added,'action':'edit','patch':{'prompt':'Smile','duration':8,'generation_mode':'reference','turbo_variant':'4step','steps':4}},self.bridge)
        p=projects.get(self.pid)
        self.assertEqual(p['cuts'][1]['duration'],8)
        self.assertEqual(p['cuts'][0]['duration'],4)
        self.assertEqual(p['cuts'][1]['generation_mode'],'reference')
        projects.change({'project_id':self.pid,'cut_id':added,'action':'delete'},self.bridge)
        self.assertEqual(len(projects.get(self.pid)['cuts']),3)

    def test_generation_requires_scene_image(self):
        p=projects.create({'title':'未設定'},self.bridge)
        with self.assertRaises(ValueError):video.start({'project_id':p['id'],'cut_id':p['cuts'][0]['id'],'project_source':{'project_id':p['id'],'cut_id':p['cuts'][0]['id']},'prompt':'Smile gently.'},self.bridge)

    def test_cannot_delete_last_scene(self):
        p=projects.create({'title':'One'},self.bridge)
        with self.assertRaises(ValueError):projects.change({'project_id':p['id'],'cut_id':p['cuts'][0]['id'],'action':'delete'},self.bridge)

    def test_first_take_is_adopted_but_regeneration_keeps_selection(self):
        first, second = self.add_video('a'), self.add_video('b')
        projects.attach(self.pid, self.cid, first)
        result = projects.attach(self.pid, self.cid, second)
        cut = result['cuts'][0]
        self.assertEqual(cut['adopted_video_id'], first)
        self.assertEqual(cut['takes'], [first, second])
        result = self.change('adopt', video_id=second)
        self.assertEqual(result['cuts'][0]['adopted_video_id'], second)
        self.assertEqual(result['video_items'][second]['prompt'], 'original prompt')

    def test_remove_take_preserves_an_independent_copy_in_another_scene(self):
        first, second = self.add_video('a'), self.add_video('b')
        other_cid = self.project['cuts'][1]['id']
        projects.attach(self.pid, self.cid, first)
        projects.attach(self.pid, self.cid, second)
        copied = projects.change({
            'project_id': self.pid, 'cut_id': other_cid, 'action': 'attach', 'video_id': first,
        }, self.bridge)['project']['cuts'][1]['adopted_video_id']
        self.change('trim', video_id=first, start=0.5, end=2)

        result = self.change('remove_take', video_id=first)
        cut, other = result['cuts'][:2]
        self.assertEqual(cut['takes'], [second])
        self.assertIsNone(cut['adopted_video_id'])
        self.assertNotIn(first, cut['take_ranges'])
        self.assertFalse(video.path_for(first).exists())
        self.assertEqual(other['adopted_video_id'], copied)
        self.assertEqual(projects.video_item(copied)['prompt'], 'original prompt')

    def test_removing_unshared_candidate_deletes_video_and_its_sidecars(self):
        vid = self.add_video('a')
        thumbnail = video.path_for(vid, '.start.png')
        thumbnail.write_bytes(PNG)
        projects.attach(self.pid, self.cid, vid)
        result = self.change('remove_take', video_id=vid)
        self.assertEqual(result['cuts'][0]['takes'], [])
        self.assertFalse(video.path_for(vid).exists())
        self.assertFalse(video.path_for(vid, '.json').exists())
        self.assertFalse(thumbnail.exists())

    def test_deleting_scene_removes_all_of_its_candidate_files(self):
        first, second = self.add_video('a'), self.add_video('b')
        projects.attach(self.pid, self.cid, first)
        projects.attach(self.pid, self.cid, second)
        result = self.change('delete')
        self.assertNotIn(self.cid, [cut['id'] for cut in result['cuts']])
        self.assertFalse(video.path_for(first).exists())
        self.assertFalse(video.path_for(second).exists())

    def test_deleting_project_removes_project_files_and_its_unshared_videos(self):
        original = self.add_video('a')
        projects.attach(self.pid, self.cid, original)
        other = projects.create({'title': 'Other project'}, self.bridge)
        copied = projects.change({
            'project_id': other['id'], 'cut_id': other['cuts'][0]['id'],
            'action': 'attach', 'video_id': original,
        }, self.bridge)['project']['cuts'][0]['adopted_video_id']
        project_folder = projects.project_dir(self.pid)
        self.assertTrue(list(project_folder.glob('source_*.png')))
        result = projects.change({'project_id': self.pid, 'action': 'delete_project'}, self.bridge)
        self.assertIsNone(result['project'])
        self.assertFalse(project_folder.exists())
        self.assertFalse(video.path_for(original).exists())
        self.assertTrue(video.path_for(copied).exists())
        self.assertEqual([item['id'] for item in projects.listing()], [other['id']])

    def test_failed_project_write_restores_candidate_files(self):
        vid = self.add_video('a')
        projects.attach(self.pid, self.cid, vid)
        with patch.object(projects, 'write', side_effect=OSError('save failed')):
            with self.assertRaisesRegex(OSError, 'save failed'):
                self.change('remove_take', video_id=vid)
        self.assertEqual(projects.get(self.pid)['cuts'][0]['adopted_video_id'], vid)
        self.assertEqual(video.path_for(vid).read_bytes(), b'mp4')

    def test_generation_snapshot_and_later_edits_do_not_clobber_each_other(self):
        cfg = video.settings({'prompt': 'Turn slowly.', 'seed': '', 'width': 640, 'height': 640})
        projects.prepare_generation(self.pid, self.cid, cfg, PNG, '')
        result = self.change('edit', patch={'notes': '生成中に追記したメモ'})
        self.assertEqual(result['cuts'][0]['seed'], '')
        self.assertEqual(result['cuts'][0]['prompt'], 'Turn slowly.')
        vid = self.add_video('c')
        result = projects.attach(self.pid, self.cid, vid)
        self.assertEqual(result['cuts'][0]['notes'], '生成中に追記したメモ')
        self.assertEqual(projects.source(self.pid, self.cid), PNG)
        with self.assertRaises(ValueError):
            self.change('edit', patch={'duration': 100})
        self.assertEqual(projects.get(self.pid)['cuts'][0]['duration'], 4)

    def test_saved_video_adoption_copies_media_and_reuses_the_copy(self):
        original = self.add_video('d')
        video.path_for(original, '.last.png').write_bytes(PNG)
        result = self.change('attach', video_id=original)
        adopted = result['cuts'][0]['adopted_video_id']
        self.assertNotEqual(adopted, original)
        self.assertEqual(video.path_for(adopted).read_bytes(), b'mp4')
        self.assertEqual(video.path_for(adopted, '.last.png').read_bytes(), PNG)
        self.assertEqual(result['video_items'][adopted]['url'], '/video-file?id=' + adopted)
        self.assertEqual(result['video_items'][adopted]['prompt'], 'original prompt')
        self.assertEqual(self.change('attach', video_id=original)['cuts'][0]['takes'], [adopted])
        video.path_for(original).unlink()
        self.assertEqual(projects.video_item(adopted)['id'], adopted)

    def test_local_mp4_is_adopted_without_reencoding(self):
        import video_media
        from types import SimpleNamespace
        raw = b'original MP4 bytes including audio'

        def inspect(command, **kwargs):
            self.assertIn('--inspect-mp4', command)
            self.assertEqual(Path(command[-2]).read_bytes(), raw)
            Path(command[-1]).write_bytes(PNG)
            return SimpleNamespace(returncode=0, stdout=b'{"width": 320, "height": 240, "actual_duration": 4}')

        with patch.object(video_media.video_export, 'find_python', return_value=sys.executable), patch.object(video_media.subprocess, 'run', side_effect=inspect):
            result = self.change('import_take', label='local.mp4', video_data='data:video/mp4;base64,' + base64.b64encode(raw).decode())
        vid = result['cuts'][0]['adopted_video_id']
        self.assertEqual(result['cuts'][0]['takes'], [vid])
        self.assertEqual(video.path_for(vid).read_bytes(), raw)
        self.assertEqual(result['video_items'][vid]['actual_duration'], 4)
        self.assertEqual(result['video_items'][vid]['prompt'], '')

    def test_clip_worker_blocks_candidate_removal_until_it_finishes(self):
        import video_media
        from api_errors import RequestBusyError
        from types import SimpleNamespace
        vid = self.add_video('e')
        projects.attach(self.pid, self.cid, vid)

        def worker(*args, **kwargs):
            with self.assertRaises(RequestBusyError):
                self.change('remove_take', video_id=vid)
            return SimpleNamespace(returncode=1)

        with patch.object(video_media.video_export, 'find_python', return_value=sys.executable), patch.object(video_media.subprocess, 'run', side_effect=worker):
            with self.assertRaisesRegex(ValueError, '動画区間を読み込めませんでした'):
                video_media.import_clip(self.pid, {'video_id': vid}, reference=True)
        self.assertEqual(self.change('remove_take', video_id=vid)['cuts'][0]['takes'], [])

    def test_sources_order_and_existing_video_adoption(self):
        encoded = 'data:image/png;base64,' + base64.b64encode(PNG).decode()
        result = self.change('source', source={'image_data': encoded})
        self.assertNotEqual(result['cuts'][0]['source_id'], 'base')
        result = self.change('clear_source')
        self.assertIsNone(result['cuts'][0]['source_id'])
        result = self.change('move', direction=1)
        self.assertEqual(result['cuts'][1]['id'], self.cid)
        vid = self.add_video('d')
        result = self.change('attach', video_id=vid)
        self.assertNotEqual(result['cuts'][1]['adopted_video_id'], vid)
        result = self.change('edit', patch={'title': '新しい名前', 'prompt': ''})
        self.assertEqual(result['cuts'][1]['title'], '新しい名前')

    def test_completed_video_job_registers_a_take(self):
        import io
        import threading
        from contextlib import nullcontext
        class ImmediateThread:
            def __init__(self, target, args, daemon):
                self.target, self.args = target, args
            def start(self):
                self.target(*self.args)
        bridge = {
            'image_resources': lambda *args: nullcontext(),
            'upload_bytes_to_comfy': lambda *args: 'source.png',
            'comfy_url': lambda: 'http://localhost:8188',
            'release_comfy_vram': lambda: None,
            'http_json': lambda url, *args, **kwargs: {'prompt_id': 'pid'} if url.endswith('/prompt') else {'pid': {'outputs': {'15': {'images': [{'filename': 'test.mp4', 'type': 'output'}]}}, 'status': {'completed': True}}},
        }
        with patch.object(video, 'fit_frame', side_effect=lambda raw,cfg:raw), patch.object(video, 'JOBS', {}), patch.object(video, 'WORK', threading.Lock()), patch.object(video, 'status', return_value={'ready': True}), patch.object(video.threading, 'Thread', ImmediateThread), patch.object(video.time, 'sleep'), patch.object(video.urllib.request, 'urlopen', return_value=io.BytesIO(b'mp4-content')):
            result = video.start({'project_id': self.pid, 'cut_id': self.cid, 'project_source': {'project_id': self.pid, 'cut_id': self.cid}, 'prompt': 'Blink once.', 'width': 640, 'height': 640, 'seed': ''}, bridge)
            self.assertEqual(result['status'], 'completed')
            cut = projects.get(self.pid)['cuts'][0]
            self.assertEqual(cut['adopted_video_id'], result['id'])
            self.assertEqual(cut['seed'], '')
            self.assertEqual(result['video']['project_id'], self.pid)
            self.assertEqual(result['video']['prompt'], 'Blink once.')

    def test_ids_and_unrelated_video_rejected(self):
        for pid in ('../outside', 'project_bad', ''):
            with self.assertRaises(ValueError):
                projects.get(pid)
        with self.assertRaises(ValueError):
            projects.image_path(self.pid, '../base')
        vid = self.add_video('e')
        with self.assertRaises(ValueError):
            self.change('adopt', video_id=vid)
        with self.assertRaises(ValueError):
            self.change('edit', patch={'takes': [vid]})


if __name__ == '__main__':
    unittest.main()
