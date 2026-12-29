import os
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(os.environ.get("BIRD_ACTIVITY", Path.home() / "bird-activity"))
STATE = Path(os.environ.get("BIRD_REVIEW", Path.home() / "bird-review-web"))
CAPTURE = Path(os.environ.get("BIRD_CAPTURE", Path.home() / "birdwatcher-daily/capture"))
CONFIG = Path(os.environ.get("BIRD_CONFIG", CAPTURE.parent / "config.toml"))
ZONE = ZoneInfo(os.environ.get("BIRD_ZONE", "UTC"))
