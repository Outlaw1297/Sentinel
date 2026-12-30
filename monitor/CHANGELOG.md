# Changelog

## Unreleased

- Frostguard Account Settings follows the selected channel's task menu. Nightly Dev includes City Shield, Heal Troops, Enlistment, and the other Nightly Dev options.
- Edit Profile can change emulator, reconnect, priority, enabled, active hours, and tags.
- Bulk Actions uses the Bulk edit task layout, with profile checkboxes, tag checkboxes that select matching profiles, and one setup panel applied to the selected accounts. Nightly Dev also exposes Bear Trap squad building.
- Account Settings and Bulk Actions use the Frostguard card headers, colors, and page layouts for each task tab.

## 0.2.11 — 2026-12-29

- An Export button on the Logs panel and the Run statistics page downloads Frostguard logs and debug screenshots as a zip.
- Run statistics has a Current run range that starts when Frostguard automation started.

## 0.2.10 — 2026-12-27

- Frostguard error and warning notifications show the matching debug screenshot, and tapping one opens that screenshot in Sentinel.
- The setup wizard and installer scripts load again in Windows PowerShell.
- The dashboard restart button starts the restart script from the install folder.
- Release builds leave out development probe scripts.

## 0.2.9 — 2026-12-27

### Frostguard channels
- Frostguard Stable, Nightly, and Nightly Dev are separate channels, each with its own install and workspace. The saved channel stays selected across restarts.
- Nightly Dev Start and Stop use its local API. Stable and Nightly keep using Telegram.
- Push notifications cover Frostguard errors and warnings.

### Dashboard
- A Run statistics page shows the Frostguard Nightly Dev task history, outcomes, and timings.
- Account cards show the task each profile is running, its next task, last run, and next run.
- Error and warning counts come from today's Frostguard task runs, and the state number is shown again.
- Debug screenshot paths in the logs open the image, and a Debug screenshots tab lists the saved screenshots.

### Emulators and startup
- Fix settings also resets the Android display size and density over ADB.
- Restart elevated relaunches Sentinel as Administrator while the bot keeps running.
- APK downloads trust the Windows certificate store.
- Auto-start and crash restart follow the active program. Frostguard is brought back the same way GnBots was, and GnBots stays stopped while Frostguard is selected.
- The tray menu Launch and Close items follow the active program, Frostguard or GnBots.
- Dashboard branding follows monitor/VERSION, so a source checkout of 0.2.8 no longer shows v0.2.7 from an older version.json.
- A git checkout shows the version tag on the update line. It was repeating the installed version.json on both sides, so 0.2.8 looked like v0.2.7.

## 0.2.8 — 2026-11-02

### Frostguard alignment
- Recommended emulator preset follows the active program: GnBots 400×652 @ 120 DPI / 2 CPU / 4096 MB, or Frostguard 720×1280 @ 320 DPI / 4 CPU / 2048 MB
- Frostguard 3 profile and task tables (`profile_name`, `emulator_number`, `tp_daily_task`) are read correctly
- Blank Frostguard launcher path is discovered from the per-user install; watcher property escapes and global Telegram chat id are honored
- Account Settings and Bulk Actions follow the active program: GnBots profile JSON, or Frostguard workspace `config` rows
- Settings tabs follow the active program: Frostguard has no profile picker, and account names include player id, alliance, and state
- Dashboard status, stack pills, Launch/Close, Start/Stop, the elevation tip, and Logs follow the active program. Frostguard reads `logs/frostguard.log` and hides GnBots session buttons and the switch-account name.
- Bot Settings for Frostguard is the Config window (emulators, instances, game version, and analytics). Workbench pages such as Alliance stay on each account.
- Dashboard account cards show the Frostguard account name, alliance, state, and player id.
- Alliance shop, research, and other Frostguard priority lists use a checklist with up/down order instead of the raw encoded string.
- Frostguard Account Settings follows the operator sidebar: Dummy Task, City Upgrades, City Events, Extra City Events, Rally, Shop, Gather, Intel, Alliance, and the rest of the per-account pages.
- Exiting Sentinel closes Frostguard when it is the active program. Restarting Sentinel closes it and starts it again when it was running.
- Frostguard status distinguishes an open window from Start Bot. Active sessions use Max Concurrent Instances, and the accounts count follows each profile's enable switch.
- Automation can check Frostguard Task Builder flows for missing templates, broken branches, and OCR steps that cannot match, using the installed template folder the Debugging page does not see.
- Emulator Restore can queue a backup restore for the instances you select, alongside update-selected and fix-all-settings

