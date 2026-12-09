"""Ask the real engine to parse the launcher's arguments without loading weights."""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime

with tempfile.TemporaryDirectory(prefix='llama-args-probe-') as folder:
    key = Path(folder)/'api.key'
    key.write_text('temporary-parser-probe-key\n', encoding='ascii')
    args = runtime.server_command(Path('/opt/qwen/models'), key)
    if len(sys.argv) > 1:
        args[0] = sys.argv[1]
    result = subprocess.run(args + ['--help'], capture_output=True, text=True,
                            encoding='utf-8', errors='replace')
if result.returncode:
    print(result.stderr, file=sys.stderr)
else:
    print('Launcher arguments accepted by the actual llama-server binary.')
sys.exit(result.returncode)
