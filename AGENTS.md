# AI Coding Agent Instructions

Before modifying this project, read:

- docs/PROJECT_REQUIREMENTS.md
- docs/ARCHITECTURE.md
- docs/ACCURACY_REQUIREMENTS.md
- docs/adr/0001-distance-only-routing.md

Preserve the approved Flutter, FastAPI, Valhalla, MapLibre, Drift, Dio, Riverpod, OR-Tools and Docker stack. Optimize road distance only. Keep the starting point fixed and do not require a return leg. Use integer metres internally and never substitute straight-line distances or fabricate unreachable-road data. Keep the distance matrix and route geometry settings consistent. Do not claim heuristic answers are optimal. Run the smallest applicable tests and report actual results. Do not commit secrets or geographical datasets. Do not commit or push without explicit authorization.
