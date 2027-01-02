"""Limit a scheduled run to 10:30–11:45 Mountain time, including queue delay."""
from datetime import datetime
import os
import signal
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

UTAH = ZoneInfo("America/Denver")


def deadline(now):
    local = now.astimezone(UTAH)
    start = local.replace(hour=10,minute=30,second=0,microsecond=0)
    end = start.replace(hour=11, minute=45)
    if start <= local < end:
        return int(end.timestamp())
    return None


def run(args):
    end = deadline(datetime.now(UTAH))
    if end is None:
        print("Outside the 10:30–11:45 Utah window. No selector started.", flush=True)
        return 124
    stop = end - 5
    if time.time() >= stop:
        return 124
    env = dict(os.environ,TDE_DAILY_END=str(end))
    child = subprocess.Popen([sys.executable, *args], env=env, start_new_session=True)
    try:
        return child.wait(timeout=max(0., stop - time.time()))
    except subprocess.TimeoutExpired:
        print("11:45 Utah cutoff. Stopping the daily selector.", flush=True)
        try:
            os.killpg(child.pid, signal.SIGTERM)
            child.wait(timeout=max(0.,end - time.time() - 1))
        except (subprocess.TimeoutExpired, ProcessLookupError):
            pass
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        return 124


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
