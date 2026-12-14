"""Replay fleet schedules on a side-view 2D map built with Ursina."""

import math
import time
from collections.abc import Callable

import ursina as u
from PIL import ImageColor

from network import Connection, DronePosition, Zone, ZoneType
from shaders import DRONE_SHADER, ROUTE_SHADER
from simulation import Simulation
from theme import (ACTIVE_ROUTE, ASSETS, BOARD_WIDTH, INK, PANEL, PAPER,
                   ROUTE, Theme)

Point = tuple[float, float]


class UrsinaRenderer:
    """Draw the map and play back the validated drone schedule in 2D."""

    def __init__(self, simulation: Simulation,
                 home: Callable[[], None] | None = None) -> None:
        """Set up replay state and fit the graph inside the background."""
        self.home = home
        self.simulation = simulation
        self.graph = simulation.graph
        self.paths = simulation.paths
        self.total = simulation.turns
        self.turn = 0.0
        self.speed = 1.0
        self.playing = True
        self.zoom = 1.0
        self.pan = u.Vec2(0, 0)
        self.previous_time = 0.0
        self.aspect = 0.0
        self.crossing = -1
        self.active_links: set[Connection] = set()
        self.route_color = u.color.hex(ROUTE)
        self.active_route_color = u.color.hex(ACTIVE_ROUTE)

        xs = [zone.x for zone in self.graph.zones.values()]
        ys = [zone.y for zone in self.graph.zones.values()]
        self.min_x, self.min_y = min(xs), min(ys)
        self.width = max(xs) - self.min_x
        self.height = max(ys) - self.min_y
        self.board_width = 1.19 if self.width >= 5 else self.width * .27
        self.board_height = .40 if self.height >= 2 else self.height * .24
        x_step = .27 if self.width < 5 else (1 / self.width) * 1.19
        y_step = .24 if self.height < 2 else (1 / self.height) * .40
        self.drone_size = max(.032, min(.128, x_step * .8, y_step * .78))
        self.platform_width = max(.029, min(.108, x_step * .76))
        self.slots = self._compute_slots()
        self.drones: list[u.Entity] = []
        self.links: dict[Connection, u.Entity] = {}

    def location(self, zone: Zone) -> Point:
        """Project a zone's coordinates onto the side-view board."""
        x = (zone.x - self.min_x) / max(1, self.width)
        y = (zone.y - self.min_y) / max(1, self.height)
        return ((x - .5) * self.board_width,
                (y - .5) * self.board_height - .045)

    def point(self, number: int, path: list[DronePosition],
              turn: int) -> Point:
        """Locate a drone at a turn boundary, including restricted transit."""
        turn = min(turn, len(path) - 1)
        position = path[turn]
        x, y = self.location(position.zone)
        if position.flying:
            start_x, start_y = self.location(path[turn - 1].zone)
            x, y = (x + start_x) / 2, (y + start_y) / 2
        rank, count = self.slots[turn][number]
        if count > 1:
            radius = self.drone_size * .42 * math.sqrt((rank + .5) / count)
            x += math.cos(rank * 2.4) * radius
            y += math.sin(rank * 2.4) * radius
        return x, y + self.drone_size * .35

    def build_scene(self) -> None:
        """Create the backdrop, route lines, landing pads, sprites and HUD."""
        self.board = u.Entity(parent=u.camera.ui)
        Theme.background(self.board)
        self.map_layer = u.Entity(parent=self.board)
        self.content = u.Entity(parent=self.map_layer)
        for link in self.graph.connections:
            start_x, start_y = self.location(link.a)
            end_x, end_y = self.location(link.b)
            distance = math.hypot(end_x - start_x, end_y - start_y)
            angle = math.degrees(math.atan2(start_y - end_y, end_x - start_x))
            self.links[link] = u.Entity(
                parent=self.content, model='quad', shader=ROUTE_SHADER,
                color=self.route_color,
                position=((start_x + end_x) / 2, (start_y + end_y) / 2, 2),
                rotation_z=angle, scale=(max(distance, .001), .007))
        self._hud()
        for zone in self.graph.zones.values():
            self._platform(zone)

        sprites = [u.Texture(ASSETS / name, filtering='bilinear')
                   for name in ('drone1.png', 'drone2.png')]
        for index in range(len(self.paths)):
            drone = u.Entity(parent=self.content, model='quad',
                             texture=sprites[index % 2], shader=DRONE_SHADER,
                             scale=self.drone_size)
            Theme.text(parent=drone, text=str(index + 1),
                       origin=(0, 0), y=.42, z=-.1,
                       scale=.84 / self.drone_size,
                       color=u.color.hex(INK))
            self.drones.append(drone)
        controller = u.Entity()
        controller.input = self.input
        controller.update = self.update
        self._fit_board()
        self.previous_time = time.monotonic()
        self.draw()

    def _platform(self, zone: Zone) -> None:
        """Draw a platform, its zone label and an occupancy tooltip."""
        x, y = self.location(zone)
        root = u.Entity(parent=self.content, position=(x, y, 1))
        pad = u.Entity(parent=root, model='quad', collider='box',
                       scale=(self.platform_width, .023),
                       color=u.color.hex(INK))
        u.Entity(parent=root, model='quad', y=.002, z=-.12,
                 scale=(self.platform_width - .006, .014),
                 color=self._platform_color(zone))
        for offset in (-.31, .31):
            u.Entity(parent=root, model='quad', z=-.16,
                     x=offset * self.platform_width, y=-.006,
                     scale=(.004, .003), color=u.color.hex('#f5e3af'))
        tag = {ZoneType.BLOCKED: 'X', ZoneType.PRIORITY: '+',
               ZoneType.RESTRICTED: '2t'}.get(zone.zone_type, '')
        show_names = len(self.graph.zones) <= 12
        if show_names or tag:
            text = zone.name if show_names else tag
            if show_names and tag:
                text = f'{tag}  {zone.name}'
            Theme.text(parent=root, text=text, origin=(0, 0), y=-.031,
                       z=-.2, scale=.79, color=u.color.hex(INK))
        pad.on_mouse_enter = lambda: self._show_zone_details(zone)
        pad.on_mouse_exit = self.zone_details.disable

    def _show_zone_details(self, zone: Zone) -> None:
        """Show the hovered pad's name, type and capacity."""
        self.zone_details_text.text = (
            f'{zone.name}  |  {zone.zone_type.value}  |  '
            f'capacité {zone.max_drones}')
        self.zone_details.enable()

    def _platform_color(self, zone: Zone) -> u.Color:
        """Honor the map color and fall back to a color by zone type."""
        fallback = {ZoneType.RESTRICTED: '#b88378',
                    ZoneType.PRIORITY: '#bba064',
                    ZoneType.BLOCKED: '#81818b'}
        if zone.color:
            try:
                rgb = ImageColor.getrgb(zone.color)[:3]
            except ValueError:
                pass
            else:
                if all(channel < 25 for channel in rgb):
                    return u.color.rgb32(57, 57, 65)
                red, green, blue = rgb
                return u.color.rgb32(round(65 + .68 * red),
                                     round(66 + .68 * green),
                                     round(62 + .68 * blue))
        return u.color.hex(fallback.get(zone.zone_type, '#86a894'))

    def _hud(self) -> None:
        """Draw the replay status, navigation button and key hints."""
        u.Entity(parent=self.board, model='quad', y=.326, z=-3,
                 color=u.color.hex(PANEL), scale=(1.28, .072))
        if self.home:
            Theme.button(parent=self.board, text='Niveaux',
                         position=(-.545, .326, -4), scale=(.15, .045),
                         color=u.color.hex('#426a62'),
                         highlight_color=u.color.hex('#5a8777'),
                         text_color=u.color.hex(PAPER),
                         on_click=self.home)
        self.status = Theme.text(parent=self.board, origin=(0, 0), z=-4,
                                 y=.326, scale=1.02, color=u.color.hex(PAPER))
        u.Entity(parent=self.board, model='quad', y=-.345, z=-3,
                 color=u.color.hex(PANEL), scale=(1.28, .048))
        Theme.text(parent=self.board, origin=(0, 0), z=-4,
                   text='SPACE ǁ/▶   ← → Turn   ↑ ↓ Speed   '
                        'Scroll wheel ±  WASD Move cam   R ↻',
                   y=-.345, scale=.81, color=u.color.hex(PAPER))
        self.zone_details = u.Entity(parent=self.board, y=.397, z=-4,
                                     enabled=False)
        u.Entity(parent=self.zone_details, model='quad', scale=(.96, .038),
                 color=u.color.hex('#36534e'))
        self.zone_details_text = Theme.text(
            parent=self.zone_details, origin=(0, 0), z=-.1, scale=.81,
            color=u.color.hex(PAPER))

    def _fit_board(self) -> None:
        """Keep zoomed routes within the visible area of the board."""
        self.aspect = u.window.aspect_ratio
        scale = min(1.0, self.aspect / BOARD_WIDTH)
        half_width = .69 * scale / self.aspect
        self.map_layer.set_scissor(.5 - half_width, .5 + half_width,
                                   .5 - .322 * scale, .5 + .279 * scale)

    def _move_view(self, key: str) -> None:
        """Zoom or pan the map within the bounds of the drawing area."""
        if key in ('scroll up', 'scroll down'):
            factor = 1.2 if key == 'scroll up' else 1 / 1.2
            self.zoom = min(3.0, max(1.0, self.zoom * factor))
        else:
            shifts = {'a': (.085, 0), 'q': (.085, 0), 'd': (-.085, 0),
                      'w': (0, -.07), 'z': (0, -.07), 's': (0, .07)}
            self.pan += u.Vec2(*shifts[key])
        max_x = (self.zoom - 1) * .62
        max_y = (self.zoom - 1) * .24
        self.pan.x = min(max_x, max(-max_x, self.pan.x))
        self.pan.y = min(max_y, max(-max_y, self.pan.y))
        self.content.scale = self.zoom
        self.content.position = (*self.pan, 0)

    def input(self, key: str) -> None:
        """Handle playback, turn selection, camera movement and navigation."""
        if key == 'space':
            if self.turn >= self.total:
                self.turn = 0
            self.playing = not self.playing
        elif key == 'left arrow':
            self.playing = False
            self.turn = max(0, math.ceil(self.turn) - 1)
        elif key == 'right arrow':
            self.playing = False
            self.turn = min(self.total, math.floor(self.turn) + 1)
        elif key == 'r':
            self.turn = 0
            self.playing = True
        elif key in ('up arrow', 'down arrow'):
            factor = 2 if key == 'up arrow' else .5
            self.speed = min(8, max(.25, self.speed * factor))
        elif key in ('a', 'q', 'd', 'w', 'z', 's', 'scroll up', 'scroll down'):
            self._move_view(key)

    def update(self) -> None:
        """Advance the playback clock and render the resulting instant."""
        if self.aspect != u.window.aspect_ratio:
            self._fit_board()
        now = time.monotonic()
        if self.playing:
            elapsed = now - self.previous_time
            self.turn = min(self.total, self.turn + elapsed * self.speed)
            if self.turn >= self.total:
                self.playing = False
        self.previous_time = now
        self.draw()

    def draw(self) -> None:
        """Interpolate sprite positions and highlight occupied connections."""
        turn = int(self.turn)
        fraction = self.turn - turn
        crossing = math.ceil(self.turn)
        arrived = 0
        if crossing != self.crossing:
            self.crossing = crossing
            active: set[Connection] = set()
            for path in self.paths:
                if crossing < len(path):
                    connection = path[crossing].link
                    if connection is not None:
                        active.add(connection)
            for link in self.active_links.symmetric_difference(active):
                route = self.links[link]
                route.color = (self.active_route_color if link in active
                               else self.route_color)
                route.scale_y = .012 if link in active else .007
            self.active_links = active

        for number, path in enumerate(self.paths, start=1):
            drone = self.drones[number - 1]
            visible = self.turn < len(path) - 1
            if visible != drone.enabled:
                drone.enabled = visible
            if not visible:
                arrived += 1
                continue
            start = u.Vec2(*self.point(number, path, turn))
            end = u.Vec2(*self.point(number, path, turn + 1))
            position = start + (end - start) * fraction
            drone.position = (*position, 0)
        state = 'LECTURE' if self.playing else 'PAUSE'
        status = (f'{state}    TOUR {crossing}/{self.total}    '
                  f'ARRIVÉS {arrived}/{len(self.paths)}    {self.speed:g}×')
        if self.status.text != status:
            self.status.text = status

    def _compute_slots(self) -> list[dict[int, tuple[int, int]]]:
        """Group drones sharing a zone or a directed crossing at each turn."""
        slots = []
        for turn in range(self.total + 1):
            groups: dict[tuple[Zone, Connection | None], list[int]] = {}
            positions = self.simulation.positions(turn)
            for number, position in enumerate(positions, start=1):
                link = position.link if position.flying else None
                groups.setdefault((position.zone, link), []).append(number)
            ranks = {}
            for members in groups.values():
                for rank, number in enumerate(members):
                    ranks[number] = (rank, len(members))
            slots.append(ranks)
        return slots
