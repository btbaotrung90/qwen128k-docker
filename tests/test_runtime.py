import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RUNTIME = Path(__file__).resolve().parents[1]/'runtime.py'

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RUNTIME.is_file(), 'The image needs a ready-to-run entrypoint')
        spec = importlib.util.spec_from_file_location('qwen_runtime', RUNTIME)
        self.runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.runtime)

    def test_new_instances_get_different_keys_and_restart_preserves_key(self):
        with tempfile.TemporaryDirectory() as d:
            first = self.runtime.ensure_api_key(Path(d)/'one')
            value = first.read_text()
            self.assertEqual(self.runtime.ensure_api_key(Path(d)/'one').read_text(), value)
            second = self.runtime.ensure_api_key(Path(d)/'two')
            self.assertNotEqual(value, second.read_text())
            self.assertGreaterEqual(len(value.strip()), 32)

    def test_rejects_missing_or_partial_model_before_start(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            tiny = {'one.gguf': 12, 'two.gguf': 8}
            with patch.object(self.runtime, 'MODEL_FILES', tiny):
                with self.assertRaises(RuntimeError):
                    self.runtime.validate_models(root)
                (root/'one.gguf').write_bytes(b'GGUF12345678')
                (root/'two.gguf').write_bytes(b'GGUF1234')
                self.runtime.validate_models(root)
                (root/'two.gguf.aria2').write_bytes(b'unfinished')
                with self.assertRaises(RuntimeError):
                    self.runtime.validate_models(root)

    def test_rejects_non_gguf_payload_even_if_size_matches(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'bad.gguf').write_bytes(b'HTML1234')
            with patch.object(self.runtime, 'MODEL_FILES', {'bad.gguf': 8}):
                with self.assertRaises(RuntimeError):
                    self.runtime.validate_models(root)

    def test_preserves_128k_one_slot_api_key_and_cpu_ngram(self):
        args = self.runtime.server_command(Path('/models'), Path('/state/api.key'))
        for flag, value in [('--ctx-size', '131072'), ('--parallel', '1'),
                            ('--fit-ctx', '131072'), ('--port', '8888'),
                            ('--cache-type-k', 'q8_0'), ('--cache-type-v', 'q8_0'),
                            ('--api-key-file', '/state/api.key')]:
            self.assertEqual(args[args.index(flag)+1], value)
        self.assertEqual(args[args.index('--override-tensor')+1],
                         r'^per_layer_token_embd\.weight$=CPU')
        self.assertIn('--jinja', args)
        self.assertNotIn('--control-vector', args)

if __name__ == '__main__':
    unittest.main(verbosity=2)
