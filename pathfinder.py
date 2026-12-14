"""A* search over (zone, turn) states for a single drone."""

import heapq
from collections.abc import Iterator
from itertools import count

from network import Connection, DroneNetwork, DronePosition, Zone, ZoneType
from reservations import ReservationTable

State = tuple[Zone, int]
Move = tuple[Zone, int, Connection | None]


class DroneRoutePlanner:
    """Finds the fastest path that fits around already booked drones.

    The heuristic is the shortest travel time to the end zone when
    nobody else is on the map. It never overestimates, so the first time
    the end zone is popped from the queue its turn is the earliest
    possible. Among paths arriving at the same turn, the one leaving the
    start zone the latest wins, then the one crossing the most priority
    zones.
    """

    def __init__(self, graph: DroneNetwork,
                 reservations: ReservationTable) -> None:
        """Compute solo travel times and store the fleet reservations."""
        self.graph = graph
        self.reservations = reservations
        self._remaining_turns = self._distances_to_end()

    @property
    def end_is_reachable(self) -> bool:
        """Tell whether at least one valid path leads from start to end."""
        return self.graph.start in self._remaining_turns

    @property
    def start_distance(self) -> int:
        """Turns needed by a lone drone to go from start to end."""
        return self._remaining_turns[self.graph.start]

    def _distances_to_end(self) -> dict[Zone, int]:
        """Compute solo travel times by running Dijkstra backwards."""
        end = self.graph.end
        distance = {end: 0}
        order = count()
        queue = [(0, next(order), end)]
        while queue:
            travel_time, _, zone = heapq.heappop(queue)
            if travel_time > distance[zone]:
                continue
            candidate_time = travel_time + zone.cost
            for predecessor, _ in self.graph.neighbors(zone):
                known_time = distance.get(predecessor)
                if known_time is None or candidate_time < known_time:
                    distance[predecessor] = candidate_time
                    entry = (candidate_time, next(order), predecessor)
                    heapq.heappush(queue, entry)
        return distance

    def find(self, limit: int) -> list[DronePosition] | None:
        """Best path arriving no later than turn limit, or None."""
        start = self.graph.start
        if not self.end_is_reachable or self.start_distance > limit:
            return None

        scores = {(start, 0): (0, 0)}
        parent: dict[State, tuple[State, Connection | None]] = {}
        insertion_order = count()
        queue = [(self.start_distance, 0, next(insertion_order), start)]
        while queue:
            _, turn, _, zone = heapq.heappop(queue)
            current = (zone, turn)
            if zone is self.graph.end:
                return self._build_path(current, parent)

            start_wait, priority = scores[current]
            for target, arrival, link in self._moves(zone, turn, limit):
                estimated_finish = arrival + self._remaining_turns[target]
                if estimated_finish > limit:
                    continue
                state = (target, arrival)
                wait = link is None and zone is start
                closer = self._remaining_turns[target] < (
                    self._remaining_turns[zone])
                preferred = closer and target.zone_type is ZoneType.PRIORITY
                score = (start_wait + wait, priority + preferred)
                if state not in scores:
                    heapq.heappush(queue, (estimated_finish, arrival,
                                           next(insertion_order), target))
                elif score <= scores[state]:
                    continue
                scores[state] = score
                parent[state] = (current, link)
        return None

    def _moves(self, zone: Zone, turn: int, limit: int) -> Iterator[Move]:
        """Everything a drone can do from zone at the end of turn."""
        next_turn = turn + 1
        if next_turn > limit:
            return
        if self.reservations.zone_free(zone, next_turn):
            yield zone, next_turn, None
        for target, link in self.graph.neighbors(zone):
            arrival = turn + target.cost
            if arrival > limit or target not in self._remaining_turns:
                continue
            if not self.reservations.link_free(link, next_turn):
                continue
            if not self.reservations.zone_free(target, arrival):
                continue
            yield target, arrival, link

    def _build_path(
            self, goal: State,
            parent: dict[State, tuple[State, Connection | None]]
    ) -> list[DronePosition]:
        """Expand parent moves into one position for each elapsed turn."""
        steps: list[DronePosition] = []
        state = goal
        while state in parent:
            previous, link = parent[state]
            zone, turn = state
            steps.append(DronePosition(zone, link))
            if turn - previous[1] == 2:
                steps.append(DronePosition(zone, link, True))
            state = previous
        steps.append(DronePosition(self.graph.start))
        steps.reverse()
        return steps
