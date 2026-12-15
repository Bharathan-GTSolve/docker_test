# Nova Calculator — remote PySide6 on Render

This is an overlay for `Bharathan-GTSolve/docker_test`. The supplied `calculator.py` is byte-for-byte identical to the source previously uploaded. If you have changed that file locally since uploading it, keep your current copy instead. No Flask/React replacement is used. Existing optional `web/` files are not needed and are not copied into the Docker image. Existing Windows EXE CI job is retained.

## Local validation on Windows

1. Extract the ZIP into the root `C:\Users\Bharathan\Desktop\Docker Test`, replacing the matching runtime/CI files. Ensure `.github/workflows/ci.yml` and dotfiles are present; do not extract into a nested folder.
2. Start Docker Desktop. From the project root run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Test-Container.ps1 -KeepRunning
```

The script builds the actual image, runs the finite Qt smoke test, starts the persistent runtime at 512 MiB / 0.1 CPU, checks health, authentication, forbidden origins, private RFB transport, framebuffer bytes, session exclusivity, reconnect, and process survival, and prints Docker resource usage. It leaves the service running on loopback only if every test passes and `-KeepRunning` is specified. Open `http://127.0.0.1:10000` and use the random local credentials printed by the script. In the browser, test clicking and keyboard: `12*8` -> `96`, `0.1+0.2` -> `0.3`, division by zero, history, and copy. Close the browser and reopen to check persistence. Stop with the command printed by the script.

Without `-KeepRunning`, the script removes its test container on completion. If port 10000 is already in use, stop the conflicting local service or adjust both the host mapping and test URL. The local HTTP exception is never appropriate on Render. Run native Windows GUI as before: `python calculator.py`.

## GitHub CI

After local tests pass, inspect `git status` then stage the overlay files and commit. The Linux job runs both the finite smoke test and the persistent runtime test before the Windows EXE job. CI sets a fresh random test password, masks it, binds the host port to loopback, and cleans up the container even on failure.

```powershell
git add Dockerfile requirements.txt requirements-render.txt .dockerignore .gitignore render.yaml remote Test-Container.ps1 README-Render.md .github/workflows/ci.yml
git status
git commit -m "Serve original PySide6 GUI through authenticated noVNC"
git push origin main
```

Check https://github.com/Bharathan-GTSolve/docker_test/actions for a green run. Do not deploy if either container test fails.

## Render

The live Render dashboard was not accessible when preparing this overlay. For an existing manually configured Docker service, use Settings and adjust these values manually. Alternatively, use the supplied `render.yaml` with a new Blueprint (it can create a new service; do not create a duplicate by accident).

| Setting | Value |
| --- | --- |
| Repository | Bharathan-GTSolve/docker_test |
| Branch | main |
| Runtime | Docker |
| Root Directory | blank / repo root (not `web`) |
| Dockerfile Path | ./Dockerfile |
| Docker Build Context | . |
| Docker Command | blank (use image CMD) |
| Health Check Path | /health |
| Plan | Free, if available |
| Auto-Deploy | After CI Checks Pass |
| GUI_USERNAME | calculator |
| GUI_PASSWORD | unique high-entropy ASCII password, at least 20 characters; set as a secret |

Generate a password locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Paste only into the Render secret value, not Git or public chat. Do NOT set GUI_ALLOW_INSECURE_HTTP on Render. Render supplies PORT, default 10000. If existing service uses Python runtime and cannot change it to Docker, create a separate Docker web service. Keep automatic deployments disabled until the first new CI run is green. For the Blueprint, provide GUI_PASSWORD when prompted. The example service name and Singapore region are defaults, not a claim about your existing service.

Open the actual HTTPS URL from the Render dashboard. Enter HTTP Basic credentials when prompted; noVNC auto-connects, or click Connect if necessary. `GET /health` should return `{"status":"ok"}` without credentials. The noVNC WebSocket is on `/websockify` over WSS. Do not expose 5900, add a separate public VNC port, or configure a Flask start command.

## Security and runtime behavior

- A single authorized user controls one shared desktop. This is not a multi-user sandbox; history and clipboard are shared across sessions until the instance restarts. Keep credentials private. No shell or file-transfer interface is deliberately provided.
- Browser authentication uses HTTP Basic over Render TLS plus an 8-hour signed HttpOnly/SameSite=Strict/Secure cookie. The signing key changes on restart. Password changes require a service restart; active connections are not independently timed out by cookie expiry. Use a unique randomly generated password. Origin checks reject third-party WebSocket requests. Only `/health` is unauthenticated.
- Xvfb is protected with Xauthority and has no TCP listener. VNC listens on 127.0.0.1 only; the authenticated gateway translates binary WebSocket data to private RFB. The lack of separate VNC password is intentional on loopback. Do not publish that port. Non-root runtime, no full desktop environment, one GUI and one active browser connection.
- Qt's QTimer writes a heartbeat every two seconds. The health endpoint becomes unhealthy if heartbeat is stale; process supervision shuts down on child exit or prolonged GUI stall. Render can restart the service. Closing the actual Qt application also exits the supervisor; merely closing the browser does not close the GUI.
- Free Render instances provide limited CPU and RAM and may spin down after 15 minutes of inactivity or restart. History is in memory and not persistent across restart. There is no always-on guarantee. Use a paid service if continuous availability is required. Actual resource consumption must be verified on the real instance; image size is not runtime RSS.
- Dependencies are constrained to compatible version ranges, not a fully locked reproducible build. Once CI succeeds, freeze verified versions/digests and update them periodically for security. Debian's packaged noVNC is used; keep the base image and dependencies patched.

## Validation performed when preparing this update

Python syntax parsed, YAML parsed, original calculator SHA-256 unchanged. Real Xvfb/Openbox/x11vnc/aiohttp/noVNC asset serving and RFB/WebSocket tests passed in the authoring environment with an X11 test window and simulated GUI heartbeat. Docker was not installed there and PySide6 installation was unavailable, so the complete image, actual Qt GUI and Render deployment were NOT run there. Local Docker and GitHub CI are the required remaining verification gates.

A real Chromium noVNC page test was attempted but the authoring browser rejected the localhost URL with `ERR_BLOCKED_BY_ADMINISTRATOR`; browser rendering/input remains a manual acceptance test. The protocol-level integration checks passed.
