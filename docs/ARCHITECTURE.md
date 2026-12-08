# Architecture

The monorepo has feature-first Flutter code, a versioned FastAPI service, Valhalla routing infrastructure and optional Nominatim/map-tile services. The mobile app communicates only over HTTP. OR-Tools and future optimization logic remain in the independent backend. Valhalla owns legal road paths. The public `POST /api/v1/routing/route` endpoint delegates to the internal Valhalla adapter through a testable routing service; the complete distance matrix and route optimization remain future work.

The `/api/v1/health` endpoint reports process availability. `/api/v1/health/ready` checks Valhalla status and a routable edge near Colombo Fort, caching the result for a short configurable TTL. The route API validates inputs, enforces the fixed automobile/distance-only request options, checks snapping and converts Valhalla polyline6 geometry to GeoJSON. Route optimization, matrix generation, geocoding and mobile route rendering are separate later concerns.

FastAPI owns a pooled asynchronous HTTPX client for the application lifespan. Routing has independent connect, read and total request timeouts; route logging excludes user coordinates. The API reports the configured hierarchy-culling threshold while marking its per-request effective state and global optimality as unverified.

Day 4 adds `POST /api/v1/routing/matrix`, a reusable matrix service, bounded pairwise scheduling and a bounded in-memory cache. Matrix locations retain start-first and destination-supplied ordering. Each non-diagonal directed pair calls the existing Valhalla route adapter independently. A matrix request has a 60-second overall deadline and defaults to four downstream requests concurrently. Native Valhalla `/sources_to_targets` is evaluated separately but is not the production strategy because its unreachable-pair behavior was not sufficiently reliable.

Valhalla is an opt-in Compose `routing` profile using the official scripted image. The Sri Lanka PBF and built tiles persist under the ignored `infrastructure/valhalla/data/` directory. Normal Compose application startup does not launch the routing profile or build a dataset.
