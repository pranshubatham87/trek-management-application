import json
import os
import subprocess
import sys
from pathlib import Path


def test_default_rate_limit_is_configurable():
    backend_dir = Path(__file__).resolve().parents[1]
    environment = os.environ.copy()
    environment['DEFAULT_RATE_LIMIT'] = '1 per minute'
    environment['RATELIMIT_STORAGE_URI'] = 'memory://'

    result = subprocess.run(
        [
            sys.executable,
            '-c',
            (
                'import json\n'
                'from app import app\n'
                "client = app.test_client()\n"
                "statuses = [client.get('/health/live').status_code for _ in range(2)]\n"
                "statuses.extend(client.get('/api/me').status_code for _ in range(2))\n"
                'print(json.dumps(statuses))\n'
            ),
        ],
        cwd=backend_dir,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
        timeout=20,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.strip().splitlines()[-1]) == [200, 200, 401, 429]