## 0.2.7 — 2026-10-28

### Installer
- Setup always shows the destination folder, filled in with the current Sentinel install, so an upgrade can be checked before it repairs that folder

### Apply update
- Apply Update no longer dies with `Cannot convert the "System.Int32" value of type "System.Int32" to type "System.Int32"` on Windows PowerShell 5.1. Release picking compares version text instead of casting integers, which that PowerShell build rejects

## 0.2.6 — 2026-10-28

### GnBots stays up
- Auto-stop no longer kills GnBots because accounts have low uptime. That stop ran about every 30 minutes and each new process left the previous Remote API port occupied until GnBots logged `No available ports found in range 5508-5512` and the API stayed down
- Stop and Start clear listeners on the API window (5508–5512) so a restart binds the original port instead of stacking leftover processes
- If GnBots.exe is down while LDPlayer is still open, or the process exits on its own, the watcher starts one clean instance after a couple of minutes (unless you pressed Stop). A dead API with the process still running is restarted after 15 minutes even when `gnbots_api_restart_after_minutes` is 0
- LDPlayer still running no longer counts as GnBots being up, so the watcher does not leave the bot down for hours
- If the run loop was going when GnBots crashes, Sentinel starts GnBots and sends Start again once the API is back. Stop and Close GnBots clear that memory, so a loop you stopped stays stopped (`gnbots_resume_loop_after_crash`, on by default)

## 0.2.5 — 2026-10-24

### Installer repair
- If the chosen folder already contains Sentinel, setup repairs program files and keeps `config.json` and `logs`
- Looks for an existing install (previous setup path, Program Files, LocalAppData) and does not run the first-run wizard over saved settings

### Setup wizard
- Browse for GnBots.exe / LDPlayer / backup folders no longer crashes the wizard (STA thread + click handlers that keep the text box)

### Apply update reliability
- Force TLS 1.2+ and parse GitHub release JSON explicitly in `apply-update.ps1` (avoids empty “No published GitHub releases” when the API returns a rate-limit/error object or PS 5.1 mishandles `vnd.github+json`)
- Clearer GitHub API errors (rate limit / HTTP status) and `/releases/latest` fallback if semver pick is empty

## 0.2.4 — 2026-10-24

### Phone dashboard + push
- **Restart Sentinel** from the phone/PWA dashboard (`POST /api/host/monitor/restart`) restarts the headless monitor stack on the bot PC
- Push notifications when APK update or restore jobs **start** (finish notifications already existed)
- Periodic checks for Sentinel program + Whiteout APK updates with dashboard banner and optional push (`update_notify_*`, `apk_update_notify_*`)

### Batch APK update / restore reliability
- Per-instance wall-clock timeout (default 15 min) so one hung ldconsole/adb install cannot block the rest of the batch for hours
- Heartbeat lines in `logs/apk-update-jobs.log` and live status while an instance is working
- Stale active jobs are auto-failed on status poll so the Restore UI cannot sit on "Updating…" forever after a wedged worker
- **Abort stuck APK update** button + `POST /api/emulators/apk/jobs/{id}/cancel`
- Batch installs use a 10-minute installapp budget (was 30 minutes)

## 0.2.3 — 2026-10-24

