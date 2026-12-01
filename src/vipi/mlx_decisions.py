"""Prepare and share the isolated Apple Silicon d1 runtime."""

import atexit
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import threading

REQUIREMENTS = Path(__file__).with_name("d1_mlx_requirements.txt")
WORKER = Path(__file__).with_name("mlx_worker.py")
_workers = {}
_workers_lock = threading.Lock()


def supported():
    return (
        sys.platform == "darwin"
        and platform.machine() == "arm64"
        and int(platform.mac_ver()[0].split(".")[0] or "0") >= 15  # OpenCV wheel
    )


def model_directory(directory):
    return Path(directory).with_name("d1-mlx-8bit")


def selected(directory):
    return supported() and (model_directory(directory) / "READY.json").is_file()


def requirements_digest():
    return hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()


def runtime_directory(directory):
    return directory / "runtime" / requirements_digest()


def prepare_environment(directory):
    """Install the pinned dependencies during setup, in a dedicated environment."""
    environment = runtime_directory(directory)
    python = environment / "bin/python"
    ready = environment / "READY"
    if ready.is_file() and python.is_file():
        return
    ready.unlink(missing_ok=True)
    uv = [sys.executable, "-I", "-m", "uv", "--no-config"]
    commands = (
        [
            "venv",
            "--no-project",
            "--no-python-downloads",
            "--python",
            sys.executable,
            "--clear",
            str(environment),
        ],
        [
            "pip",
            "sync",
            "--python",
            str(python),
            "--only-binary",
            ":all:",
            str(REQUIREMENTS),
        ],
        ["pip", "check", "--python", str(python)],
    )
    for args in commands:
        result = subprocess.run(uv + args, capture_output=True, text=True)
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip()
            raise ValueError(f"Could not prepare the 8-bit d1 runtime. {detail}")
    ready.touch()


def worker(directory):
    """Reuse one worker for OCR review and detection in the scanner process."""
    with _workers_lock:
        if directory not in _workers:
            _workers[directory] = _Worker(directory)
        return _workers[directory]


class _Worker:
    def __init__(self, directory):
        self.directory = directory
        environment = runtime_directory(directory)
        self.python = environment / "bin/python"
        if not self.python.is_file() or not (environment / "READY").is_file():
            raise ValueError("The 8-bit d1 runtime is missing. Rerun vipi setup.")
        self.process = None
        self.lock = threading.Lock()
        atexit.register(self.close)

    def close(self):
        process, self.process = self.process, None
        if process is not None:
            process.terminate()
            process.stdin.close()
            process.stdout.close()
            process.wait()

    def _receive(self):
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError("The 8-bit d1 worker exited. Check its stderr output.")
        return json.loads(line)

    def _start(self):
        self.process = subprocess.Popen(
            [str(self.python), "-I", str(WORKER), str(self.directory)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
        )
        reply = self._receive()
        if not reply.get("ready"):
            raise RuntimeError(f"Could not start the 8-bit d1 worker. {reply['error']}")

    def ask(self, state, questions, images):
        media = []
        for image in images or ():
            rgb = image.convert("RGB")
            media.append((rgb.size, base64.b64encode(rgb.tobytes()).decode("ascii")))
        request = json.dumps({"state": state, "questions": questions, "images": media})
        with self.lock:
            try:
                if self.process is None or self.process.poll() is not None:
                    self.close()
                    self._start()
                self.process.stdin.write(request + "\n")
                self.process.stdin.flush()
                reply = self._receive()
            except BaseException:
                # An interrupted exchange leaves an unread reply in the pipe.
                self.close()
                raise
        if "error" in reply:
            raise RuntimeError(f"8-bit d1 inference failed. {reply['error']}")
        return reply["response"]
