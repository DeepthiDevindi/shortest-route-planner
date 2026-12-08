# Sri Lanka Valhalla Infrastructure

The project uses the official Valhalla 3.9.3 scripted image, pinned by digest in `compose.yaml`. Docker Hub's old `valhalla/valhalla` repository is no longer updated. The current supported image is `ghcr.io/valhalla/valhalla-scripted`.

The Geofabrik Sri Lanka latest extract was downloaded and verified on 2026-12-07. The snapshot in the resolved download URL is 2026-12-06:

- URL: `https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf`
- Resolved snapshot: `https://download.geofabrik.de/asia/sri-lanka/sri-lanka-261206.osm.pbf`
- Size: 144,900,211 bytes (138.19 MiB)
- Geofabrik MD5: `940581bf6c8cc1ab25c06b52bde06a95`
- Locally calculated SHA-256: `5a4c1ef9124dfe535775bb68aaa331b4f35e844c3e9630679b7b6a28db93624d`
- Full metadata: `infrastructure/valhalla/data/dataset_metadata.json` (ignored)

The upstream MD5 is checked before replacing a dataset. The downloader resumes `.part` files and preserves the previous valid PBF until a replacement passes checksum verification. The local SHA-256 is recorded for later integrity checks; it is not an upstream signed checksum.

## Initial setup

```powershell
.\scripts\download_sri_lanka_osm.ps1
.\scripts\build_valhalla_tiles.ps1
```

The build command starts Valhalla using the opt-in Compose `routing` profile, builds graph tiles from the local PBF if they do not already exist, configures the 500,000 m hierarchy-culling limit, and restarts the service to apply it. It then waits for `/status` and checks `/locate` around Colombo Fort. It reports an error if Docker or graph readiness is unavailable. Use this script before routing when setting up a fresh data directory; starting Valhalla directly with Compose leaves the generated default limit at zero.

## Service lifecycle

```powershell
docker compose --profile routing up -d valhalla
docker compose --profile routing ps
docker compose --profile routing logs -f valhalla
docker compose --profile routing stop valhalla
```

Routing data is stored in the ignored `infrastructure/valhalla/data/` bind-mounted directory and survives container recreation. Valhalla tiles are not built during normal backend startup. Re-download and explicitly rebuild after reviewing an OSM update:

```powershell
.\scripts\download_sri_lanka_osm.ps1
.\scripts\build_valhalla_tiles.ps1 -Rebuild
```

The current host has 15.69 GB RAM. Compose reserves at most 10 GB and uses two Valhalla build/server threads by default. Storage requirements exceed the PBF size because the generated graph, admin database and tile archive also consume disk. Allow several GB of free storage; measure actual output during the first successful build.

## Routing request profile

The internal client sends `costing=auto` with `shortest=true` and `disable_hierarchy_pruning=true`, without `date_time` or traffic settings. Legal auto access and turn restrictions remain in effect. Geometry is returned in Valhalla's default encoded polyline6 format. The backend enforces a 1,000 m endpoint snap distance and rejects missing route distance/geometry or failed routes.

Valhalla documentation states hierarchy culling can be disabled for an actual optimal route only below its configured maximum bee-line distance; otherwise Valhalla ignores that option. This project configures a 500,000 m threshold for Sri Lanka routing. Controlled live route comparisons are recorded in `docs/DAY_02_REPORT.md`; these do not establish mathematical optimality for every route or pair.

## Attribution and license

OpenStreetMap data is © OpenStreetMap contributors and is available under the Open Database License (ODbL). Any published use must provide attribution and comply with ODbL terms. The PBF, generated tiles, archives and metadata are excluded from Git.
