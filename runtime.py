#!/usr/bin/env python3
"""Start the baked-in model; runtime startup never downloads or installs files."""
import os
import secrets
import socket
import subprocess
import sys
from pathlib import Path
from download_model import load_config

MODEL_CONFIG = load_config(Path(__file__).with_name('model-config.json'))
MODEL_FILE = MODEL_CONFIG['model_file']
MODEL_FILES = {item['filename']: item.get('size') for item in MODEL_CONFIG['files']}
SERVER = '/opt/llama/llama-server'


def validate_models(root):
    for name, size in MODEL_FILES.items():
        if size is None:
            raise RuntimeError('Chua co thong tin model. Can build image bang workflow truoc khi chay.')
        path = root/name
        if not path.is_file() or path.stat().st_size != size:
            raise RuntimeError(f'Model thieu hoac sai dung luong: {path}')
        if Path(str(path) + '.aria2').exists():
            raise RuntimeError(f'Model chua tai xong: {path}')
        with path.open('rb') as stream:
            if stream.read(4) != b'GGUF':
                raise RuntimeError(f'Khong phai file GGUF: {path}')


def ensure_api_key(state):
    state.mkdir(parents=True, exist_ok=True)
    path = state/'api.key'
    try:
        with path.open('x', encoding='ascii') as stream:
            stream.write(secrets.token_urlsafe(32) + '\n')
    except FileExistsError:
        pass
    path.chmod(0o600)
    if not path.read_text(encoding='ascii').strip():
        raise RuntimeError(f'API key rong: {path}')
    return path


def server_command(model_dir, key):
    return [
        SERVER, '--model', (model_dir/MODEL_FILE).as_posix(),
        '--alias', MODEL_CONFIG['alias'], '--ctx-size', '131072', '--parallel', '1',
        '--n-gpu-layers', 'auto', '--fit', 'on', '--fit-ctx', '131072',
        '--fit-target', '1024', '--flash-attn', 'on',
        '--cache-type-k', 'q8_0', '--cache-type-v', 'q8_0',
        '--override-tensor', r'^per_layer_token_embd\.weight$=CPU',
        '--batch-size', '512', '--ubatch-size', '128', '--jinja',
        '--host', '0.0.0.0', '--port', '8888', '--api-key-file', key.as_posix(),
    ]


def main():
    os.umask(0o077)
    model_dir = Path('/opt/qwen/models')
    validate_models(model_dir)
    if sys.argv[1:] == ['--verify-image']:
        print(f'{len(MODEL_FILES)} file GGUF co san trong image; chua kiem thu GPU.')
        return
    if sys.argv[1:]:
        raise RuntimeError('Chay start-qwen khong can tham so.')

    import fcntl
    state = Path('/var/lib/qwen')
    state.mkdir(parents=True, exist_ok=True)
    with (state/'server.lock').open('a') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Qwen da dang chay.')
            return
        os.set_inheritable(lock.fileno(), True)
        with socket.socket() as port:
            port.bind(('0.0.0.0', 8888))
        devices = subprocess.run([SERVER, '--list-devices'], text=True,
                                 capture_output=True, check=False)
        listing = devices.stdout + devices.stderr
        print(listing, flush=True)
        if devices.returncode or 'CUDA0' not in listing:
            raise RuntimeError('Container chua nhan CUDA GPU; kiem tra GPU/driver tren Vast.')
        key = ensure_api_key(state)
        print('Dang nap Qwen 128K, 1 slot, cong container 8888.', flush=True)
        print(f'Xem API key trong SSH: cat {key}', flush=True)
        print('Cho log bao server san sang truoc khi ket noi agent.', flush=True)
        os.execv(SERVER, server_command(model_dir, key))


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError) as error:
        print(f'LOI: {error}', file=sys.stderr, flush=True)
        sys.exit(1)
