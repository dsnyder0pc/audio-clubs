# D30. The apps pick up a new version by themselves

- **Status:** built (owner, 2026-12-15).

## What holds

- **Pages are served `no-cache` with an ETag,** so a reload always gets the newest code. Each app's CSS and JS are linked with a hash of the file (`tools/stamp.py`), so a changed file changes the page and its ETag; `deploy.sh` refuses stale stamps.
- **Checking:** every 20 minutes while an app is open, and when it comes back into view, it asks the server for the page's ETag.
- **Reloading at a quiet moment** when it changed: at once while out of sight, or after 2 minutes with no taps or typing. Never with a panel open, the cursor in a field, the camera on, PayPal open, or something typed and not saved; and in the Members app never while joining or signing in. Changes save as they're made (D14), so a reload loses nothing.

## Why

- An open tab or installed app kept old code after a deploy (seen 2026-12-12), so members could be using a version that was already fixed.

## Where it applies

`common/boot.js`, shared by both apps and loaded last, with each app's `APP_BUSY`; `tools/stamp.py`; `deploy.sh`.
