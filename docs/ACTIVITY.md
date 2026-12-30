# Local species estimates and feeder activity

This optional prototype in [extras/activity](../extras/activity) runs independently of capture. It is a supplement to the recorder specification and the implementation plan. Related work includes #4, #5, #6, #7 and #8. This is not a claim that those issues are closed.

## Species library, trends and albums

Open /species to browse likely species. Each species page shows first and latest indexed sightings, highlight photos, local weekday and hour counts, Monday-based weekly totals, monthly totals and seasonal totals. The library also summarizes all visits, including unknowns. Winter includes December through February and is labeled by the year of January. These are Northern Hemisphere seasons. Counts depend on coverage, and a visit may include several species. A first sighting within seven local calendar days gets a new marker. Fewer than five visits gets a tentative label.

Favorites are shared local bookmarks in favorites.sqlite3, not permanent copies. Use /favorites to download batches of up to 20 available originals. Species downloads include up to 12 highlights, at most one per visit. Unavailable originals may be omitted. Retention still applies. Keep the database and ZIP files private. Use serve.py on loopback or integrate its GET routes and same-origin favorite POST with a trusted private site.

The optional portraits.py job ranks a shortlist of at most 36 frames per species for detail, clipping, size and brightness within the detection. It cannot verify eye focus. Run it once with the same environment as worker.py. Copy bird-portraits.service and bird-portraits.timer into the user systemd unit directory, reload user units and enable the portrait timer with --now for hourly updates. Use the same versions of frames.py and activity.py for the website and background tasks. The model worker does not depend on portrait ranking.

## Opening visit photos

Go to /gallery for the latest indexed photos or select a species on /activity to see its visit cards. Select a thumbnail to open the original JPEG. All frames lists the available indexed detections for that visit and label, not every frame from the recording. Use the date selector for prior days or All days for the combined view. Visit photos do not need to pass the separate evening keeper filter.

The view resolves indexed IDs against completed local events and approved evening archives. It does not publish new copies or extend photo retention. An expired original can leave a visit in the timeline. Hidden groups and frames marked no bird are excluded. In an existing installation, update the Python files and install Pillow in the web server environment before restarting the web service.

## Backfilling historical activity

Open /activity?day=all to see the combined hourly distribution and species totals. The daily history links open the selected date. /gallery?day=all also supports filtering the daily list by species. Dates with no indexed visits may include partial capture, negative detections or missing originals. They do not prove there were no birds.

The optional bird-history.service processes prior detections and fills gaps in historical raw footage. It works independently of the recurring live worker. Install the Python files and model environment as below. In the private runtime directory create history-sources.json, for example:

```json
{
  "before": "2025-01-01",
  "archives": ["/path/to/legacy/candidate-groups"],
  "captures": ["/path/to/old/capture"]
}
```

Use absolute, trusted local paths. Use empty arrays if no extra roots are needed. Set before to the earliest raw UTC date covered by the recurring worker. The cutoff applies to raw capture folders. The job also considers existing review-queue.json candidate-groups roots and additional archives with events.jsonl beside each candidate-groups directory. It skips event IDs already in the live cache. Use only compatible BirdWatcher layouts and keep the JSON and history files private.

From the private runtime directory, install bird-history.service in ~/.config/systemd/user/, reload user units, then run `systemctl --user start --no-block bird-history.service`. Monitor the user journal or refresh the dashboard. To resume an interrupted run start the same service again. A separate history.json snapshot stores detections, previous predictions, skipped IDs and remaining work. Live data takes precedence if the same event is later indexed by both jobs. Stop the job before moving that file aside for a clean rebuild.

Archived detections reuse the detector boxes recorded at the time. Complete raw events missing from those records get a sampled full-frame scan because historic feeder positions may differ. The job bypasses the current feeder's location gate and retains minimum size and score checks. Allow for greater uncertainty in earlier results. Incomplete, hidden and removed groups are skipped. Missing frames cannot be reconstructed. The species workload can change as new candidates are found.

## Product specification

A person can open the dashboard without sorting photos. Show a date selector, first and last visit, local hourly counts, likely species and their first and last visits, a species filter, a timeline, camera state and index freshness. Keep visits even if no frame qualifies for the gallery. A day may have zero keepers. Avoid inferring feeding, absence, unique individuals or total population from motion events.

