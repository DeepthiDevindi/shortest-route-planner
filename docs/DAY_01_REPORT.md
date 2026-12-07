# Day 1 Report

Report date: 2026-12-07

## 1. Overall status

Partially completed. Foundation and local backend/mobile verification are complete. Live Docker/Valhalla routing and Android physical-device verification remain blocked.

## 2. Environment

- Windows 11 Home, OS build 26300, 64-bit.
- 15.69 GB RAM reported by Windows.
- C: 374.29 GB total and 40.34 GB free.
- Git 2.53.0.windows.2.
- Flutter 3.50.1 stable; Dart 3.14.0.
- Flutter doctor: Android licenses incomplete (1 of 8 not accepted), Android SDK 36.0.0 present, JDK 23.0.1, no ADB devices reported.
- Chrome and Edge available. Windows desktop target available.
- Python 3.14.0 global and Python 3.12.2 uv-managed local interpreter.
- uv 0.13.9.
- Docker 29.9.3, Compose v5.7.0.
- Docker daemon unavailable because Docker Desktop Linux engine was not running.
- WSL2 installed distributions are Ubuntu, docker-desktop and Ubuntu-24.04, but Docker and Valhalla execution was blocked.
- Port 8080 was occupied by PHP process PID 26524; local FastAPI verification used 8081.

## 3. Selected versions

See `docs/TECH_STACK.md`. Key resolved versions: FastAPI 0.165.2, Pydantic 2.14.4, Pydantic Settings 2.16.4, HTTPX 0.29.0, OR-Tools 9.15.6755, Pytest 8.4.2, Ruff 0.17.6, Flutter Riverpod 3.5.0, Dio 5.11.1, Drift 2.35.4, MapLibre 0.28.1.

## 4. Completed implementation

- Initialized the `shortest-route-planner` Git repository and monorepo structure.
- Added FastAPI app and versioned health API.
- Added typed settings, structured logging, consistent JSON errors and HTTP timeouts.
- Added readiness behavior for Valhalla, Nominatim and map tiles.
- Added Flutter app foundation, Riverpod health provider, Dio health client and Material 3 home screen.
- Added mock and startup Flutter tests.
- Added Compose, backend Dockerfile, environment example, ignore rules and GitHub Actions CI.
- Added project architecture, requirements, accuracy and ADR documentation.
- Added Sri Lanka Geofabrik download script.

## 5. Architecture decisions

Road distance is the sole optimization objective. Valhalla is the production routing engine. The backend owns optimization and matrix logic. Integer metres are the internal objective unit. The mobile UI does not contain optimization logic.

## 6. Commands executed

- `git init`
- `flutter create --org com.routeplanner --project-name shortest_route_planner`
- `uv init --python 3.12`
- `uv add` and `uv sync --locked`
- `flutter pub add` / `flutter pub get`
- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run pytest -q`
- `dart format`
- `flutter analyze`
- `flutter test`
- `docker compose --env-file .env.example config`
- `uv run uvicorn app.main:app --host 127.0.0.1 --port 8081`

## 7. Running service

The FastAPI backend was running on `127.0.0.1:8081` during validation.

## 8. Test results

Backend:
- Passed: 4
- Failed: 0
- Skipped: 0

Mobile:
- Passed: 3
- Failed: 0
- Skipped: 0

Backend format/lint: passed after correcting import and formatting issues.
Flutter analyzer: passed with no issues.
Flutter formatting: passed.
Docker Compose syntax: passed.

## 9. Live health results

`GET /api/v1/health` returned:

```json
{"status":"ok","service":"Shortest Route Planner API","version":"0.1.0","environment":"development"}
```

`GET /api/v1/health/ready` returned HTTP 503 as expected with Valhalla unavailable and optional services unknown.

## 10. Valhalla routing validation

Status: blocked, not verified. Docker Desktop was stopped and the Valhalla container could not be started. No route, matrix, unreachable-road, distance precision or geometry result was claimed. The Sri Lanka PBF was not downloaded or built.

Verified:
- Sri Lanka Geofabrik PBF URL identified.
- Compose service syntax validated.
- Readiness behavior was validated for unavailable Valhalla.

Partially verified:
- Valhalla image and endpoint configuration exist in Compose, but no image pull or service execution was performed.

## 11. Security verification

No credentials or API keys were added. `.env` and geographical datasets are ignored. Android cleartext HTTP is enabled only in the debug manifest. Docker ports are not public for Valhalla itself.

## 12. Remaining blockers

- Start Docker Desktop and rerun Docker Compose.
- Build the Sri Lanka Valhalla tile set.
- Execute live matrix and route fixtures.
- Accept Android SDK licenses if installing/running Android targets.
- Provide or start an Android emulator/physical device.
- Port 8080 conflict: use 8081 for local host testing or stop the unrelated PHP process.

## 13. Manual verification

```powershell
cd backend
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8081

# In another shell
Invoke-RestMethod http://127.0.0.1:8081/api/v1/health
```

Docker:

```powershell
Copy-Item .env.example .env
docker compose config
docker compose up --build backend
```

## 14. Git status

No commits; all work is on the initial `master` branch. Files are untracked. No commit or push was created.

## 15. Recommended commit message

`feat: establish shortest route planner foundation and validate distance-based routing`

## 16. Day 2 prerequisites

- Docker Desktop running.
- Live Valhalla `/status`, `/sources_to_targets` or `/matrix`, and `/route` endpoints verified.
- Sri Lanka OSM extract built or a controlled fixture available.
- Android device/emulator available if mobile runtime testing is required.
