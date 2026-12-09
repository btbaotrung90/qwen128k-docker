#!/usr/bin/env python3
"""Resolve simple HF links and download GGUFs at build time, never at startup."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen


def load_config(path):
    config = json.loads(Path(path).read_text(encoding='utf-8'))
    return normalize_config(config)


def normalize_config(config):
    if not isinstance(config, dict):
        raise ValueError('Config phai la JSON object.')
    if not isinstance(config.get('alias'), str) or not config['alias'].strip():
        raise ValueError('Thieu alias trong model-config.json.')
    files = config.get('files')
    if not isinstance(files, list) or not files:
        raise ValueError('files phai chua it nhat mot file GGUF.')
    names = set()
    normalized = []
    split = None
    for index, source in enumerate(files, 1):
        item = {'url': source} if isinstance(source, str) else source
        if not isinstance(item, dict):
            raise ValueError('Moi phan tu files phai la link tai GGUF.')
        item = dict(item)
        url = item.get('url')
        if not isinstance(url, str):
            raise ValueError('Thieu URL tai GGUF.')
        parsed = urlsplit(url)
        if (parsed.scheme not in ('http', 'https') or not parsed.netloc
                or any(ord(char) < 32 for char in url)):
            raise ValueError('URL tai GGUF khong hop le.')
        name = item.get('filename', unquote(parsed.path.rsplit('/', 1)[-1]))
        if (not isinstance(name, str) or not name.lower().endswith('.gguf')
                or any(char in name for char in '/\\:') or name.startswith('-')
                or any(ord(char) < 32 for char in name)):
            raise ValueError('filename phai la ten GGUF, khong chua duong dan.')
        if index == 1:
            split = re.fullmatch(r'(.+)-(\d{5})-of-(\d{5})\.gguf', name)
            if split and (int(split[2]) != 1 or int(split[3]) != len(files)):
                raise ValueError('Liet ke du shard theo thu tu, bat dau bang 00001.')
        if split:
            expected = f'{split[1]}-{index:05d}-of-{split[3]}.gguf'
            # This Qwen model publishes its second shard as a shared n-gram table.
            shared_ngram = (index == 2 and len(files) == 2
                            and split[1].startswith('Qwen4-35B-A3B-')
                            and re.fullmatch(r'Qwen4-35B-A3B-ngram-[\w.-]+\.gguf', name))
            if name != expected and not shared_ngram:
                raise ValueError(f'Sai thu tu hoac ten shard: can {expected}')
            name = expected
        if name.casefold() in names:
            raise ValueError(f'Trung filename: {name}')
        names.add(name.casefold())
        item['filename'] = name
        if 'size' in item and (type(item['size']) is not int or item['size'] < 4):
            raise ValueError(f'size phai la so byte cua file {name}')
        if 'sha256' in item and (not isinstance(item['sha256'], str)
                                or not re.fullmatch(r'[0-9a-fA-F]{64}', item['sha256'])):
            raise ValueError(f'SHA256 khong hop le cho {name}')
        normalized.append(item)
    model_file = config.get('model_file', normalized[0]['filename'])
    if model_file not in [item['filename'] for item in normalized]:
        raise ValueError('model_file phai trung filename cua mot file trong files.')
    return {'alias': config['alias'], 'model_file': model_file, 'files': normalized}


def fetch_metadata(repo, revision):
    url = f'https://huggingface.co/api/models/{quote(repo, safe="/")}/revision/{quote(revision, safe="")}?blobs=true'
    request = Request(url, headers={'User-Agent': 'qwen-image-builder'})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def resolve_config(config):
    """Fetch integrity metadata once per HF revision; pin moving branch URLs."""
    resolved = normalize_config(config)
    metadata_cache = {}
    for item in resolved['files']:
        if 'size' in item and 'sha256' in item:
            continue  # Supports the resolved config baked into the image.
        parsed = urlsplit(item['url'])
        parts = parsed.path.strip('/').split('/', 4)
        if (parsed.scheme != 'https' or parsed.netloc != 'huggingface.co'
                or len(parts) != 5 or parts[2] != 'resolve'):
            raise ValueError('Dung link Hugging Face /resolve/... de tu lay dung luong va SHA256.')
        repo = '/'.join(unquote(part) for part in parts[:2])
        revision, remote_name = unquote(parts[3]), unquote(parts[4])
        cache_key = (repo, revision)
        if cache_key not in metadata_cache:
            print(f'Lay dung luong va SHA256 tu Hugging Face: {repo} @ {revision}', flush=True)
            metadata_cache[cache_key] = fetch_metadata(repo, revision)
        metadata = metadata_cache[cache_key]
        commit = metadata.get('sha', '')
        if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-fA-F]{40}', commit):
            raise ValueError('Hugging Face khong tra ve commit hop le.')
        entry = next((entry for entry in metadata.get('siblings', [])
                      if entry.get('rfilename') == remote_name), None)
        if entry is None:
            raise ValueError(f'Khong tim thay file tren Hugging Face: {remote_name}')
        item['size'] = entry.get('size')
        item['sha256'] = (entry.get('lfs') or {}).get('sha256')
        item['url'] = f'https://huggingface.co/{quote(repo, safe="/")}/resolve/{commit}/{quote(remote_name, safe="/")}'
    return normalize_config(resolved)


def verify_file(path, item):
    if Path(str(path) + '.aria2').exists():
        raise RuntimeError(f'File chua tai xong: {path}')
    if not path.is_file() or path.stat().st_size != item['size']:
        raise RuntimeError(f'File thieu hoac sai dung luong: {path}')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        if stream.read(4) != b'GGUF':
            raise RuntimeError(f'Khong phai GGUF: {path}')
        stream.seek(0)
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != item['sha256'].lower():
        raise RuntimeError(f'Sai SHA256: {path}')


def download_models(config, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for item in config['files']:
        path = directory/item['filename']
        try:
            verify_file(path, item)
        except (OSError, RuntimeError):
            pass
        else:
            print(f'Da co file dung SHA256: {item["filename"]}', flush=True)
            continue
        print(f'Tai {item["filename"]}: {item["url"]}', flush=True)
        subprocess.run([
            os.environ.get('ARIA2C', 'aria2c'), '--no-conf=true', '-c', '-x8', '-s8',
            '--file-allocation=none', '--auto-file-renaming=false', '--allow-overwrite=true',
            '--connect-timeout=15', '--timeout=60', '--max-tries=5', '--retry-wait=3',
            '--show-console-readout=true', '--summary-interval=5',
            '-d', str(directory), '-o', item['filename'], item['url'],
        ], check=True)
        verify_file(path, item)
        print(f'GGUF va SHA256 hop le: {item["filename"]}', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, default=Path(__file__).with_name('model-config.json'))
    parser.add_argument('--directory', type=Path, default=Path('/opt/qwen/models'))
    args = parser.parse_args()
    resolved = resolve_config(load_config(args.config))
    download_models(resolved, args.directory)
    # Only the image's config is enriched, after all downloads pass validation.
    # Runtime can then check sizes offline without contacting Hugging Face.
    temporary = args.config.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(resolved, indent=2) + '\n', encoding='utf-8')
    temporary.replace(args.config)
    print('Da luu thong tin kiem tra trong image; khoi dong khong can truy cap Hugging Face.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'LOI TAI MODEL: {error}', file=sys.stderr)
        sys.exit(1)