### Updates UI
- Stable channel compares app versions against the highest published GitHub release (not `main` tip SHA or `/releases/latest` publish order)
- Same installed version shows **Up to date** even when `main` has moved; newer releases show as `v0.1.13 → v0.2.2`
- Apply update downloads that same highest-version release zip

## 0.2.2 — 2026-10-24

### APK updates
- Merge of v0.1.13 APK reliability fixes onto the Frostguard / dual-provider line
- Download/sync only fills the APK cache; Restore auto-queues install on selected emulators after a successful download
- Install jobs fail if the emulator remains on an older version or still shows the in-game Update dialog
- Force-stop before uninstall; verify version before launching the game; retry install once if the first attempt left the old build
- Stop mid-batch cache oscillation (APK20 XAPK `game.zip` size ≠ GnBots Content-Length)
- `apk_source_policy` (`auto` / `gnbots` / `third_party`): default `auto` keeps whichever source has the newer Whiteout `versionName`
- Partial batch jobs list which instance indexes failed and why
- APK20 ABI mismatches list available architectures (Whiteout catalog is currently arm64-v8a only)

## 0.2.1 — 2026-10-24

### Frostguard parity progress
- Global Start/Stop/Stop All/Stop Emulators dispatch through Frostguard bridge + emulator quit when `bot_provider` is frostguard (GnBots Remote API path unchanged)
- Dashboard accounts from Frostguard SQLite profiles + emulator running indexes; `botActive` via pid/lock/tasks
- Screenshots via `EmulatorBackend.screencap_png` mapped by profile instance index
- User-data writers only (workspace `frostguard.db`): profile/task enable toggles, upsert, provision profile insert — never Frostguard framework/install files
- Provision Add Account writes Frostguard workspace profiles when provider is frostguard
- Auto-stop and stuck-screen instance resolution aware of Frostguard; `/api/bot/reconnect` for active provider

## 0.2.0 — 2026-10-23

### Dual bot providers
- Select **GnBots** (default), **Frostguard**, or **auto** under Monitor settings → Bot provider
- Frostguard observe via read-only workspace SQLite/logs/lock (no wosbot changes)
- Sentinel localhost bridge to Frostguard `/pid` + `/command` for host and `/startbot`/`/stopbot` when Telegram command server is up
- Dashboard exposes `botProvider`, `botCapabilities`, `botOnline` while keeping all existing GnBots fields
- Host start/stop/restart routes also available as `/api/host/bot/*` and dispatch by active provider

### Multi-emulator
- `EmulatorBackend` for **LDPlayer** (full), **MEmu**, **Nox**, and **MuMu**
- Settings → Emulator provider with path overrides; `auto` follows GnBots emulator hints
- Restore/`.ldbk` remains LDPlayer-only; other emulators support list/launch/quit/ADB/screencap
- Docs: `docs/FROSTGUARD.md`, `docs/EMULATORS.md`

## 0.1.13 — 2026-10-24

### APK updates
- Same APK source/install reliability fixes as 0.2.2, released on the 0.1.x line for operators not yet on 0.2.x

## 0.1.12 — 2026-10-23

### APK updates
- Third-party APK catalog defaults to on (`apk_third_party_provider=apk20`) and auto-fills package/ABI from GnBots `LDPath64`/`LDPath32` and the LDPlayer install path
- Checks/downloads the latest Whiteout XAPK even when GnBots has not updated its `game.zip`
- Auto-update APKs and Restore “Check/Download latest APK” use the newer of the GnBots URL or third-party source
- Prefer a newer GnBots `game.zip` size update over a mid-tier third-party catalog build
- Restage XAPK `game.zip` into `main`/`arch`/`pack` without corrupting the local APK cache
- Batch restore-all runs one instance at a time so LDPlayer/resource-pack waits no longer stall siblings; Restore UI keeps polling the rest of the queue after the first finishes
- Bulk APK updates use a shorter resource-pack budget and continue to the next instance if a pack wait stalls

