*This project has been created as part of the 42 curriculum by rmandimb.*

# Fly-in

## Description

Fly-in routes multiple drones through a network of zones while minimizing
simulation turns and respecting zone and connection capacities, blocked zones,
restricted transit times and priority zones. It uses cooperative A*,
an independent schedule validator and terminal/2D visualization. The project
is object-oriented, type-hinted and uses no external graph library.

## Instructions

Use Python 3.11. The terminal also works
without dependencies on Python 3.10+. Installation requires package access;
the GUI requires OpenGL and a graphical session.

```bash
make install                          # Install pinned dependencies in .venv
make run MAP=maps/easy/02_simple_fork.txt
make gui                              # Open the level selector
make gui MAP=maps/hard/03_ultimate_challenge.txt
```

Alternatively, run `python3 main.py <map_file> [options]` in terminal mode or
`.venv/bin/python main.py --gui` for the viewer.

- `--color auto|always|never` controls ANSI colors (default: auto).
- `--states` shows zone occupancy and drones in transit after each turn.
- `make check` validates all bundled maps without third-party packages.
- `make test`, `make lint` and `make lint-strict` run the tests and checks.
- `make debug` starts pdb; `make clean` removes caches; `make fclean` also removes the venv.

By default, turns go to stdout and statistics to stderr in terminal mode.
Invalid maps produce a clear error with the line number when applicable and
a non-zero exit status.

## Algorithm choices and implementation strategy

A* over zones alone cannot account for congestion: a full zone may become
available on the next turn. Fly-in therefore uses **cooperative space-time A***
with a reservation table.

- **Heuristic:** reverse Dijkstra computes each zone's shortest solo travel
  time to the goal once, ignoring congestion and blocked zones. Entering a
  restricted zone costs two turns; other moves cost one. The heuristic is
  admissible because reservations can only increase travel time.
- **Search:** each state is `(zone, turn)`, with priority `g + h`, where
  `g` is elapsed time and `h` is the solo distance. A drone may wait or move
  if the link and destination have available capacity at the relevant turns.
- **Coordination:** drones are planned sequentially. Each completed route is
  reserved so subsequent drones avoid conflicts while moving simultaneously
  during the replay.
- **Tie-breaks:** for equal arrival times, prefer waiting at the start, then
  visiting more priority zones on moves that reduce the remaining distance.
- **Termination:** the search deadline is the latest reserved arrival plus the
  shortest solo trip. On a reachable map, a drone can always wait at the start
  until earlier drones finish.
- **Validation:** an independent validator replays the output against the
  movement rules before any schedule is printed.

Zone capacity is checked after simultaneous departures. Link capacity counts
crossings started on the same turn in either direction. Restricted moves
occupy two turns, with `D1-origin-destination` printed before
`D1-destination`; waiting on a connection is forbidden. Start and end zones
have unlimited capacity.

**Complexity:** for Z zones, C connections, N drones and search horizon H,
reverse Dijkstra costs O((Z+C) log Z). Each A* search explores at most
S = Z(H+1) states, costing O((Z+C)(H+1) + S log S).
Fleet time is N such searches; memory is O(Z+C+S+N(H+1)).

**Limitation:** sequential planning guarantees a valid schedule on reachable
maps, but does not guarantee the globally optimal makespan. A time-expanded
flow network would be an alternative for global optimization.

**Structure:** `main.py` calls the parser, network, simulation and validator.
`pathfinder.py` implements A*, `reservations.py` manages capacities, and both
renderers replay the same simulation data.

## Visual representation

- **Terminal:** ANSI zone colors and optional occupancy/transit details make
  bottlenecks visible. Statistics report total turns, moves per turn, average
  drone travel time and total path cost.
- **2D viewer:** the airfield displays colored landing pads, numbered drones,
  active links and restricted transit positions. Hovering over a pad reveals
  its type and capacity, while playback controls help inspect waits and conflicts.

Menu controls: Left/Right (difficulty), Up/Down (map), Enter/click (launch).
Replay controls: Space (pause), Left/Right (step), Up/Down (speed), wheel
(zoom), WASD/ZQSD (pan), R (restart), Niveaux (menu). F11 toggles fullscreen;
Escape quits.

[Level selector](assets/home.jpg)

![Priority Puzzle replay](assets/replay.jpg)

## Example

Input — `maps/easy/02_simple_fork.txt`

```text
nb_drones: 4
start_hub: start 0 0 [color=green]
hub: junction 1 0 [color=yellow max_drones=2]
hub: path_a 2 1 [color=blue]
hub: path_b 2 -1 [color=blue]
end_hub: goal 3 0 [color=red]
connection: start-junction [max_link_capacity=2]
connection: junction-path_a
connection: junction-path_b
connection: path_a-goal
connection: path_b-goal
```

Expected stdout (one line per turn):

```text
D1-junction D2-junction
D1-path_a D2-path_b D3-junction D4-junction
D1-goal D2-goal D3-path_a D4-path_b
D3-goal D4-goal
```

## Benchmarks

| Map | Drones | Turns | Target |
|---|---:|---:|---:|
| Linear Path | 2 | 4 | 6 |
| Simple Fork | 4 | 4 | 8 |
| Basic Capacity | 4 | 4 | 6 |
| Dead End Trap | 5 | 8 | 12 |
| Circular Loop | 6 | 10 | 15 |
| Priority Puzzle | 5 | 6 | 12 |
| Maze Nightmare | 8 | 13 | 30 |
| Capacity Hell | 12 | 16 | 35 |
| Ultimate Challenge | 15 | 26 | 45 |
| The Impossible Dream (bonus) | 25 | 43 | < 45 |

## Resources

- Hart, Nilsson & Raphael (1968), *A Formal Basis for the Heuristic Determination of Minimum Cost Paths*.
- Dijkstra (1959), *A Note on Two Problems in Connexion with Graphs*.
- Silver (2005), *Cooperative Pathfinding*.
- [Python documentation](https://docs.python.org/3/) and [PEPs 257, 484 and 668](https://peps.python.org/).
- [pytest](https://docs.pytest.org/) and [Ursina API](https://www.ursinaengine.org/api_reference).
- The airfield artwork was generated for Fly-in. Font license: `assets/fonts/DEJAVU-LICENSE.txt`.

### Use of AI

Claude helped discuss algorithm choices (space-time A*, reservations and
time-expanded flow) and draft the README. ChatGPT helped review the refactor,
reproduce edge cases, run regression tests.
