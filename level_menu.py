"""Choose a difficulty and launch successive maps in one Ursina window."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import ursina as u
from panda3d.core import WindowProperties

from in_the_window import UrsinaRenderer
from map_parser import ParseError
from simulation import Simulation, SimulationError
from theme import INK, PANEL, PAPER, Theme
from validator import ValidationError

MAPS = Path(__file__).resolve().parent / 'maps'
DIFFICULTIES = {'easy': 'Easy', 'medium': 'Medium', 'hard': 'Hard',
                'challenger': 'Challenger'}
ACCENTS = {'easy': '#a8c593', 'medium': '#8dbbc4', 'hard': '#e6bd79',
           'challenger': '#d89b8c', 'custom': '#b7a9ce'}


class LevelMenu:
    """Manage the active difficulty, level buttons and replay lifecycle."""

    def __init__(self, initial: Path | None,
                 load: Callable[[Path], Simulation],
                 report: Callable[[Simulation], None]) -> None:
        """Discover bundled maps and include a custom command-line map."""
        self.load = load
        self.report = report
        self.levels = {key: sorted((MAPS / key).glob('*.txt'))
                       for key in DIFFICULTIES}
        self.labels = DIFFICULTIES.copy()
        self.group = 'easy'
        self.selected = initial.resolve() if initial else None
        if self.selected:
            for key, paths in self.levels.items():
                if self.selected in paths:
                    self.group = key
                    break
            else:
                self.group = 'custom'
                self.labels['custom'] = 'Perso'
                self.levels['custom'] = [self.selected]
        self.focus = 0
        self.viewer: UrsinaRenderer | None = None
        self.buttons: list[u.Button] = []
        self.marker: u.Text
        self.message: u.Text

    def run(self) -> None:
        """Open the home screen and keep the same window for every level."""
        u.application.print_info = False
        app = u.Ursina(title='Fly-in', borderless=False,
                       size=(1152, 720), fullscreen=False,
                       development_mode=False, editor_ui_enabled=False)
        controls = u.Entity(eternal=True)
        controls.input = self.input
        self.set_fullscreen(True)
        self.show()
        app.run()

    def set_fullscreen(self, enabled: bool) -> None:
        """Request native fullscreen or a decorated game window."""
        app = u.application.base
        properties = WindowProperties()
        properties.set_fullscreen(enabled)
        properties.set_undecorated(enabled)
        if enabled:
            properties.set_size(app.pipe.get_display_width(),
                                app.pipe.get_display_height())
        else:
            properties.set_size(1152, 720)
        app.win.request_properties(properties)

    def input(self, key: str) -> None:
        """Handle window shortcuts and keyboard level selection."""
        if key == 'escape':
            u.application.quit()
            return
        if key == 'f11':
            window = u.application.base.win
            self.set_fullscreen(not window.get_properties().get_fullscreen())
            return
        if self.viewer is not None:
            return
        if key in ('left arrow', 'right arrow'):
            groups = list(self.labels)
            step = 1 if key == 'right arrow' else -1
            self.choose_group(groups[(groups.index(self.group) + step)
                                     % len(groups)])
        elif self.buttons and key in ('up arrow', 'down arrow'):
            step = 1 if key == 'down arrow' else -1
            self.focus = (self.focus + step) % len(self.buttons)
            self.marker.y = self.buttons[self.focus].y
        elif self.buttons and key == 'enter':
            self.buttons[self.focus].on_click()

    def show(self) -> None:
        """Release the previous scene and build the level selection screen."""
        u.scene.clear()
        self.viewer = None
        self.buttons = []
        ui = u.Entity(parent=u.camera.ui)
        Theme.background(ui)
        accent = u.color.hex(ACCENTS[self.group])
        u.Entity(parent=ui, model='quad', color=u.color.hex(PANEL),
                 scale=(.85, .50), y=-.07, z=1)
        u.Entity(parent=ui, model='quad', color=accent, y=.178,
                 scale=(.85, .006), z=.8)
        Theme.text(parent=ui, text='FLY-IN', origin=(0, 0), y=.276, scale=3.1,
                   color=u.color.hex(INK))
        Theme.text(parent=ui, text='Choisir un niveau', origin=(0, 0),
                   y=.142, scale=1.05, color=accent)
        tab_step = .162
        for i, (key, label) in enumerate(self.labels.items()):
            active = key == self.group
            tab_color = u.color.hex(ACCENTS[key])
            x = (i - (len(self.labels) - 1) / 2) * tab_step
            Theme.button(parent=ui, text=label, position=(x, .057, -.02),
                         scale=(.152, .052), text_size=.73,
                         color=tab_color if active else u.color.hex('#344950'),
                         text_color=u.color.hex(INK) if active else tab_color,
                         highlight_color=(tab_color if active
                                          else u.color.hex('#435d65')),
                         on_click=partial(self.choose_group, key))
        for i, path in enumerate(self.levels[self.group]):
            title = path.stem
            prefix, _, name = title.partition('_')
            if prefix.isdigit():
                title = name
            y = -.038 - i * .085
            button = Theme.button(
                parent=ui, text=title.replace('_', ' ').title(),
                position=(0, y, -.02), scale=(.77, .064), text_size=.94,
                color=u.color.hex('#4b6861' if path == self.selected
                                  else '#344d54'),
                text_color=u.color.hex(PAPER),
                highlight_color=u.color.hex('#49656b'),
                on_click=partial(self.play, path))
            u.Entity(parent=ui, model='quad', position=(-.373, y, -.03),
                     scale=(.009, .041), color=accent)
            self.buttons.append(button)
        paths = self.levels[self.group]
        self.focus = 0
        if self.selected is not None and self.selected in paths:
            self.focus = paths.index(self.selected)
        self.marker = Theme.text(parent=ui, text='▶', origin=(0, 0), x=-.35,
                                 z=-.05, scale=.75, color=accent,
                                 enabled=bool(paths))
        if paths:
            self.marker.y = self.buttons[self.focus].y
        self.message = Theme.text(
            parent=ui, origin=(0, 0), position=(0, -.286), scale=.70,
            color=u.color.hex('#f1b49e'))

    def choose_group(self, key: str) -> None:
        """Show the maps available in the selected difficulty."""
        self.group = key
        self.show()

    def play(self, path: Path) -> None:
        """Validate the map, then replace the menu with its replay."""
        try:
            simulation = self.load(path)
        except (ParseError, SimulationError, ValidationError) as error:
            self.message.text = str(error)
            return
        self.selected = path
        self.report(simulation)
        u.scene.clear()
        self.buttons.clear()
        self.viewer = UrsinaRenderer(simulation, home=self.show)
        self.viewer.build_scene()
