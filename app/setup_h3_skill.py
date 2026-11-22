"""Install MiniMax's official H3 prompt resources from their original sources."""
import hashlib
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen

GITHUB = 'https://raw.githubusercontent.com/MiniMax-AI/MiniMax-H3/199b7d0e1fd95e7b3eafa8c15eca692534142427/skills/h3-prompt-writing'
HUGGING_FACE = 'https://huggingface.co/MiniMaxAI/MiniMax-H3/resolve/1cc7549f2cf0af8ff2f09b24f3c57303c8aa6317'
FILES = {
    'SKILL.md': (f'{GITHUB}/SKILL.md', 'a7000443588ca3f145e3b3fd8900f14e0325dc460bd811268fac89a9dc8e56d0'),
    'references/base-en.txt': (f'{HUGGING_FACE}/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md', '2cfebc096a6e08370f288d468d90b60f7f9bcb938f94bf090816e910e48e75fc'),
    'references/ref-en.txt': (f'{HUGGING_FACE}/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md', '1e574f356716ad55612247ffb7bbccbcdb484ad96599d63c7dca1af186b1fab7'),
}


def install(destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work_dir:
        staging = Path(work_dir)
        for name, (url, expected) in FILES.items():
            print(f'Downloading {name} ...', flush=True)
            with urlopen(url, timeout=30) as response:
                contents = response.read(1024 * 1024)
            if hashlib.sha256(contents).hexdigest() != expected:
                raise ValueError(f'SHA-256 mismatch: {name}')
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
        for name in FILES:
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            (staging / name).replace(target)


def main():
    print('MiniMax H3 official Skill and two guides')
    print('Sources: https://github.com/MiniMax-AI/MiniMax-H3')
    print('         https://huggingface.co/MiniMaxAI/MiniMax-H3')
    print(f'License and territory restrictions: {HUGGING_FACE}/LICENSE')
    print('Verified files will be placed in data/h3-prompt-writing/ (replacing existing copies).')
    try:
        if input('Download from the official sources? [y/N] ').strip().lower() != 'y':
            print('Cancelled.')
            return 0
        from storage_paths import DATA_DIR

        install(DATA_DIR / 'h3-prompt-writing')
    except (OSError, ValueError, EOFError) as error:
        print(f'Setup failed: {error}', file=sys.stderr)
        return 1
    print('Setup complete. You can now use H3 prompt creation in SceneLab.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
