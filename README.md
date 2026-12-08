# Shortest Route Planner

Standalone Flutter and FastAPI application for fixed-start, open-route road-distance optimization in Sri Lanka.

## Day 1 scope

- Flutter mobile foundation with Riverpod, Dio, Drift dependencies and a backend health screen.
- FastAPI versioned health API.
- Docker Compose for the backend and Valhalla.
- No routing optimization endpoint is implemented in Day 1.

## Day 2 scope

- Verified Sri Lanka OpenStreetMap extract and reproducible Valhalla tile-build setup.
- Internal Valhalla route client with input validation, snap-distance enforcement and explicit routing errors.
- Routing dependency readiness check and live Sri Lankan route tests.

## Day 3 scope

- Public point-to-point endpoint: `POST /api/v1/routing/route`.
- Validated shortest-distance automobile routing, road-snapped endpoints, and decoded GeoJSON LineString geometry.
- Explicit routing accuracy metadata; the API does not claim global mathematical optimality.
- The distance matrix and route optimizer are not implemented yet.

See the [Day 2 implementation report](docs/DAY_02_REPORT.md) and [Day 3 implementation report](docs/DAY_03_REPORT.md) for verified results and limitations.

## Day 4 scope

- Public directed matrix endpoint: `POST /api/v1/routing/matrix`.
- Fixed start-first ordering, up to 15 destinations, 16-location maximum.
- Bounded pairwise Valhalla routing, null unreachable pairs and structured dependency failures.
- Bounded in-memory cache, configurable concurrency and matrix deadline.
- Native `/sources_to_targets` evaluation; pairwise routing remains the verified production strategy.
- Held–Karp, OR-Tools and mobile matrix UI remain out of scope.

See [docs/DAY_04_REPORT.md](docs/DAY_04_REPORT.md) and [docs/API_REFERENCE.md](docs/API_REFERENCE.md).

## Local startup

```powershell
Copy-Item .env.example .env
docker compose --env-file .env.example config
```

Backend without Docker:

```powershell
cd backend
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8080
```

With Valhalla running, open `http://127.0.0.1:8080/docs` to try the point-to-point API. The route endpoint is documented in [API_REFERENCE.md](docs/API_REFERENCE.md).

Routing data is intentionally opt-in:

```powershell
.\scripts\download_sri_lanka_osm.ps1
.\scripts\build_valhalla_tiles.ps1
docker compose up --build -d backend
```

Mobile:

```powershell
cd mobile
flutter pub get
flutter run -d windows
```
