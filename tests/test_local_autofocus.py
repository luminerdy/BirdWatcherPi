"""Hardware-independent regression checks for the Pi recorder autofocus policy."""

import subprocess

import pytest

from birdwatcher.camera import Camera
from birdwatcher.config import CameraConfig


@pytest.mark.parametrize(
    ("outputs", "expected", "calls"),
    [
        (
            [
                (0, "focus_automatic_continuous 0x009a090c (bool)"),
                (0, ""),
                (0, "focus_automatic_continuous: 1"),
            ],
            "on",
            3,
        ),
        ([(0, "brightness 0x00980900 (int)")], "unavailable", 1),
        ([(0, "focus_automatic_continuous (bool)"), (1, "")], "unavailable", 2),
        (
            [
                (0, "focus_automatic_continuous (bool)"),
                (0, ""),
                (0, "focus_automatic_continuous: 0"),
            ],
            "unavailable",
            3,
        ),
    ],
)
def test_autofocus_requires_support_set_and_verified_readback(
    monkeypatch, outputs, expected, calls
):
    camera = Camera(CameraConfig(), recording=True)
    monkeypatch.setattr("birdwatcher.camera.shutil.which", lambda name: "/usr/bin/v4l2-ctl")
    monkeypatch.setattr(camera, "_same_device", lambda: True)
    invoked = []

    def control(option, deadline):
        invoked.append(option)
        code, output = outputs[len(invoked) - 1]
        return subprocess.CompletedProcess(option, code, output)

    monkeypatch.setattr(camera, "_control", control)
    camera._enforce_autofocus()
    assert camera.autofocus_status == expected
    assert len(invoked) == calls


def test_autofocus_rejects_changed_device(monkeypatch):
    camera = Camera(CameraConfig(), recording=True)
    monkeypatch.setattr("birdwatcher.camera.shutil.which", lambda name: "/usr/bin/v4l2-ctl")
    monkeypatch.setattr(camera, "_same_device", lambda: False)
    monkeypatch.setattr(
        camera, "_control", lambda *args: pytest.fail("must not control replaced device")
    )
    camera._enforce_autofocus()
    assert camera.autofocus_status == "unavailable"


def test_autofocus_missing_utility_fails_open(monkeypatch):
    camera = Camera(CameraConfig(), recording=True)
    monkeypatch.setattr("birdwatcher.camera.shutil.which", lambda name: None)
    camera._enforce_autofocus()
    assert camera.autofocus_status == "unavailable"
