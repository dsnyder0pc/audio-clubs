# D30. The apps pick up a new version by themselves

- **Status:** built (owner, 2026-12-15).
- **Why:** an open tab or installed app kept old code after a deploy (seen 2026-12-12), so members could be using a version that was already fixed.
- **How:** the pages are served `no-cache` with an ETag, so a reload always gets the newest code. Every 20 minutes while an app is open, and when it comes back into view, it asks the server for the page's ETag. If it changed, the app reloads at a quiet moment: at once while out of sight, or after 2 minutes with no taps or typing. Never with a panel open, the cursor in a field, the camera on, PayPal open, or something typed that isn't saved; and in the Members app never while joining or signing in. Changes save as they're made (D14), so a reload loses nothing.
- **Separate files (2026-12-16):** each app's CSS and JS are linked with a hash of the file (`tools/stamp.py`), so a changed file changes the page and its ETag, and the app reloads as before. `deploy.sh` refuses stale stamps.
- **Where it applies:** "Picking up a new version by itself" near the end of `members/index.html` and `sc/index.html` (the same code in both), with each app's `APP_BUSY`.