- The recorder and its daylight guard remain independent. A systemd user timer starts an isolated, low-priority worker after boot and five minutes after the previous run exits. Indexing large archives can take much longer than five minutes. Single writer only. The dashboard renders the last atomic JSON snapshot without running inference.
- Only two steps use learned models. NanoDet proposes birds in complete local motion events. BirdTrace proposes names for bird crops. No agent, external inference service, prompt, manual confirmation or upload is required. Existing no-bird marks and hidden group IDs, if available, exclude frames or groups from the display.
- Inspect up to nine evenly spaced frames per event or reuse available evening results. For each frame use the strongest bird box in the feeder region after size and position checks. Minimum box size is 100 by 80 pixels. Accept at least two frame scores at 0.45 or a single score at 0.60. These heuristics can miss small birds.
- Classify up to two frames per event with detector scores of at least 0.50. Use a square crop with 20% context, RGB float32 384 by 384, channel first, values in [0,1]. Emit a likely name only when two frames agree at a relative score of at least 0.70 each and the local species list allows the name. Scores are not calibrated probabilities. Ambiguous chickadees can receive a family-level label. Other uncertain cases remain Unknown. Do not reassign an excluded winner to the next allowed class.
- Group detections separated by at most 30 seconds on the same local date into a visit. Several events may contribute different species to a single visit. A species counts at most once per visit. The chart counts visit starts. Simultaneous birds can be missed. Blank hours can include downtime. Species times refer to the start of the associated visit.
- The index is local derived data keyed by event ID. The worker never deletes capture files. Changes to model, crop gates or source contents require a fresh index. Review the retention policy for derived data separately. Existing cached predictions can outlive raw photos.

## Installation on a Pi

Use a separate directory outside the checkout. The example assumes a checkout at ~/BirdWatcherPi, Python 3.13 and a user systemd manager. Adjust paths for other installs. Start with a small private copy of complete events. The worker needs a recorder TOML file with enabled motion regions and expects the existing date / event ID / originals hierarchy.

1. Obtain the pinned NanoDet ONNX file following [shadow analysis setup](SHADOW_ANALYSIS.md). Keep it private at ~/bird-activity/nanodet.onnx. The detector validates its size and hash.
2. Review the [BirdTrace model card](https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K) and CC BY-NC 4.0 terms. The weights have separate noncommercial terms and are not included in this repository. The download script pins the release, checks the ONNX and label hashes, and saves upstream notices. Run it only in the private runtime directory.
3. From the checkout root, prepare the worker.

```sh
umask 077
mkdir -p ~/bird-activity
cp extras/activity/*.py extras/activity/*.service extras/activity/*.timer extras/activity/download-model.sh extras/activity/requirements.txt ~/bird-activity/
cd ~/bird-activity
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
sh download-model.sh
```

4. Create species.txt with one allowed common name per line matching classes.json after replacing underscores with spaces. Use names appropriate to your area. Without this file the dashboard will withhold exact species. Create activity.env with private absolute paths and local time zone. Example values below are placeholders. The file should use simple shell-compatible assignments without spaces.

```text
BIRD_ZONE=UTC
BIRD_CAPTURE=/path/to/capture
BIRD_CONFIG=/path/to/config.toml
BIRD_REVIEW=/path/to/optional-review-state
```

Optional BIRD_START is an inclusive ISO date for capture folders and evening result labels. Optional BIRD_GATE is a comma-separated triple of minimum horizontal center, maximum horizontal center and minimum bottom edge in full-resolution pixels. Defaults impose no additional position restriction. The optional review folder may supply review-queue.json, hidden-groups.json, selections.sqlite3 and automatic.json. It is not required for standalone use.

5. Smoke-test before starting the timer. From ~/bird-activity run the following, then open http://127.0.0.1:8787/activity on the Pi. The preview only listens on loopback. For a separate private review site, follow serve.py for the /activity, /gallery, /visit-photo/ and /visit-thumb/ handlers behind existing host checks. Pass keepers=True only if the site also implements /keepers for selected photos.

```sh
set -a
. ./activity.env
set +a
PYTHONPATH="$HOME/BirdWatcherPi/src" OPENBLAS_NUM_THREADS=1 venv/bin/python worker.py
venv/bin/python serve.py
```

6. After checking output and camera health, install the optional user units. The timer schedules indexing only, not the preview server.

```sh
mkdir -p ~/.config/systemd/user
cp bird-activity.service bird-activity.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now bird-activity.timer
```

To pause indexing, disable the timer with --now and stop bird-activity.service. Inspect the user journal for errors. For a rebuild, stop both units, preserve scores.json under a different private filename, then restart the timer. Keep models, indexes, photos and private settings outside the public tree.

## Validation and remaining work

Run `python3 -m pytest -q extras/activity/test_activity.py extras/activity/test_library.py` from the checkout with pytest installed. The tests cover agreement, exclusions, multi-species visits, time boundaries, sampling and filtering. A private Pi pilot exercised inference, replay, concurrent recording and the web route. The clean-install recipe, reboot recovery and long-term resource use still need independent verification.

1. Validate against held-out local days, including lookalikes, backlighting and empty trays. Report per-species precision, missed visits and unknown rate before promoting estimates to confirmed records.
2. Compare autofocus and fixed focus under similar light using sharp eyes and usable feather detail per visit. Keep the high-quality gallery independent of the activity index.
3. Add camera coverage intervals, index lag, persistent multi-bird tracks, bounded incremental storage and weekly trends. Measure CPU, storage growth and dropped saves during a full daylight cycle.
4. Package the remaining private daylight guard, evening scanner, gallery and recovery procedures as configurable components. Keep device identifiers, personal data and local schedules private. Test recovery on a fresh installation.
