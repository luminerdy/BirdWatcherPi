# Backlit feeder trial

The goal is more visible eye and feather detail without additional motion blur. Keep continuous autofocus and aperture-priority auto exposure enabled. The tested C920 exposes a binary backlight switch and brightness control but no direct exposure bias in stops.

## Initial measurements

Three representative full-resolution JPEGs of the same empty feeder taken seconds apart gave these results. The seed patch is inside the shaded feeder. Near-white means grayscale values of 250 or above across the whole frame.

| Setting | Median seed patch (0–255) | Near-white pixels |
| --- | ---: | ---: |
| Brightness 128 | 16 | 0.3% |
| Brightness 128 with backlight compensation | 19 | 9.3% |
| Brightness 144 | 32 | 1.8% |

Reported gain and shutter stayed the same. Brightness lifted black levels but barely changed patch contrast. It cannot recover lost information. Keep the backlight switch off for this trial.

## Optional one-day test

[Trial script](../scripts/brightness_trial.py) requires Linux, Python 3, pgrep, v4l2-ctl, one matching camera and an active birdwatcher process holding it. Use a private empty working directory, one instance and the host's local time. Start during recording between 11:00 and 16:00. For example, set SCRIPT to the absolute path of the script and run in that directory.

```sh
systemd-run --user --unit=bird-brightness-trial --working-directory="$PWD" \
  -p RuntimeMaxSec=5h -p "ExecStopPost=/usr/bin/python3 $SCRIPT restore" \
  -p StandardOutput=append:"$PWD/brightness.jsonl" \
  /usr/bin/python3 "$SCRIPT" "$(date +%F)"
```

The script uses brightness 144 for the first 15 minutes of each half hour and 128 for the second. It checks controls every 30 seconds and attempts to restore 128 at exit. Stop early with `systemctl --user stop bird-brightness-trial`. Verify controls after interruption or power loss. Keep the state file and logs private. Do not run concurrent tuning tools. No recorder restart or daily schedule is required.

## Decision rule

Match original image timestamps to confirmed readbacks. Exclude transitions and empty bursts triggered by brightness changes. Compare similarly sized birds of the same species at the same perch in adjacent blocks. Count distinct visits as well as frames. Prefer consistently clearer eyes and feather edges without washed-out plumage, noise or motion blur. Retain defaults if the evidence is sparse. If shadows remain featureless, test fill lighting before changing shutter speed.
