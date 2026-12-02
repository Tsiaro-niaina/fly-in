"""Remembers which zones and connections are taken at each turn."""

from draft import Connection, DronePosition, Zone


class ReservationTable:
    """Occupancy of zones and connections, turn by turn.

    A zone is counted for the drones standing in it at the end of a turn,
    so a drone leaving a zone frees its place for the same turn. A
    connection is counted for every drone crossing it during a turn, in
    either direction.
    """

    def __init__(self) -> None:
        """Start with empty occupancy counts for every zone and connection."""
        self._zones: dict[tuple[Zone, int], int] = {}
        self._links: dict[tuple[Connection, int], int] = {}

    def zone_free(self, zone: Zone, turn: int) -> bool:
        """Return whether the zone can hold one more drone at the end of
        turn.
        """
        return self._zones.get((zone, turn), 0) < zone.max_drones

    def link_free(self, link: Connection, turn: int) -> bool:
        """Return whether one more drone can cross this link during turn."""
        return self._links.get((link, turn), 0) < link.capacity

    def reserve(self, path: list[DronePosition]) -> None:
        """Book every turn of a path (index in the list = turn number)."""
        for turn, position in enumerate(path):
            if position.link is not None:
                link_at_turn = (position.link, turn)
                count = self._links.get(link_at_turn, 0)
                self._links[link_at_turn] = count + 1
            if not position.flying:
                zone_at_turn = (position.zone, turn)
                count = self._zones.get(zone_at_turn, 0)
                self._zones[zone_at_turn] = count + 1
