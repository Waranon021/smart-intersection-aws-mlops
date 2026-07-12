# Final Rail-Close Asok–Makkasan SUMO Geometry Reference

## Map reference

- Reference coordinate: **13°45'01.1"N, 100°33'49.6"E**
- Decimal coordinate: **13.7503056, 100.5637778**
- Visual evidence: `reports/figures/reference/fig_google_map_compact_reference.png`
- Modeling status: simplified conceptual geometry, not survey-grade GIS geometry

The supplied satellite reference shows a tightly grouped road/railway area. The final model keeps
32 m between the upper and lower road centerlines and 60 m between the west and east signal columns.
The railway remains at x = 0 m, and both road intersections with the railway remain real SUMO
`rail_crossing` junctions.

## Final proposed circulation

- Pink-box roads are normal two-lane bidirectional roads with one lane per direction.
- Blue-box arterial approaches permit both straight and left-turn movements.
- A four-lane orange connecting road was tested as an alternative but caused severe gridlock and railway spillback.
- The orange connector is therefore absent from the final proposed vehicle network.

## Coordinate layout

```text
                                     north / top

             west-side two-lane road      railway      east-side two-lane road
              one lane each direction        |          one lane each direction
                        ↕                    ↕                    ↕
                        |                    |                    |
3-lane upper road   --->+--------9.2 m-------X-------9.2 m--------+---> 4-lane upper road
                     y = +16 m               |                 y = +16 m
                        |                    |                    |
                        |<------ 32 m ------>|                    |
                        |                    |                    |
5-lane lower road   <---+--------6.0 m-------X-------9.2 m--------+<--- 4-lane lower road
                     y = -16 m               |                 y = -16 m
                       /                     |                    |
                      /                      |                    ↕
 one-lane curved slip road                  |       two-lane bidirectional road
                    /                        |
        4-lane northbound approach       railway
```

Generated lane lengths differ from source-node distances because netconvert subtracts junction
shapes. The 6.0-9.2 m links are deliberately retained as limited-storage zones rather than enlarged.

## Plain-XML source of truth

- `nodes.nod.xml`: rail-close coordinates, keep-clear nodes, and railway crossings
- `edges.edg.xml`: lane counts, directions, speeds, railway edges, and slip-road curve
- `connections.con.xml`: explicit legal lane-to-lane movements
- `routes.rou.xml`: chronologically ordered road and train demand
- `detectors.add.xml`: long approach detectors and exact short-zone bounds
- `simulation.sumocfg`: one-hour experiment configuration
- `asok_makkasan_final.net.xml`: generated netconvert output

The generated `.net.xml` must not be edited manually.

## Short-zone measurement

| Zone | Generated lanes | Detector method |
|---|---:|---|
| Upper entry before track | 3 | E2 using `pos=0.1`, `endPos=-0.1` |
| Upper exit after track | 4 | E2 using `pos=0.1`, `endPos=-0.1` |
| Lower entry before track | 4 | E2 using `pos=0.1`, `endPos=-0.1` |
| Lower exit after track | 5 | E2 using `pos=0.1`, `endPos=-0.1` |

The post-build validator reads actual lane lengths from the generated network and rejects any E2
detector whose start/end position lies outside its intended lane.

## Operational interpretation

The signals on each side of a railway crossing are coordinated:

1. prepare downstream exit green;
2. confirm the downstream short zone is not blocked;
3. confirm no railway block is active;
4. release the upstream entry movement;
5. hold the entry movement when downstream storage is blocked;
6. give approaching trains the highest-priority safety override.

## Validation boundary

The project validates geometry, detector confinement, route order, railway topology, protected
signal transitions, maximum green, downstream pre-clearance, and spillback entry holds. The model is
a reproducible academic prototype and must not be described as a field-calibrated digital twin or a
controller approved for direct real-world deployment.
