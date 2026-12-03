import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from reproducible_econ.pipeline.executor import COMMAND_RECORD_KEY
from reproducible_econ.pipeline.stage import BaseStage

logger = logging.getLogger(__name__)


class CommandStage(BaseStage):
    """Run an external program as a pipeline stage and record argv, exit code, duration and version."""

    def __init__(self, argv, cwd=None, required_binary=None, version_argv=None, timeout=None, env=None, tail_bytes=2000):
        if isinstance(argv, str):
            raise TypeError("CommandStage argv must be a list of strings, not a shell string")
        self.argv = [str(a) for a in argv]
        if not self.argv:
            raise ValueError("CommandStage requires a non-empty argv")
        self.cwd = cwd
        self.required_binary = required_binary or Path(self.argv[0]).name
        self.version_argv = [str(a) for a in version_argv] if version_argv else None
        self.timeout = timeout
        self.env = dict(env or {})
        self.tail_bytes = int(tail_bytes)

    def skip_reason(self, config):
        if shutil.which(self.required_binary) is None:
            return f"binary_missing: {self.required_binary}"
        return None

    def run(self, data, config):
        cwd = Path(self.cwd) if self.cwd else None
        started = time.perf_counter()
        completed = subprocess.run(self.argv, cwd=cwd, env={**os.environ, **self.env} if self.env else None, capture_output=True, text=True, timeout=self.timeout, check=False)
        elapsed = time.perf_counter() - started
        record = {
            "argv": self.argv,
            "cwd": str(cwd) if cwd else None,
            "exit_code": completed.returncode,
            "stdout_tail": completed.stdout[-self.tail_bytes :],
            "stderr_tail": completed.stderr[-self.tail_bytes :],
        }
        if self.version_argv:
            version = subprocess.run(self.version_argv, cwd=cwd, capture_output=True, text=True, timeout=30, check=False)
            record["version_argv"] = self.version_argv
            record["version"] = version.stdout.strip().splitlines()[0] if version.stdout.strip() else None
        data[COMMAND_RECORD_KEY] = record
        logger.info("Command exit %d in %.1fs: %s", completed.returncode, elapsed, " ".join(self.argv))
        if completed.returncode != 0:
            raise RuntimeError(f"Command exited {completed.returncode}: {' '.join(self.argv)}\n{completed.stderr[-self.tail_bytes :]}")
        return data
