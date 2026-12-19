"""Run a main-owned local adapter over a pinned draft in a disposable offline container."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import uuid

from .controller import require
from .independent import build_image, materialize
from .intake import GitHub
from .operations import confirm
from .scoped_worker import _json
from .worker import IMAGE


BOOT = """
import contextlib, json, os, pathlib, runpy, sys
result = pathlib.Path('/tmp/report.json')
os.environ['AE_RESULT'] = str(result)
os.environ['WORK'] = sys.stdin.read()
work = json.loads(os.environ['WORK'])
os.environ['GITHUB_SHA'] = work['order']['revision']
os.environ['GITHUB_RUN_ID'] = str(work['run'])
with contextlib.redirect_stdout(sys.stderr):
    runpy.run_path('/work/.engineering/execute.py', run_name='__main__')
if not result.is_file() or result.is_symlink() or not 0 < result.stat().st_size <= 4096:
    raise ValueError('Invalid adapter result')
sys.stdout.buffer.write(result.read_bytes())
"""


def run(project, policy, image, work, destination):
    order = work["order"]
    seconds = min(order["limits"]["seconds"], int(order["expires"] - time.time()))
    require(seconds > 0 and order["gate"] == "local" and order["limits"]["max_cost_cents"] == 0
            and order["candidate_sha"], "Expired or ineligible candidate")
    name = "ae-candidate-" + uuid.uuid4().hex
    cmd = ["docker", "run", "--rm", "--pull=never", "--name", name, "-i", "--network=none",
           "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
           "--memory=1024m", "--pids-limit=96", "--cpus=2", "--log-driver=none",
           "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=256m,mode=1777",
           "--mount", f"type=bind,src={project.resolve()},dst=/work,readonly",
           "--mount", f"type=bind,src={policy.resolve()},dst=/work/.engineering,readonly",
           "--workdir=/work", image, "python", "-I", "-B", "-c", BOOT]
    # Keep candidate output away from workflow commands, credentials and runner files.
    with tempfile.TemporaryFile() as payload:
        payload.write(json.dumps(work).encode())
        payload.seek(0)
        with subprocess.Popen(cmd, stdin=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            timer = threading.Timer(seconds, proc.kill)
            timer.start()
            try:
                raw = proc.stdout.read(4097)
                if len(raw) > 4096:
                    proc.kill()
                code = proc.wait()
            finally:
                timer.cancel()
                timer.join()
                if proc.returncode is None or proc.returncode < 0:
                    subprocess.run(["docker", "rm", "-f", name], timeout=10,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(code == 0 and 0 < len(raw) <= 4096 and time.time() < order["expires"],
            "Candidate timed out, failed or returned an invalid report")
    require(type(_json(raw.decode())) is dict, "Expected a JSON report")
    with destination.open("xb") as stream:
        stream.write(raw)


def main(env):
    work = _json(env["WORK"])
    order = work["order"]
    require(order["gate"] == "local" and order.get("candidate_sha") and
            subprocess.check_output(["git", "-C", "../project", "rev-parse", "HEAD"]).decode().strip()
            == env["GITHUB_SHA"] == order["revision"], "Expected a pinned local operation")
    policy = Path("../project/.engineering")
    require(not policy.is_symlink() and (policy / "execute.py").is_file()
            and not (policy / "execute.py").is_symlink(), "Missing trusted adapter")
    spec = _json((policy / "verification.json").read_text(encoding="utf8"))
    subprocess.run(["docker", "pull", IMAGE], timeout=90, check=True)
    image = build_image(spec.get("wheels", []))
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "candidate"
        materialize(Path("../candidate-source"), order["candidate_sha"], project)
        confirm(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), env,
                _json(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf8")), work)
        run(project, policy, image, work, Path(env["AE_RESULT"]))


if __name__ == "__main__":
    main(os.environ)
