# Development Setup

Windows requirements: Flutter stable, Dart SDK, JDK, Python 3.12, uv, Git and Docker Desktop.

Backend:

```powershell
cd backend
uv sync --locked
$env:VALHALLA_URL = "http://127.0.0.1:8002"
$env:ROUTING_DATASET_IDENTIFIER = "geofabrik-sri-lanka-261206"
uv run uvicorn app.main:app --host 127.0.0.1 --port 8080
```

When port 8080 is occupied, use another local port such as 8081. Open `/docs` on the selected backend port to submit `POST /api/v1/routing/route`. Swagger documents the request, response, error contract, coordinate order and unverified optimality status.

Docker:

```powershell
Copy-Item .env.example .env
docker compose config
.\scripts\download_sri_lanka_osm.ps1
.\scripts\build_valhalla_tiles.ps1
docker compose up --build -d backend
```

The Valhalla service is intentionally opt-in. The initial tile build can take significant time and disk space:

```powershell
docker compose --profile routing up -d valhalla
docker compose --profile routing ps
docker compose --profile routing logs -f valhalla
docker compose --profile routing stop valhalla
```

For a fresh data directory, run `.\scripts\build_valhalla_tiles.ps1` before starting Valhalla directly. The script waits for service status, sets the 500,000 m hierarchy-culling limit required by shortest-distance requests, restarts the service to apply it, and verifies that Colombo Fort can be located on a routing edge. To rebuild after an OSM update, run `.\scripts\download_sri_lanka_osm.ps1` and then `.\scripts\build_valhalla_tiles.ps1 -Rebuild`. Rebuilding is explicit and may temporarily make the routing service unavailable.

Valhalla is published only on host loopback port 8002 for local tests; containers use the internal service name. The backend readiness check returns 503 until Valhalla has a road edge near Colombo Fort. For live route tests:

```powershell
cd backend
$env:RUN_ROUTING_INTEGRATION = "1"
$env:VALHALLA_INTEGRATION_URL = "http://127.0.0.1:8002"
uv run pytest -m routing_integration -v
```

To build a small isolated Valhalla graph from the checked-in OSM XML fixture, compare shortest-distance and travel-time paths against an independent Dijkstra reference, and test one-way/unreachable cases:

```powershell
.\scripts\test_valhalla_distance_fixture.ps1
```

The script requires the Day 2 Valhalla config and admin database, uses the pinned Valhalla image, binds only to loopback port 8003 by default, and removes only its own temporary container and data.

The backend matrix endpoint accepts at most 15 destinations plus the fixed start. It defaults to four concurrent downstream requests, a 60-second matrix deadline and a 256-entry/300-second in-memory cache. Override settings with `MATRIX_MAX_DESTINATIONS`, `MATRIX_MAX_CONCURRENCY`, `MATRIX_REQUEST_TIMEOUT_SECONDS`, `MATRIX_CACHE_MAX_ENTRIES` and `MATRIX_CACHE_TTL_SECONDS`.

For Android emulator use `http://10.0.2.2:8080`. A physical device must use the host LAN address and debug-only cleartext configuration.

The debug Android manifest permits cleartext HTTP only for development builds. Release builds do not enable cleartext traffic. MapLibre 0.28.1 is included but no map style or map screen is initialized in Day 1. Native MapLibre configuration must be rechecked before the map feature is enabled.
