# Fly-in

## Description

Fly-in routes a fleet of drones from a start zone to an end zone through a
network of zones, in as few simulation turns as possible. Zones have a type
(`normal`, `blocked`, `restricted`, `priority`), an optional color and a
capacity (`max_drones`). Connections have their own capacity
(`max_link_capacity`). Drones move simultaneously, so the program has to
spread them over several paths, make them wait when needed and never exceed a
capacity.

The program parses and validates the map, plans every drone with a time-aware
A*, checks its own schedule with an independent validator, prints one line per
turn in the subject format and shows the simulation in the terminal and,
optionally, in a Ursina 2D viewer. It is written in Python 3.10+,
object-oriented and type-hinted, with no graph library.

## Instructions

Requirements are Python 3.10+ (3.12 for the 2D viewer) and `make`.

```
make install                  # creates .venv/ and installs requirements.txt
make run MAP=maps/medium/03_priority_puzzle.txt ARGS="--states"
make in_window MAP=maps/hard/03_ultimate_challenge.txt
```

Or directly with `.venv/bin/python main.py <map_file> [options]`.

| Option | Effect |
|---|---|
| `--color auto\|always\|never` | `auto` (default) colors only in a terminal and never if `NO_COLOR` is set |
| `--states` | after each turn, show the drones in each zone and in flight |
| `--gui` | open the level selector and print each chosen schedule |

The turns go to **stdout** and the statistics to **stderr**, so a redirected
output has no color codes and follows the subject format exactly. The other
rules are `make debug` (pdb), `make test`, `make lint`, `make lint-strict`,
`make clean` and `make fclean`.

Comments start with `#`. Zone metadata is `zone`, `color` and `max_drones`,
connection metadata is `max_link_capacity`. The parser stops at the first
error with `line N: cause`. An unreadable file or an unreachable end zone
also gives a clear message and a non-zero exit code, and `main.py` catches
any unexpected exception, so there is never a raw traceback.

## Algorithm choices and implementation strategy

With a classic A*, every drone takes "the best path" and they block each other
on shared capacities (see `hard/02_capacity_hell`). The real problem is time:
a zone that is full at turn 5 may be free at turn 6. The planner is therefore
a cooperative A* with a reservation table.

- **Heuristic.** A reverse Dijkstra from the end zone gives each zone's solo
  travel time (2 for a restricted zone, 1 otherwise, blocked zones ignored).
  It is computed once and never overestimates, since congestion can only
  lengthen a trip. A start zone missing from its result means the end is
  unreachable.
- **Space-time search.** A state is `(zone, turn)`. A drone waits (`turn + 1`)
  or moves to a neighbour (`turn + 1`, or `turn + 2` for a restricted zone) if
  the `ReservationTable` has room on the connection at departure and in the
  zone on arrival.
- **One drone after the other.** Each drone takes the fastest path left by the
  previous ones, which are then booked. The schedule is conflict-free by
  construction, so nothing has to be repaired afterwards.
- **Tie-breaks.** On equal arrival turns, a drone prefers leaving the start
  the latest (waiting at the start blocks nobody, waiting in a limited zone
  does), then crossing the most priority zones. A priority zone only counts if
  the step gets closer to the end, so going back and forth earns nothing.
  States are ordered by estimated finish, then arrival turn, so the best score
  of a state is final when it is popped.
- **Termination.** A drone that waits for all the previous ones to be
  delivered can walk the shortest path alone. The search is bounded by
  `latest arrival so far + shortest distance`, and a path always exists.
- **Validation.** `ScheduleValidator` replays the printed lines using only the
  map and the subject rules, never the planner. A failing schedule is not
  printed.

The subject leaves a few points open, these are the choices made:

- **Zone capacity** is counted at the end of each turn, and a drone leaving a
  zone frees its place for that same turn.
- **Connection capacity** counts the crossings that start on the same turn, in
  either direction.
- **Restricted zones.** The drone leaves at turn `t`, is on the connection at
  the end of `t` (printed `D1-origin-destination`) and arrives at `t + 1`
  (printed `D1-destination`). It cannot wait on the connection.
- **Start and end** ignore `max_drones`.

**Complexity.** Let Z be the zones, C the connections, N the drones, H the
search deadline (latest booked arrival plus the shortest solo trip) and
S = Z(H+1) the states of one search. The Dijkstra runs once, in
O((Z+C) log Z), and is the only thing cached, since each path is computed once
and never recalculated. One drone costs O((Z+C)(H+1) + S log S) and the fleet
is N such searches. Memory is O(Z + C + S + N(H+1)). The heuristic prunes most
states whose estimated arrival exceeds the deadline.

