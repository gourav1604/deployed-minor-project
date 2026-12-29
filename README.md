# GateScribe college demo

This checkout runs independently on port 8124. It has its own accounts, configuration, video and database. The original project on port 8123 can stay open.

## Share a temporary Cloudflare link

1. Run **Start-GateScribe.cmd** and verify the [local monitor](http://127.0.0.1:8124/live?view=video). Keep the server running.
2. Install [cloudflared](https://developers.cloudflare.com/tunnel/downloads/) if you do not have it. The launcher checks for a portable Windows binary in `.git/gatescribe-tools/` before looking on PATH.
3. Run **Share-Cloudflare.cmd** in this folder. Wait for **Verified GateScribe link**. If public DNS is unavailable, use the local dashboard. Anyone with the URL can reach the login screen. Use the viewer account for a read-only demonstration and keep the admin password private.
4. Stop sharing with **Ctrl+C** in the tunnel window. **Stop-Cloudflare.cmd** also stops this checkout’s portable Windows connector when running in the background. The local dashboard stays available. A new tunnel generates a different URL.

Only the dashboard port is shared. Keep the phone and laptop on the same local network for pairing. Internet access is required for the tunnel. Keep the local monitor available for an offline presentation.

### Optional Pinggy fallback

If Cloudflare cannot verify a link, close its tunnel and run **Share-Pinggy.cmd** while the demo is running. This explicitly uses a different provider. Windows OpenSSH must be installed. The launcher creates a separate local SSH key for this demo. It does not use your GitHub key.

Wait for **Verified GateScribe link**. Pinggy may show a notice before the sign-in page. Check the address and choose **Enter site** for your own demo. Free tunnels expire in 60 minutes. The temporary hostname can include your public IP address. Share it only with your audience. Press **Ctrl+C** or run **Stop-Pinggy.cmd** to stop sharing earlier. The next run will issue a new address.

**SISTec campus bus entry and exit register**

GateScribe runs on the guard-room computer. It detects buses in a video or camera feed, tracks each bus across a virtual line, and records **Entry** or **Exit** with the local date, time and a snapshot. Guards can review crossings, correct mistakes and export daily, weekly, monthly or custom reports.

[Windows setup](#run-on-a-new-windows-pc) · [Sign in](#3-sign-in) · [Video demo](#try-a-video) · [Phone camera](#use-a-phone-camera) · [Troubleshooting](#troubleshooting) · [Development](#development)

> **What comes with a clone**
>
> The repository includes the dashboard, detection service, tests and launch scripts. Campus videos, gate photos, credentials and saved records stay on the original computer. On a new PC you can upload a bus video or connect a camera. The launcher downloads the detection model on first use.

## Run on a new Windows PC

### 1. Install the prerequisites

| Software | Version used for the Windows setup | Purpose |
| --- | --- | --- |
| [Python](https://www.python.org/downloads/windows/) | 3.13, 64-bit | Backend and detection. Enable **Add Python to PATH** during installation. |
| [Node.js](https://nodejs.org/en/download) | 22 with npm | Builds the dashboard |
| [Git for Windows](https://git-scm.com/downloads/win) | Git with OpenSSL | Clones the repository and provides OpenSSL for the phone camera |

Open a **new PowerShell** window and check the installed tools.

```powershell
python --version
node --version
npm.cmd --version
git --version
```

### 2. Clone and start

Run these commands in a writable folder. The last command starts both the dashboard and API.

```powershell
git clone https://github.com/gourav1604/deployed-minor-project.git GateScribeDemo
cd GateScribeDemo
python scripts/start.py
```

If you downloaded the GitHub ZIP, extract it completely. Open the folder containing `Start-GateScribe.cmd` and double-click that file instead.

The first run needs internet access and can take several minutes. The launcher generates a private `.env`, creates `backend/.venv`, installs Python packages, verifies the YOLO11n weights, installs the frontend dependencies and builds the web app. There is no separate database server or virtual environment activation step.

Once the server is running, open **[http://127.0.0.1:8124](http://127.0.0.1:8124)** in a regular Chrome or Edge window on the same PC. Leave PowerShell open while using GateScribe. Press **Ctrl+C** in that window to stop the server.

### 3. Sign in

Open the generated **`.env`** in the project folder using Notepad. In a second PowerShell window opened in that folder, you can run `notepad .env`.

| Account | Fields in `.env` | Access |
| --- | --- | --- |
| Administrator | `ADMIN_USERNAME` and `ADMIN_PASSWORD` | Camera setup, detection controls, corrections, backups and reports |
| Viewer | `USER_USERNAME` and `USER_PASSWORD` | Monitor, register and reports |

The default usernames are `admin` and `user`. Each installation generates its own passwords. Enter the values without surrounding quotes. The sample values in `.env.example` are placeholders. Keep `.env` private.

### 4. Start again later

Double-click **Start-GateScribe.cmd** or run the following command from the project folder. The launcher keeps the existing login credentials and data.

```powershell
python scripts/start.py
```

## Try a video

1. Sign in as administrator and open **Camera Setup → Demo video → Upload video**. Select a local MP4, AVI, MOV or MKV file up to 250 MB. A stationary camera with the entire crossing in view works best.
2. Drag the two blue endpoints across the lane. Place the green point on the side **inside campus**. A bus crossing toward that side is an entry. A crossing in the opposite direction is an exit. Use **Flip direction** if the directions are reversed.
3. Leave **Recording start** blank to log the local time at each crossing, including after a pause. To reconstruct the original timeline, enter the date and time of the first frame. GateScribe then adds each crossing's video offset.
4. Choose **Save and open monitor → Start detection**. Watch the tracking boxes and crossing line. Allow **Finishing detection** to reach **Completed** so the last samples are processed.
5. Open **Event Register** in **Demo mode**. Select a crossing to check its date, time and snapshot. Restarting a recording creates another session.

### Optional SISTec main gate demo

If you have the private `GateScribe-SISTec-Local-Media.zip`, copy it to the new PC's Downloads folder. From the project root, run this command **before first startup** to install the video and gate images together.

```powershell
Expand-Archive -LiteralPath "$HOME\Downloads\GateScribe-SISTec-Local-Media.zip" -DestinationPath .
```

You can also copy the files individually to the locations below. Keep these files out of Git.

| Location relative to the project root | Effect |
| --- | --- |
| `backend/demo/sistec-campus.mp4` | Enables the built-in video |
| `frontend/public/sistec-gate/entry.webp` and `exit.webp` | Replaces the gate diagrams with the simulated bus views |
| `frontend/public/sistec-gate/in.jpg`, `out.jpg` and `side.jpg` | Enables the three original gate photos |

If you add images after the first setup, run `npm.cmd --prefix frontend run build` from the project root and restart the server. A first-time installation builds the dashboard automatically.

Use **Camera Setup → Demo video → Load SISTec demo** to restore the preset, then start detection. The original 30-second simulation uses two camera views. Both show buses moving away from the camera.

| Video time | View | Expected detections |
| --- | --- | --- |
| 0–15 seconds | Looking into campus through IN | 3 entries |
| 15–30 seconds | Looking out through OUT | 3 exits |

At the camera cut, GateScribe resets tracking and changes the virtual line. This switch is specific to the original, unmodified MP4 in the built-in path. An uploaded video uses one manually calibrated view. Each event still requires a detected crossing. **Gate preview** only displays images and never writes register entries.

## Use a phone camera

1. Connect the phone and computer to the same trusted Wi-Fi network or hotspot.
2. On the computer, open **Camera Setup → Phone camera → Phone browser**. Select the correct network address and scan the private QR code with the phone. The phone uses the pairing link, not the computer's dashboard URL.
3. Allow camera access, tap **Start Camera** and keep the phone steady in landscape orientation with its screen on. Confirm the preview on the computer.
4. Set the blue line and green inside point for this view. Phone calibration is stored separately from recorded video.
5. Select **Save and open monitor → Start detection**. Use **Live data** to review camera events. Stop detection on the computer and the camera on the phone when finished.

The phone service uses a local HTTPS certificate on port `8544`. If the phone cannot use the certificate, try **Manual pairing and USB** with an authorized Android device, or **IP camera app** with a trusted MJPEG or RTSP stream. Keep the QR link private. **New pairing code** invalidates the old link.

Laptop webcam and RTSP sources are also available under **Camera Setup**. Run one detection source at a time.

## Records and reports

- **Dashboard** shows activity for the selected data source. **Inside now** is an estimate based on recorded entries and exits, including prior days.
- **Event Register** supports date, direction and arrival filters. Administrators can correct an event or exclude a false detection with a reason. The original snapshot is preserved.
- **Reports** exports CSV and Excel and supports print or PDF. The default arrival window is 08:45–09:35 in Asia/Kolkata. Only entries receive punctuality grades.
- **Settings → Backup ZIP** saves both registers, available snapshots and correction history. Restore merges missing events and skips duplicates. Keep backup archives private.
- **Settings → Reset demo** removes recorded-video events and their snapshots. It leaves live camera events intact. Stop monitoring before resetting.

SQLite data, snapshots, camera settings, uploaded videos and local certificates live under `backend/data/`. The backup archive excludes uploaded videos, credentials and camera configuration. On another computer, use a fresh installation, restore your backup if needed and configure the camera again.

## How detection works

The React and TypeScript dashboard talks to a FastAPI service. OpenCV reads the frames, YOLO11n detects buses and ByteTrack assigns temporary track IDs. GateScribe checks the bottom centre of each box against the bounded virtual line. A margin around the line and duplicate suppression reduce repeated events. SQLite stores the register.

For recordings, YOLO uses a 512-pixel input and maps the results back to the preview size. A short buffer lets detection run ahead. If a result is late, playback waits for it before displaying the matching frame. **Syncing detection** means the computer is catching up. Source FPS describes the video file. Detection FPS measures the number of analyzed samples delivered per second during playback, excluding manual pauses.

The SISTec preset shows green boxes at IN and red boxes at OUT. On an uploaded road view, a confirmed exit turns that bus's box red. The preview can interpolate nearby boxes. Only analyzed frames can create events and snapshots. Lighting, occlusion, camera movement and missing frames can affect the count. A bus already beyond the line when detection starts has no observed crossing.

The project covers gate crossings only. It does not identify individual buses, read number plates or track routes or GPS positions.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Python or npm is missing | Reopen PowerShell after installing the prerequisites. Check the versions above. Use `npm.cmd` in PowerShell. |
| Sign-in fails | Use the generated `.env` from this installation. Check the username and omit quotes when entering the password. |
| The dashboard does not load | Keep the launcher running. Check [the health endpoint](http://127.0.0.1:8124/api/health) for `"status":"ok"`. If port 8124 is occupied, use the alternate port command below. |
| No built-in video button | Upload your own recording, or install the private MP4 at the exact path above and restart. |
| The model download fails | Check access to GitHub release assets, then run `python scripts/download_models.py` and restart. If a checksum fails, move the old model aside first. |
| No crossings appear | Verify the selected data source and date filter. Check that a bus crosses between the endpoints and moves beyond the margin. |
| The monitor shows **Syncing detection** | Close other CPU-intensive applications. Leave GateScribe running between rehearsal and presentation. It reuses predictions for identical video frames while tracking and logging each new session separately. |
| Phone preview is missing | Check the selected LAN address, OpenSSL, pairing code and access to port 8544 on the trusted private network. |
| Spreadsheet will not open | Download from a regular browser window. Check that the saved file ends in `.csv` or `.xlsx` and open it in a spreadsheet application. |

To start on a different dashboard port in PowerShell, use the following commands and open [http://127.0.0.1:8125](http://127.0.0.1:8125).

```powershell
$env:DASHBOARD_PORT = "8125"
python scripts/start.py
```

## Development

### Project layout

| Path | Contents |
| --- | --- |
| [frontend/src](frontend/src) | Dashboard, live monitor, setup, register and reports |
| [backend/app](backend/app) | API, authentication, video processing, event storage and exports |
| [backend/tests](backend/tests) | Automated tests using temporary data |
| [scripts](scripts) | First-run setup, model download and launcher |

### Build and test

Run from the project root after the first successful setup. These commands use PowerShell.

```powershell
npm.cmd --prefix frontend run build
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

The optional real-inference test requires the 30-second private MP4 and local model. From the `backend` folder, run the following commands.

```powershell
$env:GATESCRIBE_TEST_DEMO = "1"
.\.venv\Scripts\python.exe -m pytest -q tests/test_geometry_and_events.py::test_sistec_main_gate_recording
```

For hot reload, stop the normal launcher first. Start the API from the project root in one terminal.

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In another terminal at the project root, start Vite.

```powershell
npm.cmd --prefix frontend run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Use a single API worker so camera sessions share one runner.

### Other platforms and Docker

For a native installation with Python 3.13, venv, Node.js 22, npm and OpenSSL, use `python3.13 scripts/start.py` from the project root. On Linux, OpenCV may also need system libraries for OpenGL and GLib.

With Docker Compose and Python installed, run the following commands from the project root.

```sh
python scripts/setup_env.py
python scripts/download_models.py
docker compose up --build
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Stop the containers with `docker compose down`. The native Windows launcher is the recommended option for direct webcam access and phone pairing.
