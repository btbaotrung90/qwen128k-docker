import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import download_model

ROOT = Path(__file__).resolve().parents[1]


class SimpleConfigTests(unittest.TestCase):
    def load(self, config):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'model-config.json'
            path.write_text(json.dumps(config), encoding='utf-8')
            return download_model.load_config(path)

    def test_single_link_needs_no_filename_size_or_hash(self):
        try:
            config = self.load({'alias': 'demo', 'files': [
                'https://huggingface.co/user/model/resolve/main/demo.gguf?download=true',
            ]})
        except ValueError as error:
            self.fail(f'Simple link config must be accepted: {error}')
        self.assertEqual(config['model_file'], 'demo.gguf')
        self.assertEqual(config['files'][0]['filename'], 'demo.gguf')

    def test_qwen_shared_ngram_gets_the_second_shard_name(self):
        prefix = 'https://huggingface.co/user/model/resolve/main/'
        first = 'Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf'
        try:
            config = self.load({'alias': 'qwen', 'files': [
                prefix + first, prefix + 'ngram/Qwen4-35B-A3B-ngram-IQ4_NL.gguf',
            ]})
        except ValueError as error:
            self.fail(f'Ordered Qwen links must be accepted: {error}')
        self.assertEqual(config['model_file'], first)
        self.assertEqual(config['files'][1]['filename'], first.replace('00001-of', '00002-of'))

    def test_missing_reordered_or_unrelated_shards_fail_before_download(self):
        prefix = 'https://huggingface.co/user/model/resolve/main/'
        for files in [
            ['demo-00001-of-00002.gguf'],
            ['demo-00002-of-00002.gguf', 'demo-00001-of-00002.gguf'],
            ['demo-00001-of-00002.gguf', 'unrelated.gguf'],
        ]:
            with self.subTest(files=files), self.assertRaises(ValueError):
                self.load({'alias': 'demo', 'files': [prefix + name for name in files]})

    def test_encoded_path_escape_is_rejected(self):
        with self.assertRaises(ValueError):
            self.load({'alias': 'demo', 'files': [
                'https://huggingface.co/user/model/resolve/main/..%2Foutside.gguf',
            ]})

    def test_resolves_size_hash_and_pins_main_once_for_the_whole_repo(self):
        self.assertTrue(hasattr(download_model, 'resolve_config'),
                        'Build must resolve metadata automatically')
        prefix = 'https://huggingface.co/user/model/resolve/main/'
        config = self.load({'alias': 'demo', 'files': [
            prefix + 'demo-00001-of-00002.gguf', prefix + 'demo-00002-of-00002.gguf',
        ]})
        metadata = {'sha': 'a'*40, 'siblings': [
            {'rfilename': f'demo-{index:05d}-of-00002.gguf', 'size': index + 8,
             'lfs': {'sha256': str(index)*64}} for index in (1, 2)
        ]}
        with patch.object(download_model, 'fetch_metadata', return_value=metadata) as fetch:
            resolved = download_model.resolve_config(config)
        self.assertEqual(fetch.call_count, 1)
        for index, item in enumerate(resolved['files'], 1):
            self.assertEqual(item['size'], index + 8)
            self.assertEqual(item['sha256'], str(index)*64)
            self.assertIn('/resolve/' + 'a'*40 + '/', item['url'])
        self.assertNotIn('size', config['files'][0], 'Do not partly mutate source config')

    def test_metadata_without_sha_fails_instead_of_skipping_integrity_checks(self):
        self.assertTrue(hasattr(download_model, 'resolve_config'))
        config = self.load({'alias': 'demo', 'files': [
            'https://huggingface.co/user/model/resolve/main/demo.gguf',
        ]})
        with patch.object(download_model, 'fetch_metadata', return_value={
            'sha': 'a'*40, 'siblings': [{'rfilename': 'demo.gguf', 'size': 12}],
        }):
            with self.assertRaisesRegex(ValueError, 'SHA256'):
                download_model.resolve_config(config)


def fixture_config(url='https://example.com/other.gguf', payload=b'GGUFtest'):
    return {
        'alias': 'another-model', 'model_file': 'other.gguf',
        'files': [{'filename': 'other.gguf', 'url': url, 'size': len(payload),
                   'sha256': hashlib.sha256(payload).hexdigest()}],
    }


