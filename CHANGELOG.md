# Changelog
All changes to CrossBeats Rev Server, including the ARTEMiS server and segatools components.

# v1.0.3
* ARTEMiS: Add asciimatics to requirements instead of making it be installed separately for TUI

# v1.0.2
* Launcher: replaced the fixed 4 second ARTEMiS wait with a poll that waits until ARTEMiS is listening on port 80 (up to 30 seconds), then a 5-second settle before launching the game, to avoid the rare mid-load freeze when the game connects while ARTEMiS is still initializing. Also uses a `ping`-based delay (works with redirected stdin) and an explicit inject path.
* Segatools: `pauseWhenNotFocused` now defaults to `0` in the shipped `segatools.ini` templates (`segatools/dist/cxb` and `segatools/build/zip/cxb`). The game keeps rendering in the background.
* README: documented the new `pauseWhenNotFocused` default and updated the launch section to describe the port-80 wait and settle instead of "waits 4 seconds".

## v1.0.1
* ARTEMiS: Add CSV export to TUI and fix "No live widgets" crash

## v1.0.0
* ARTEMiS: Initial release
* Segatools: Initial release
