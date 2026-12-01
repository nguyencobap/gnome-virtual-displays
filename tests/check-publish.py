#!/usr/bin/python3
"""Exercise submission gates and HTTP sequencing without sending credentials or uploads."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

script = Path(__file__).resolve().parents[1] / "scripts/publish-ego.sh"
with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    bundle = root / "extension.zip"
    bundle.write_bytes(b"test bundle")
    log = root / "requests.jsonl"
    curl = root / "curl"
    curl.write_text('''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
args=sys.argv[1:]
with open(os.environ['MOCK_LOG'],'a') as log:log.write(json.dumps(args)+'\\n')
if args[-1].endswith('/accounts/login/'):
 if os.environ.get('MOCK_LOGIN_FAIL'):sys.exit(22)
 print(json.dumps({'token':{'token':'test-token'}}))
else:
 Path(args[args.index('--output')+1]).write_text(json.dumps({'detail':'rejected'}))
 print(os.environ.get('MOCK_STATUS','201'),end='')
''')
    curl.chmod(0o755)
    env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}", MOCK_LOG=str(log),
               EGO_USERNAME="test-user", EGO_PASSWORD="test-password", GITHUB_ACTIONS="false")
    env.pop("EGO_ACCEPT_TERMS", None)

    def run(**overrides):
        return subprocess.run(["bash", str(script), str(bundle)], env=dict(env, **overrides),
                              text=True, capture_output=True)

    assert run().returncode != 0 and not log.exists(), "No network calls before terms acceptance"
    result = run(EGO_ACCEPT_TERMS="true")
    assert result.returncode == 0 and "test-token" not in result.stdout, result.stderr
    requests = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(requests) == 2 and requests[0][-1].endswith("/accounts/login/")
    assert "Authorization: Token test-token" in requests[1]
    assert "shell_license_compliant=true" in requests[1] and "tos_compliant=true" in requests[1]
    log.unlink()
    assert run(EGO_ACCEPT_TERMS="true", MOCK_LOGIN_FAIL="1").returncode != 0
    assert len(log.read_text().splitlines()) == 1, "Do not upload after failed authentication"
    assert run(EGO_ACCEPT_TERMS="true", MOCK_STATUS="400").returncode != 0
print("PASS: submission consent gate, token handling, authentication failure and rejected upload")
