#!/usr/bin/env python3
"""Build-time GGUF download. The runtime imports config only, never downloads."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit


def load_config(path):
    config = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise ValueError('Config phai la JSON object.')
    if not isinstance(config.get('alias'), str) or not config['alias'].strip():
        raise ValueError('Thieu alias trong model-config.json.')
    files = config.get('files')
    if not isinstance(files, list) or not files:
        raise ValueError('files phai chua it nhat mot file GGUF.')
    names = set()
    for item in files:
        if not isinstance(item, dict):
            raise ValueError('Moi phan tu files phai la JSON object.')
        name = item.get('filename', '')
        if (not isinstance(name, str) or not name.lower().endswith('.gguf')
                or any(char in name for char in '/\\:') or name.startswith('-')
                or any(ord(char) < 32 for char in name)):
            raise ValueError('filename phai la ten GGUF, khong chua duong dan.')
        if name.casefold() in names:
            raise ValueError(f'Trung filename: {name}')
        names.add(name.casefold())
        url = item.get('url')
        if not isinstance(url, str):
            raise ValueError(f'Thieu URL cho {name}')
        parsed = urlsplit(url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise ValueError(f'URL khong hop le cho {name}')
        if type(item.get('size')) is not int or item['size'] < 4:
            raise ValueError(f'size phai la so byte cua file {name}')
        if not isinstance(item.get('sha256'), str) or not re.fullmatch(r'[0-9a-fA-F]{64}', item['sha256']):
            raise ValueError(f'SHA256 khong hop le cho {name}')
    if config.get('model_file') not in [item['filename'] for item in files]:
        raise ValueError('model_file phai trung filename cua mot file trong files.')
    return config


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
    download_models(load_config(args.config), args.directory)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'LOI TAI MODEL: {error}', file=sys.stderr)
        sys.exit(1)
