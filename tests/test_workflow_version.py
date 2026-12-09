import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASH = os.environ.get('BASH_BIN') or shutil.which('bash')
WORKFLOW = yaml.load((ROOT/'.github/workflows/docker-hub.yml').read_text(encoding='utf-8'), Loader=yaml.BaseLoader)


def step_script(name):
    return next((step['run'] for step in WORKFLOW['jobs']['build']['steps']
                 if step.get('name') == name), '')


@unittest.skipUnless(BASH, 'bash required to exercise the actual workflow scripts')
class WorkflowVersionTests(unittest.TestCase):
    def run_script(self, script, folder, **extra_env):
        env = dict(os.environ, IMAGE_REPOSITORY='cutetrung/qwen128k',
                   GITHUB_ENV=(folder/'github-env').as_posix(),
                   GITHUB_STEP_SUMMARY=(folder/'summary.md').as_posix(),
                   RUNNER_TEMP=folder.as_posix())
        env.update(extra_env)
        return subprocess.run([BASH, '--noprofile', '--norc', '-c', script],
                              env=env, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=15)

    def test_new_runs_and_retries_produce_distinct_image_tags_for_later_steps(self):
        for number, attempt, expected in [('4', '1', 'v4'), ('5', '1', 'v5'),
                                          ('5', '2', 'v5-r2')]:
            with self.subTest(number=number, attempt=attempt), tempfile.TemporaryDirectory() as name:
                folder = Path(name)
                result = self.run_script(step_script('Set image version'), folder,
                                         GITHUB_RUN_NUMBER=number, GITHUB_RUN_ATTEMPT=attempt)
                self.assertEqual(result.returncode, 0, result.stderr)
                target = folder/'github-env'
                self.assertTrue(target.is_file(), 'Version step must export IMAGE for build and push')
                self.assertEqual(target.read_text().strip(), f'IMAGE=cutetrung/qwen128k:{expected}')

    def test_invalid_counter_stops_without_exporting_an_image(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            result = self.run_script(step_script('Set image version'), folder,
                                     GITHUB_RUN_NUMBER='0', GITHUB_RUN_ATTEMPT='1')
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((folder/'github-env').exists())

    def test_verified_image_is_printed_in_log_and_summary_with_the_actual_tag(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            # Docker is the external boundary. Check its invocation and return a manifest.
            fake_docker = '''docker() {
              [[ "$1" == manifest && "$2" == inspect && "$3" == "$IMAGE" ]] || return 91
              printf '{"schemaVersion":2}\n'
            }
            '''
            result = self.run_script(fake_docker + step_script('Verify the pushed manifest'),
                                     folder, IMAGE='cutetrung/qwen128k:v57-r2')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('IMAGE DE DAN VAO VAST: cutetrung/qwen128k:v57-r2', result.stdout)
            self.assertIn('```text\ncutetrung/qwen128k:v57-r2\n```',
                          (folder/'summary.md').read_text(encoding='utf-8'))

    def test_failed_manifest_check_does_not_announce_a_ready_image(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            result = self.run_script('docker() { return 47; }\n' + step_script('Verify the pushed manifest'),
                                     folder, IMAGE='cutetrung/qwen128k:v57')
            self.assertEqual(result.returncode, 47)
            self.assertNotIn('IMAGE DE DAN VAO VAST', result.stdout)
            self.assertFalse((folder/'summary.md').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
