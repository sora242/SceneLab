import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import video
import video_projects

class TurboVideoTests(unittest.TestCase):
    def test_sampler_and_schedule_share_lora_model(self):
        cfg=video.settings({'prompt':'Blink once.'})
        wf=video.build(cfg,'source.png')
        self.assertEqual(cfg['steps'],8)
        self.assertEqual(wf['10']['inputs']['steps'],8)
        self.assertEqual(wf['16']['class_type'],'LoraLoaderModelOnly')
        self.assertEqual(wf['16']['inputs']['model'],['1',0])
        self.assertEqual(wf['16']['inputs']['lora_name'],video.TURBO_LORA)
        self.assertEqual(wf['16']['inputs']['strength_model'],1.0)
        self.assertEqual(wf['8']['inputs']['model'],['17',0])
        self.assertEqual(wf['10']['inputs']['model'],['17',0])
        self.assertEqual(cfg['lora'],video.TURBO_LORA)
        self.assertEqual(video_projects.new_cut(1)['steps'],8)

    def test_longer_clips_use_valid_frame_counts(self):
        for seconds,frames in [(4,107),(8,192),(12,294)]:
            with self.subTest(seconds=seconds):
                cfg=video.settings({'prompt':'Gentle movement.','duration':seconds})
                wf=video.build(cfg,'source.png')
                self.assertEqual(cfg['frames'],frames)
                self.assertEqual(wf['6']['inputs']['length'],frames)
                self.assertEqual(wf['10']['inputs']['steps'],8)


    def test_recommended_defaults_match_mode(self):
        for mode, variant, version, shift in [
            ('i2v', '4step', 'v1.3', 6), ('fl2v', '8step', 'v1.1', 6),
            ('guide', '8step', 'v1.1', 6), ('reference', '4step', 'v1.0', 12),
            ('reference', '8step', 'v1.1', 12),
        ]:
            with self.subTest(mode=mode, variant=variant):
                profile = video.mode_config(mode, variant)
                self.assertIn(version + '_768p_comfyui_bf16', profile['lora'])
                self.assertEqual(profile['sampling'], {
                    'sampler_name': 'euler', 'scheduler': 'simple', 'video_shift': shift, 'audio_shift': 3,
                })
                missing = video.readiness({}, mode, profile)['missing_nodes']
                self.assertEqual('MiniMaxH3SigmaShift' in missing, shift == 6)

    def test_scene_can_override_sampling_and_return_to_auto(self):
        values = {'prompt': 'Blink.', 'sampler_name': 'res_multistep', 'scheduler': 'beta'}
        scene = video_projects.cut_settings(values)
        for field in ('sampler_name', 'scheduler'):
            self.assertEqual(scene[field], values[field])
        cfg = video.settings({**scene, 'prompt': values['prompt']})
        graph = video.build(cfg, 'source.png')
        self.assertEqual(graph['9']['inputs']['sampler_name'], 'res_multistep')
        self.assertEqual(graph['10']['inputs']['scheduler'], 'beta')
        self.assertEqual(graph['17'], {
            'class_type': 'MiniMaxH3SigmaShift',
            'inputs': {'model': ['16', 0], 'shift_video': 6, 'shift_audio': 3},
        })
        auto = video.settings({'prompt': 'Blink.'})
        self.assertEqual(auto['sampler_name'], '')
        self.assertEqual(auto['scheduler'], '')
        self.assertEqual(video.build(auto, 'source.png')['9']['inputs']['sampler_name'], 'euler')

    def test_previous_fl2v_8step_file_keeps_its_video_shift(self):
        files = {key: spec[2] for key, spec in video.MODEL_SLOTS.items()}
        files['fl2v_8step'] = 'minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors'
        profile = video.mode_config('i2v', '8step', files)
        self.assertEqual(profile['sampling']['video_shift'], 12)
        cfg = video.settings({'prompt': 'Blink.'})
        graph = video.build({**cfg, '_model_profile': profile}, 'source.png')
        self.assertEqual(graph['10']['inputs']['model'], ['16', 0])

if __name__=='__main__':unittest.main()
