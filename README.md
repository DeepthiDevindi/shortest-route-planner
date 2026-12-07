# Shortest Route Planner

Standalone Flutter and FastAPI application for fixed-start, open-route road-distance optimization in Sri Lanka.

## Day 1 scope

- Flutter mobile foundation with Riverpod, Dio, Drift dependencies and a backend health screen.
- FastAPI versioned health API.
- Docker Compose for the backend and Valhalla.
- Sri Lanka OSM download script and routing validation documentation.
- No routing optimization endpoint is implemented in Day 1.

## Local startup

```powershell
Copy-Item .env.example .env
docker compose up --build backend
```

Backend without Docker:

```powershell
cd backend
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Mobile:

```powershell
cd mobile
flutter pub get
flutter run -d windows
```