**Limits.** Planning drone after drone is fast and always valid, but it does
not guarantee the minimum number of turns on every map: the first drones take
the best paths and the last ones adapt. On the provided maps it meets every
reference target. A flow on a time-expanded graph would be the next step if a
map required the true optimum.

## Visual representation

**Terminal.** Each zone name is colored with the `color` of the map (a table
maps common color words to ANSI codes, an unknown word stays uncolored), and a
drone flying to a restricted zone colors both ends of its connection. With
`--states`, each turn is followed by the occupancy of every non-empty zone
(`slow:2/2`) and the drones in flight, and a full zone is shown in red, so
bottlenecks are visible at a glance. The statistics (total turns, moves per
turn, average turns per drone, total path cost) are printed at the end.

**2D replay.** `make in_window` opens a level selector (Left/Right for the
difficulty, Up/Down for the map, Enter or mouse to launch, F11 for fullscreen,
Escape to quit). A map path given on the command line opens its difficulty
first, and external maps appear under Perso.

![Level selector](assets/home.jpg)

The replay draws the network over a pixel-art airfield. Landing pads take the
color of their zone, numbered drones follow exactly the terminal schedule,
active links are darker and thicker, and a drone entering a restricted zone is
drawn halfway along the link. Hovering a pad shows its zone type and capacity.
Space pauses, Left/Right step one turn (which shows why a drone waits), Up/Down
change the speed, the mouse wheel zooms, WASD or ZQSD pan, R restarts and the
Niveaux button returns to the selector.

![Replay of Priority Puzzle](assets/replay.jpg)

The airfield background was generated for Fly-in, and the license of the
bundled DejaVu Sans Mono Bold font is in `assets/fonts/DEJAVU-LICENSE.txt`.

## Example

Input (`maps/easy/02_simple_fork.txt`):

```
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

Output (4 turns, reference target 8), with the statistics on stderr:

```
D1-junction D2-junction
D1-path_a D2-path_b D3-junction D4-junction
D1-goal D2-goal D3-path_a D4-path_b
D3-goal D4-goal
```

```
Total turns: 4
Moves per turn: 3.00
Average turns per drone: 3.50
Total path cost: 12
```

An invalid map stops the program with the line and the cause:

```
$ python3 main.py bad_map.txt
Error: line 3: zone name 'a-b' contains a dash
```

Results on the provided maps:

| Map | Drones | Turns | Reference target |
|---|---|---|---|
| easy / linear path | 2 | 4 | 6 |
| easy / simple fork | 4 | 4 | 8 |
| easy / basic capacity | 4 | 4 | 6 |
| medium / dead end trap | 5 | 8 | 12 |
| medium / circular loop | 6 | 10 | 15 |
| medium / priority puzzle | 5 | 6 | 12 |
| hard / maze nightmare | 8 | 13 | 30 |
| hard / capacity hell | 12 | 16 | 35 |
| hard / ultimate challenge | 15 | 26 | 45 |
| challenger / impossible dream | 25 | 43 | record: 45 |

## Project structure

```
main.py             Cli: options, error handling, exit status
network.py          Zone, Connection, DroneNetwork, DronePosition
map_parser.py       MapParser and ParseError
reservations.py     ReservationTable (occupancy per turn)
pathfinder.py       DroneRoutePlanner: reverse Dijkstra and time-aware A*
simulation.py       Simulation: plans all drones, output lines, statistics
validator.py        ScheduleValidator: replays the output against the rules
in_the_terminal.py  TerminalRenderer: colored terminal view
in_the_window.py    UrsinaRenderer: 2D replay
level_menu.py       LevelMenu: level selection and replay navigation
theme.py            Theme: palette, labels, buttons and background
shaders.py          GLSL shaders of the 2D viewer
```

All the code lives in classes, and `main.py` only runs `Cli(argv).run()`. The
terminal and the 2D replay read the schedule through the same
`Simulation.turn_line` and `Simulation.positions`, so the two views cannot
drift apart.

## Resources

- P. Hart, N. Nilsson, B. Raphael, *A Formal Basis for the Heuristic
  Determination of Minimum Cost Paths* (1968), the original A*.
- E. W. Dijkstra, *A note on two problems in connexion with graphs* (1959).
- D. Silver, *Cooperative Pathfinding* (AIIDE 2005), the reservation table
  idea used here.
- Python documentation (`heapq`, `typing`, `argparse`, `enum`):
  https://docs.python.org/3/
- PEP 257, PEP 484 and PEP 668: https://peps.python.org/
- flake8, mypy, pytest and the Ursina API reference
  (https://www.ursinaengine.org/api_reference).
