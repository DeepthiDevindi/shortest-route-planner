# Accuracy Requirements

All optimization inputs are integer metres. Each result must identify exact or heuristic status. `distance` costs must be used for road distance; Valhalla travel time is never an optimization objective. Directed source-destination pairs are mandatory because one-way roads and legal restrictions make reverse distances potentially different.

Unreachable pairs must be returned or treated as hard errors; production code must never replace them with straight-line values. Matrix and route geometry must use the same costing profile, vehicle type and routing options. Numerical comparison tolerances will be documented after live Valhalla validation.
