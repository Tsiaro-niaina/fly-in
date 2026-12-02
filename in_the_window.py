"""Replay fleet schedules on a side-view 2D map built with Ursina."""

import math
import time
from collections.abc import Callable
from pathlib import Path

import ursina as u
from panda3d.core import FontPool, SamplerState
from PIL import ImageColor
from ursina.shaders.text_shader import text_shader

from draft import Connection, DronePosition, Zone, ZoneType
from simulation import Simulation

ASSETS = Path(__file__).resolve().parent / 'assets'
MAP_BACKGROUND = ASSETS / 'map-background.png'
BOARD_WIDTH = 1.54
PANEL = '#203237'
INK = '#152526'
PAPER = '#f5f1df'
ROUTE = '#3f514d'
ACTIVE_ROUTE = '#f4cd72'
Point = tuple[float, float]

DRONE_SHADER = u.Shader(
    language=u.Shader.GLSL,
    vertex='''
        #version 130
        uniform mat4 p3d_ModelViewProjectionMatrix;
        in vec4 p3d_Vertex;
        in vec2 p3d_MultiTexCoord0;
        out vec2 uv;

        void main() {
            gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
            uv = p3d_MultiTexCoord0;
        }
    ''',
    fragment='''
        #version 130
        uniform sampler2D p3d_Texture0;
        in vec2 uv;
        out vec4 pixel;

        void main() {
            vec4 original = texture(p3d_Texture0, uv);
            float gray = dot(original.rgb, vec3(0.2126, 0.7152, 0.0722));
            vec3 muted = mix(vec3(gray), original.rgb, 0.72);
            pixel = vec4(mix(muted, vec3(0.80, 0.77, 0.62), 0.06),
                         original.a);
        }
    ''',
)


ROUTE_SHADER = u.Shader(
    language=u.Shader.GLSL,
    vertex=DRONE_SHADER.vertex,
    fragment='''
        #version 130
        uniform vec4 p3d_ColorScale;
        in vec2 uv;
        out vec4 pixel;

        void main() {
            float distanceToEdge = 0.25 - abs(uv.y - 0.5);
            float coverage = clamp(distanceToEdge / fwidth(uv.y) + 0.5,
                                   0.0, 1.0);
            pixel = vec4(p3d_ColorScale.rgb, p3d_ColorScale.a * coverage);
        }
    ''',
)


GLYPH_SHADER = u.Shader(
    language=u.Shader.GLSL,
    vertex=text_shader.vertex,
    fragment='''
        #version 140
        uniform sampler2D p3d_Texture0;
        in vec2 uvs;
        in vec4 vertex_color;
        out vec4 pixel;

        void main() {
            float coverage = texture(p3d_Texture0, uvs).a;
            pixel = vec4(vertex_color.rgb, vertex_color.a * coverage);
        }
    ''',
)


def map_text(**options: object) -> u.Text:
    """Render a label using the font's antialiased coverage."""
    return u.Text(shader=GLYPH_SHADER, **options)


def text_button(**options: object) -> u.Button:
    """Draw button captions with the same glyph rendering as other labels."""
    button = u.Button(**options)
    button.text_entity.shader = GLYPH_SHADER
    return button


def add_window_background(foreground: u.Entity) -> None:
    """Fill the viewport with the artwork and keep the foreground legible."""
    u.application.fonts_folder = ASSETS / 'fonts'
    u.Text.default_font = 'DejaVuSansMono-Bold.ttf'
    u.Text.default_resolution = 64
    font = FontPool.load_font(str(u.application.fonts_folder /
                                  u.Text.default_font))
    font.set_texture_margin(8)
    font.set_minfilter(SamplerState.FT_linear_mipmap_linear)
    GLYPH_SHADER.compile()
    u.window.color = u.color.hex('#295879')
    texture = u.Texture(MAP_BACKGROUND, filtering='bilinear')
    image_aspect = texture.width / texture.height
    background = u.Entity(parent=u.camera.ui, model='quad', z=5,
                          name='map-background', texture=texture)
    aspect = 0.0

    def resize() -> None:
        """Reframe both layers when the window changes aspect ratio."""
        nonlocal aspect
        new_aspect = u.window.aspect_ratio
        if new_aspect == aspect:
            return
        aspect = new_aspect
        u.camera.ui_lens.set_film_size(20 * aspect, 20)
        background.scale = (aspect, 1, 1)
        width = min(1.0, aspect / image_aspect)
        height = min(1.0, image_aspect / aspect)
        background.texture_scale = (width, height)
        background.texture_offset = ((1 - width) / 2, (1 - height) / 2)
        foreground.scale = min(1.0, aspect / BOARD_WIDTH)

    background.update = resize
    resize()


