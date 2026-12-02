"""Plans every drone and turns the plan into the turn-by-turn output."""

from typing import NamedTuple

from draft import DroneNetwork, DronePosition, Zone
from pathfinder import DroneRoutePlanner
from reservations import ReservationTable


Movement = tuple[int, Zone, Zone | None]


class SimulationError(Exception):
    """The drones cannot be routed."""


class SimulationStatistics(NamedTuple):
    """Fleet arrival times, average throughput and summed travel cost."""

    turns: int
    moves_per_turn: float
    turns_per_drone: float
    total_cost: int


class Simulation:
    """Routes the drones one after the other.

    Each drone gets the fastest path left by the drones planned before
    it, so the final schedule never breaks a capacity rule.
    """

    def __init__(self, graph: DroneNetwork) -> None:
        """Store the network and prepare an empty list of drone routes."""
        self.graph = graph
        self.paths: list[list[DronePosition]] = []

    def run(self) -> None:
        """Plan and reserve each route in drone number order."""
        if not self.graph.end_is_reachable():
            raise SimulationError("end_hub cannot be reached from start_hub")
        reservations = ReservationTable()
        route_planner = DroneRoutePlanner(self.graph, reservations)
        self.paths = []
        last_arrival = 0
        for number in range(1, self.graph.nb_drones + 1):
            limit = last_arrival + route_planner.start_distance
            path = route_planner.find(limit)
            if path is None:
                raise SimulationError(f"no path found for drone D{number}")
            reservations.reserve(path)
            self.paths.append(path)
            last_arrival = max(last_arrival, len(path) - 1)

    @property
    def turns(self) -> int:
        """Return the last arrival turn, or zero before any routes are
        planned.
        """
        return max((len(path) - 1 for path in self.paths), default=0)

    def movements(self, turn: int) -> list[Movement]:
        """Every drone that moves during the given turn (starting at 1)."""
        result = []
        for number, path in enumerate(self.paths, start=1):
            if turn >= len(path) or path[turn].link is None:
                continue
            position = path[turn]
            origin = path[turn - 1].zone if position.flying else None
            result.append((number, position.zone, origin))
        return result

    def output_lines(self) -> list[str]:
        """One line per turn: 'D1-zone D2-origin-destination ...'."""
        lines = []
        for turn in range(1, self.turns + 1):
            moves = []
            for number, zone, origin in self.movements(turn):
                if origin is None:
                    moves.append(f"D{number}-{zone.name}")
                else:
                    moves.append(f"D{number}-{origin.name}-{zone.name}")
            lines.append(" ".join(moves))
        return lines

    def statistics(self) -> SimulationStatistics:
        """Count crossing turns and average arrival times across the fleet."""
        moves = 0
        cost = 0
        for path in self.paths:
            for position in path:
                if position.link is not None:
                    moves += 1
                    if not position.flying:
                        cost += position.zone.cost
        drone_count = len(self.paths)
        arrivals = sum(len(path) - 1 for path in self.paths)
        return SimulationStatistics(
            turns=self.turns,
            moves_per_turn=moves / self.turns if self.turns else 0.0,
            turns_per_drone=arrivals / drone_count if drone_count else 0.0,
            total_cost=cost)
