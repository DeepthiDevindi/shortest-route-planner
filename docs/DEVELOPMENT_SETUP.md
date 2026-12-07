# Development Setup

Windows requirements: Flutter stable, Dart SDK, JDK, Python 3.12, uv, Git and Docker Desktop.

Backend:

```powershell
cd backend
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Docker:

```powershell
Copy-Item .env.example .env
docker compose config
docker compose up --build backend
```

For Android emulator use `http://10.0.2.2:8080`. A physical device must use the host LAN address and debug-only cleartext configuration.

The debug Android manifest permits cleartext HTTP only for development builds. Release builds do not enable cleartext traffic. MapLibre 0.28.1 is included but no map style or map screen is initialized in Day 1. Native MapLibre configuration must be rechecked before the map feature is enabled.
