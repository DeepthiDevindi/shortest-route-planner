# Architecture

The monorepo has feature-first Flutter code, a versioned FastAPI service, Valhalla routing infrastructure and optional Nominatim/map-tile services. The mobile app communicates only over HTTP. OR-Tools and future optimization logic remain in the independent backend. Valhalla owns legal road paths and integer-metre matrix results.

The `/api/v1/health` and `/api/v1/health/ready` endpoints establish dependency lifecycle behavior. Route optimization, geocoding and route rendering are separate later concerns.
