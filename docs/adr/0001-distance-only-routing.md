# ADR 0001: Distance-Only Routing

Status: accepted pending live Valhalla validation.

Decision: Valhalla is the sole road-routing engine. The application objective uses road distance, not travel time or traffic. Routing requests use directed coordinates and a consistent distance-costing profile. Matrix values are integer metres. Heuristic results will be explicitly labeled approximate.

Consequences: The implementation must handle unreachable pairs, one-way restrictions and matrix/geometry precision explicitly. `shortest=true` alone is not assumed to prove global optimality until verified.
