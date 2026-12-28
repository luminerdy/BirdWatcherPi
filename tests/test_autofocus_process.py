"""Exercise bounded control subprocess handling without camera hardware."""

import os
import subprocess
import sys
import time

import pytest

from birdwatcher.camera import Camera
from birdwatcher.config import CameraConfig


@pytest.mark.parametrize("cancel", [False, True])
def test_control_kills_and_reaps_real_child(monkeypatch, tmp_path, cancel):
    fd = os.open(tmp_path, os.O_RDONLY)
    camera = Camera(CameraConfig(), recording=True)
    camera._device_fd = fd
    original = subprocess.Popen
    children = []

    def launch(args, **kwargs):
        process = original([sys.executable, "-c", "import time; time.sleep(30)"], **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr("birdwatcher.camera.subprocess.Popen", launch)
    started = time.monotonic()
    camera.cancelled = lambda: cancel and time.monotonic() - started > 0.15
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            camera._control("--list-ctrls", started + (3 if cancel else 0.25))
        assert children and children[0].poll() is not None
        assert camera._control_process is None
        assert time.monotonic() - started < 2
    finally:
        os.close(fd)


def test_control_only_passes_pinned_descriptor(monkeypatch, tmp_path):
    fd = os.open(tmp_path, os.O_RDONLY)
    other = os.open(tmp_path, os.O_RDONLY)
    os.set_inheritable(other, True)
    camera = Camera(CameraConfig(), recording=True)
    camera._device_fd = fd
    original = subprocess.Popen

    def launch(args, **kwargs):
        script = (
            "import os,sys; "
            "print(os.path.exists('/proc/self/fd/'+sys.argv[1]), "
            "os.path.exists('/proc/self/fd/'+sys.argv[2]))"
        )
        return original([sys.executable, "-c", script, str(fd), str(other)], **kwargs)

    monkeypatch.setattr("birdwatcher.camera.subprocess.Popen", launch)
    try:
        result = camera._control("--list-ctrls", time.monotonic() + 3)
        assert result.returncode == 0
        assert result.stdout.strip() == "True False"
    finally:
        os.close(fd)
        os.close(other)