### Stability
- After Start/Stop, bump the dashboard cache epoch and force fresh burst refreshes so an in-flight rebuild cannot keep showing the pre-change bot state

## 0.1.11 — 2026-10-15

### Stability
- Keep the dashboard usable across multi-day runs by caching builds when GnBots is offline and skipping overlapping refreshes
- Move the Windows service check off the request thread so the page can still load
- Limit concurrent screenshot downloads and slow the APK probe so the server does not stall
- Rotate the runtime log instead of letting it grow without a limit

### Settings
- Unlock bulk action fields when no bot session is running, including while GnBots is offline

## 0.1.10 — 2026-08-26

### Stuck-screen learning
- Learn same-screen timeout patterns (for example event pages) into reviewable rules
- Optional auto-fix: Press Back, restart emulator, or warn the user (web push)
- Settings → Automation panel to enable learning/auto-fix and edit rules
- Docs: `docs/AUTOMATION.md`

### PWA notifications
- Fix Android/iOS status-bar notification icon showing as a white box by shipping a transparent white silhouette badge (`notification-badge.png`) separate from the color popup icon

## 0.1.9 — 2026-08-26

### Bug fix
- Bulk / selected APK updates now queue background jobs and return immediately, so reverse proxies no longer surface HTTP 502 on refresh while emulators are still updating
- Restore tab resumes in-progress APK jobs after refresh and shows live progress

### Automation
- Settings → Automation: optional auto-stop GnBots on problem emulators, auto APK updates when newer packages are available (bot stopped), common-issues report, and playbook suggestions
- Optional OpenAI-compatible assistant enrichment via `assistant_api_url` / `assistant_api_key`
- Docs: `docs/AUTOMATION.md`

## 0.1.8 — 2026-07-23

### Updates
- Keep the apply progress window responsive: run update work in a background `-NoUi` process and poll a status file for the bar
- Use ASCII-safe strings / UTF-8 BOM so PowerShell 5.1 does not misparse the apply script
- Send GitHub `User-Agent` on release zip download to avoid anonymous 403s

## 0.1.7 — 2026-07-23

### Restore & Whiteout APK
- Stage Dropbox/OneDrive APKs to TEMP before install to avoid mid-install stalls
- Use `pm uninstall -k` plus `install-multiple --no-streaming` for split APK upgrades
- Fix WinError 32 temp `.apk` lock by closing `mkstemp` handles before cleanup
- Add Pillow for screenshot classification; tighten Download Now / Enter Game detection
- Stop pre-launch settings from hanging forever when ldconsole times out
- Persist installed APK versions from running GnBots sessions; force APK refresh after restore

## 0.1.6 — 2026-07-22

### Updates
- Fix Apply targeting `_internal` instead of the install root
- Show a desktop “Updating Sentinel” progress window during apply
- Run apply from TEMP so `scripts/` can be replaced without file locks
- Harden logging/backup against Dropbox-locked `update.log`
- Overlay release files with robocopy merge; stage `gnbot-monitor.new.exe` when locked
- Treat portable exe installs as release mode even when nested under a git clone
- Show `vX.Y.Z` beside the Sentinel title; tolerate UTF-8 BOM in `version.json`

## 0.1.5 — 2026-07-22

### GnBots launch & detection
- Launch GnBots as a normal GUI process (no `CREATE_NO_WINDOW` / `SW_HIDE`) so the window is visible
- Fix dashboard host buttons and idle-shutdown countdown when process is running
- Optimistic Launch/Close UI; unlock controls immediately instead of awaiting long refresh bursts
- Start without force-restart so a second Launch click does not kill a fresh instance
- Re-resolve GnBots API port each watcher poll (5509 when 5508 is busy)

### Version & updates
- Show Sentinel version on the dashboard header and Settings → Updates
- Add pytest coverage for update check, apply API, and release zip preserve rules
- Stop preserving `version.json` on release apply so the stamped version advances

