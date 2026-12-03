import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

import app
import image_workflows


class QwenImageReferenceTests(unittest.TestCase):
    def test_roles_follow_generation_and_edit_slot_order(self):
        references = [{'role': 'clothing'}, {'role': 'background'}]
        new = app.qwen_prompt_with_roles('Create a new scene.', references, 1, False)
        self.assertIn('<image1> as a reference only for the clothing', new)
        self.assertIn('<image3> only as identity', new)
        edited = app.qwen_prompt_with_roles('Change the outfit.', references, 1, True)
        self.assertIn('Edit <image1>', edited)
        self.assertIn('<image2> as a reference only for the clothing', edited)
        self.assertIn('<image3> as a reference only for the background', edited)
        self.assertIn('<image4> as identity', edited)
        self.assertEqual(app.qwen_prompt_with_roles(edited, references, 1, True), edited)

    def test_edit_workflows_keep_source_first_and_include_extra_images(self):
        expected = ['source.png', 'dress.png', 'background.png']
        for model in ('qwen21', 'qwen21_turbo'):
            with self.subTest(model=model):
                profile = app.model_registry.get(model, 'edit')
                if model == 'qwen21_turbo':
                    graph = image_workflows.build_turbo_edit('Edit', 1, expected[0], profile, expected[1:])
                    inputs = graph['459:474']['inputs']
                else:
                    graph, _ = image_workflows._qwen_base_nodes('Edit', 512, 512, 1, expected[1:], expected[0], profile)
                    inputs = graph['5']['inputs']
                source_nodes = [inputs[f'images.image_{index}'][0] for index in range(1, 4)]
                self.assertEqual([graph[node]['inputs']['image'] for node in source_nodes], expected)
