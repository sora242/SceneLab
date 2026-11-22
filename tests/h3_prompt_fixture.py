"""Synthetic official files for testing prompt assembly without network access."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import video_prompt


def use_official_fixture(test):
    temporary = test.enterContext(TemporaryDirectory())
    root = Path(temporary)
    test.enterContext(patch.object(video_prompt, 'OFFICIAL_ROOT', root))
    files = {
        'h3-prompt-writing/SKILL.md': '# Official test skill',
        'h3-prompt-writing/references/base-en.txt': '# Video Prompt Writing Guide',
        'h3-prompt-writing/references/ref-en.txt': '# Full-Reference Mode Rewrite Output Format Guide',
    }
    for name, contents in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding='utf-8')
