"""Replays an output against the rules of the subject, from scratch."""

import re

from network import Connection, DroneNetwork, Zone

MOVE = re.compile(r"D([0-9]+)-(.+)")


class ValidationError(Exception):
    """The output breaks a rule of the simulation."""


class ScheduleValidator:
    """Does not use the planner: it only reads the lines it is given."""

    def __init__(self, graph: DroneNetwork) -> None:
        """Index the map connections for independent movement checks."""
        self.graph = graph
        self._links = {link.key: link for link in graph.connections}

    def check(self, lines: list[str]) -> None:
        """Replay all turns and require every drone to reach the end."""
        drone_count = self.graph.nb_drones
        drone_zones: dict[int, Zone] = {
            number: self.graph.start for number in range(1, drone_count + 1)
        }
        flying: dict[int, Zone] = {}
        delivered: set[int] = set()

        for turn, line in enumerate(lines, start=1):
            tokens = line.split()
            if not tokens:
                raise ValidationError(f"turn {turn}: no movement")
            moved: set[int] = set()
            crossings: dict[Connection, int] = {}
            arriving = set(flying)
            for token in tokens:
                number, rest = self._read(token, turn)
                if number in moved:
                    raise ValidationError(
                        f"turn {turn}: D{number} moves twice")
                if number in delivered:
                    raise ValidationError(
                        f"turn {turn}: D{number} is already delivered")
                moved.add(number)
                if number in flying:
                    target = flying.pop(number)
                    if rest != target.name:
                        raise ValidationError(
                            f"turn {turn}: D{number} must arrive at "
                            f"{target.name}")
                    drone_zones[number] = target
                else:
                    link = self._step(number, rest, drone_zones, flying, turn)
                    crossings[link] = crossings.get(link, 0) + 1
                if drone_zones.get(number) is self.graph.end:
                    delivered.add(number)
                    del drone_zones[number]

            if not arriving <= moved:
                late = min(arriving - moved)
                raise ValidationError(
                    f"turn {turn}: D{late} cannot wait on a connection")
            self._check_capacities(drone_zones, crossings, turn)

        if len(delivered) != drone_count:
            raise ValidationError(
                f"only {len(delivered)} of {drone_count} drones were delivered"
            )

    def _read(self, token: str, turn: int) -> tuple[int, str]:
        """Extract the drone number and destination from a movement token."""
        match = MOVE.fullmatch(token)
        if match is None:
            raise ValidationError(f"turn {turn}: bad move '{token}'")
        try:
            number = int(match.group(1))
        except ValueError as err:
            raise ValidationError(f"turn {turn}: invalid drone ID") from err
        if not 1 <= number <= self.graph.nb_drones:
            raise ValidationError(f"turn {turn}: unknown drone in '{token}'")
        return number, match.group(2)

    def _step(self, number: int, rest: str, drone_zones: dict[int, Zone],
              flying: dict[int, Zone],
              turn: int) -> Connection:
        """Apply a move of a drone standing in a zone, return the link."""
        origin = drone_zones[number]
        names = rest.split("-")
        if len(names) == 1:
            target = self._zone(names[0], turn)
            link = self._link(origin, target, turn)
            if target.cost != 1:
                raise ValidationError(
                    f"turn {turn}: {target.name} takes 2 turns to enter")
            drone_zones[number] = target
            return link
        if len(names) != 2 or names[0] != origin.name:
            raise ValidationError(
                f"turn {turn}: D{number} cannot take '{rest}' "
                f"from {origin.name}")
        target = self._zone(names[1], turn)
        link = self._link(origin, target, turn)
        if target.cost != 2:
            raise ValidationError(
                f"turn {turn}: {target.name} is not a restricted zone")
        flying[number] = target
        del drone_zones[number]
        return link

    def _zone(self, name: str, turn: int) -> Zone:
        """Find a traversable zone or raise ValidationError for this turn."""
        zone = self.graph.zones.get(name)
        if zone is None:
            raise ValidationError(f"turn {turn}: unknown zone '{name}'")
        if zone.is_blocked:
            raise ValidationError(f"turn {turn}: {name} is blocked")
        return zone

    def _link(self, a: Zone, b: Zone, turn: int) -> Connection:
        """Look up the undirected connection joining the two zones."""
        link = self._links.get(frozenset((a.name, b.name)))
        if link is None:
            raise ValidationError(
                f"turn {turn}: {a.name} and {b.name} are not connected")
        return link

    def _check_capacities(self, drone_zones: dict[int, Zone],
                          crossings: dict[Connection, int],
                          turn: int) -> None:
        """Check zone occupancy and crossings started in both directions."""
        count: dict[Zone, int] = {}
        for zone in drone_zones.values():
            count[zone] = count.get(zone, 0) + 1
        for zone, drones in count.items():
            if zone is self.graph.start or zone is self.graph.end:
                continue
            if drones > zone.max_drones:
                raise ValidationError(
                    f"turn {turn}: {zone.name} holds {drones} drones "
                    f"(max {zone.max_drones})")
        for link, drones in crossings.items():
            if drones > link.capacity:
                raise ValidationError(
                    f"turn {turn}: {link.a.name}-{link.b.name} carries "
                    f"{drones} drones (max {link.capacity})")