## 0.1.4 — 2026-07-12

### Reverse proxy
- Bump dashboard CSS cache-bust to `v=70` so nginx-cached 504s on `styles.css?v=62` no longer break remote access
- Bump service worker shell cache to invalidate stale offline CSS

## 0.1.3 — 2026-07-12

### Screen flicker
- Hide all subprocess windows (`CREATE_NO_WINDOW`) for `sc.exe`, `aapt.exe`, `ldconsole`, and PowerShell spawns
- Cache LDRemoteSvc queries to avoid repeated `sc query` flashes during dashboard refresh
- Debounce hung-monitor force-restarts (180s when port is open) to stop restart loops
- Replace VBS hidden launcher with .NET `ProcessStartInfo` (`CreateNoWindow`)

### Tray & screenshots
- Re-enable tray icon and screenshot polling in headless mode (flicker fixes made these safe again)
- Restore screenshot interval from config in headless; load screenshots on dashboard init
- Start tray once at watcher startup instead of every poll cycle

### Stack / deploy
- Add `hidden-powershell.ps1` shared launcher and `watch-visible-windows.ps1` diagnostic
- Apply pending `gnbot-monitor.new.exe` swap on next monitor start when file is locked
- Native GnBots start/stop from dashboard without spawning visible PowerShell

## 0.1.2 — 2026-07-11

### Bug fix
- Fix PowerShell parse error in `gnbots-suppress.ps1` that blocked GnBots launch from the dashboard

### UI / flicker
- Stop watcher from force-restarting the tray every poll cycle (hidden PowerShell flashes)
- Launch tray via `SentinelTray.exe` when available; add restart cooldown
- Remove invisible WinForms shell from tray app message loop
- Run stack startup from splash via hidden process instead of `Start-Job` console child
- Hide all dashboard-spawned PowerShell windows (`-WindowStyle Hidden` + `CREATE_NO_WINDOW`)

## 0.1.1 — 2026-07-11

### Branding & release artifacts
- Rename downloads to **Sentinel-Setup.exe** and **Sentinel.zip** (replacing GnBotsMonitor names)
- Fix frozen monitor static assets and headless uvicorn logging on Windows
- Stop watcher flicker from spawning visible PowerShell windows

## 0.1.0 — 2026-07-11

### Native Windows launchers
- **Sentinel.exe** — stack launcher with splash screen (delegates to existing PowerShell orchestration)
- **SentinelSetup.exe** — desktop first-run setup wizard
- **SentinelTray.exe** — system tray entry point
- Frozen release ships EXEs instead of `.bat` user entry points

### Build & install
- `build-native.ps1` publishes C# launchers into the release folder
- Inno Setup installer shortcuts point at `Sentinel.exe` and `SentinelSetup.exe`
- CI workflow builds native launchers and attaches Setup.exe + zip to GitHub releases

### Integration
- Dashboard `/api/setup/launch-wizard` prefers `SentinelSetup.exe`
- Updates restart via `Sentinel.exe` when present
- Dev `.bat` wrappers remain as fallbacks for git clones

## 1.0.0-rc1 — 2026-07-11

### Release packaging
- Add `config.example.json`, `VERSION`, and `Sentinel-Install.bat`
- Gitignore local `config.json`; first-run copies from example via `install-headless.ps1`
- `scripts/package-release.ps1` builds a distributable zip (no venv, logs, secrets, or probe scripts)
- Remove hardcoded APK URL from source; set `whiteout_apk_url` in config

### Fixes since verification matrix
- Provision: poll LDPlayer instance list after `ldconsole add` (exit code is often the new index)
- Restore/provision: persist installed APK version to `whiteout_apk_state` so offline Restore tab shows the version
- Backfill APK version from restore log when config state is empty

### Verified (2026-07-10/11)
- 161 pytest, QA 10/10 ×2, UAC 11/11, restore E2E pass
- Portability and elevation matrix pass