class RuntimeConfigTests(unittest.TestCase):
    def test_model_path_and_alias_follow_the_config_next_to_the_launcher(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copyfile(ROOT/'runtime.py', root/'runtime.py')
            (root/'model-config.json').write_text(json.dumps({
                'alias': 'another-model', 'files': ['https://example.com/other.gguf'],
            }))
            env = dict(os.environ, PYTHONPATH=str(ROOT))
            result = subprocess.run([
                sys.executable, '-c',
                "import runpy,json,sys; from pathlib import Path; "
                "r=runpy.run_path(sys.argv[1]); "
                "print(json.dumps(r['server_command'](Path('/models'),Path('/state/key'))))",
                str(root/'runtime.py'),
            ], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            args = json.loads(result.stdout)
            self.assertEqual(args[args.index('--model')+1], '/models/other.gguf')
            self.assertEqual(args[args.index('--alias')+1], 'another-model')


@unittest.skipUnless(shutil.which(os.environ.get('ARIA2C', 'aria2c')), 'aria2c required for real HTTP downloads')
class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.web = self.root/'web'
        self.web.mkdir()
        self.payload = b'GGUFtest'
        (self.web/'source.gguf').write_bytes(self.payload)
        self.requests = []
        owner = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(owner.web), **kwargs)

            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.requests.append(self.path)
                super().do_GET()

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.config = fixture_config(f'http://127.0.0.1:{self.server.server_port}/source.gguf')
        self.config_path = self.root/'model-config.json'
        self.output = self.root/'models'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def run_download(self):
        self.config_path.write_text(json.dumps(self.config))
        return subprocess.run([
            sys.executable, str(ROOT/'download_model.py'),
            '--config', str(self.config_path), '--directory', str(self.output),
        ], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)

    def test_downloads_every_file_with_configured_names_and_reuses_verified_files(self):
        second = b'GGUFsecond-shard'
        (self.web/'ngram.gguf').write_bytes(second)
        self.config['files'].append({
            'filename': 'second.gguf',
            'url': f'http://127.0.0.1:{self.server.server_port}/ngram.gguf',
            'size': len(second), 'sha256': hashlib.sha256(second).hexdigest(),
        })
        result = self.run_download()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual((self.output/'other.gguf').read_bytes(), self.payload)
        self.assertEqual((self.output/'second.gguf').read_bytes(), second)
        self.assertFalse((self.output/'source.gguf').exists())
        # Build saves resolved metadata into the image config. Startup needs no network.
        saved = json.loads(self.config_path.read_text())
        self.assertEqual(saved['model_file'], 'other.gguf')
        self.assertEqual(saved['files'][0]['size'], len(self.payload))
        shutil.copyfile(ROOT/'runtime.py', self.root/'runtime.py')
        offline = subprocess.run([
            sys.executable, '-c',
            "import runpy,sys,socket; from pathlib import Path; "
            "socket.create_connection=lambda *a,**k: (_ for _ in ()).throw(RuntimeError('Network forbidden')); "
            "r=runpy.run_path(sys.argv[1]); r['validate_models'](Path(sys.argv[2]))",
            str(self.root/'runtime.py'), str(self.output),
        ], capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(ROOT)))
        self.assertEqual(offline.returncode, 0, offline.stderr)
        requests_before = len(self.requests)
        result = self.run_download()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual(len(self.requests), requests_before)

    def test_rejects_wrong_sha256_even_when_size_and_gguf_magic_match(self):
        self.config['files'][0]['sha256'] = '0'*64
        result = self.run_download()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SHA256', result.stderr)

    def test_rejects_non_gguf_response_even_when_hash_matches(self):
        payload = b'HTMLtest'
        (self.web/'source.gguf').write_bytes(payload)
        self.config['files'][0]['sha256'] = hashlib.sha256(payload).hexdigest()
        result = self.run_download()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('GGUF', result.stderr)

    def test_rejects_path_escape_before_network_access(self):
        self.config['files'][0]['filename'] = '../outside.gguf'
        self.config['model_file'] = '../outside.gguf'
        result = self.run_download()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('filename', result.stderr)
        self.assertEqual(self.requests, [])
        self.assertFalse((self.root/'outside.gguf').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