class UrsinaRenderer:
    """Draw the map and play back the validated drone schedule in 2D."""

    def __init__(self, simulation: Simulation,
                 home: Callable[[], None] | None = None) -> None:
        """Set up replay state and fit the graph inside the background."""
        self.home = home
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
        width = max(xs) - min(xs)
        height = max(ys) - min(ys)
        self.center = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        self.horizontal_step = min(.27, 1.19 / max(1, width))
        self.vertical_step = min(.24, .40 / max(1, height))
        self.drone_size = max(.032, min(.128, self.horizontal_step * .8,
                                        self.vertical_step * .78))
        self.platform_width = max(.029, min(.108, self.horizontal_step * .76))
        self.slots = self._compute_slots()
        self.drones: list[u.Entity] = []
        self.links: dict[Connection, u.Entity] = {}

    def location(self, zone: Zone) -> Point:
        """Project a zone's coordinates onto the side-view board."""
        return ((zone.x - self.center[0]) * self.horizontal_step,
                (zone.y - self.center[1]) * self.vertical_step - .045)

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
        add_window_background(self.board)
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
            number = map_text(parent=drone, text=str(index + 1),
                              origin=(0, 0), y=.42, z=-.1,
                              scale=.84 / self.drone_size,
                              color=u.color.hex(PAPER))
            number.create_background(padding=(.014, .004),
                                     color=u.color.hex(PANEL))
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
            label = map_text(parent=root, text=text, origin=(0, 0), y=-.031,
                             z=-.2, scale=.79, color=u.color.hex(PAPER))
            label.create_background(padding=(.014, .008),
                                    color=u.color.hex(PANEL))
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
            text_button(parent=self.board, text='Niveaux',
                        position=(-.545, .326, -4), scale=(.15, .045),
                        color=u.color.hex('#426a62'),
                        highlight_color=u.color.hex('#5a8777'),
                        text_color=u.color.hex(PAPER),
                        on_click=self.home)
        self.status = map_text(parent=self.board, origin=(0, 0), z=-4,
                               y=.326, scale=1.02, color=u.color.hex(PAPER))
        u.Entity(parent=self.board, model='quad', y=-.345, z=-3,
                 color=u.color.hex(PANEL), scale=(1.28, .048))
        map_text(parent=self.board, origin=(0, 0), z=-4,
                 text='ESPACE ǁ/▶   ← → Tour   ↑ ↓ Vitesse   '
                      'Molette ±   ZQSD/WASD Cadrer   R ↻',
                 y=-.345, scale=.81, color=u.color.hex(PAPER))
        self.zone_details = u.Entity(parent=self.board, y=.397, z=-4,
                                     enabled=False)
        u.Entity(parent=self.zone_details, model='quad', scale=(.96, .038),
                 color=u.color.hex('#36534e'))
        self.zone_details_text = map_text(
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
        elif key == 'escape':
            if self.home:
                self.home()
            else:
                u.application.quit()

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
            for number, path in enumerate(self.paths, start=1):
                position = path[min(turn, len(path) - 1)]
                link = position.link if position.flying else None
                groups.setdefault((position.zone, link), []).append(number)
            ranks = {}
            for members in groups.values():
                for rank, number in enumerate(members):
                    ranks[number] = (rank, len(members))
            slots.append(ranks)
        return slots
