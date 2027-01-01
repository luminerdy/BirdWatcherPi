"""One afternoon C920 brightness trial. Run under a user service with ExecStopPost.

Use the recorder host's local time. No stream is opened. Logs go to stdout.
"""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import time

STATE = Path("brightness-owner.json")
KEYS = "brightness,backlight_compensation,auto_exposure,focus_automatic_continuous,exposure_time_absolute,gain"


def target(now):
    if 11 <= now.hour < 16:
        return 144 if now.minute % 30 < 15 else 128
    return None


def device():
    node, = Path("/dev/v4l/by-id").glob("*C920*video-index0")
    pid = subprocess.check_output(["pgrep", "-xo", "birdwatcher"], text=True).strip()
    if not any(os.path.realpath(fd) == str(node.resolve())
               for fd in Path("/proc", pid, "fd").iterdir()):
        raise RuntimeError("Recorder does not own camera")
    return node


def ctl(node, arg):
    return subprocess.check_output(
        ["v4l2-ctl", "-d", str(node), arg], text=True, timeout=4
    )


def read(node):
    return {k: int(v.split()[0]) for k, v in
            (line.split(":") for line in ctl(node, "-C" + KEYS).splitlines())}


def apply(node, value):
    ctl(node, f"-cbrightness={value}")
    status = read(node)
    if status["brightness"] != value:
        raise RuntimeError("Brightness readback mismatch")
    return status


def restore():
    if STATE.exists():
        node = Path(json.loads(STATE.read_text()))
        if read(node)["brightness"] == 144:
            print(json.dumps([time.time(), apply(node, 128)]), flush=True)
        STATE.unlink()


def run(day):
    if STATE.exists():
        raise RuntimeError("Restore the previous trial first")
    while True:
        now = dt.datetime.now()
        value = target(now)
        if now.date() != day or value is None:
            return
        node = device()
        status = read(node)
        if (status["auto_exposure"] != 3 or status["focus_automatic_continuous"] != 1
                or status["backlight_compensation"] != 0
                or status["brightness"] not in ((128, 144) if STATE.exists() else (128,))):
            raise RuntimeError("Unexpected camera controls")
        if status["brightness"] != value:
            if not STATE.exists():
                with STATE.open("x") as f:
                    json.dump(str(node), f)
            status = apply(node, value)
        print(json.dumps([time.time(), status]), flush=True)
        time.sleep(min(30, 900 - now.timestamp() % 900))


if __name__ == "__main__":
    if sys.argv[1] == "restore":
        restore()
    else:
        if STATE.exists():
            raise RuntimeError("Previous trial still armed")
        try:
            run(dt.date.fromisoformat(sys.argv[1]))
        finally:
            restore()
