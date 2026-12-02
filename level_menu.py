"""Choose a difficulty and launch successive maps in one Ursina window."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

import ursina as u

from in_the_window import (INK, PANEL, PAPER, UrsinaRenderer,
                           add_window_background, map_text, text_button)
from map_parser import ParseError
from simulation import Simulation, SimulationError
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
        self.viewer: UrsinaRenderer | None = None
        self.buttons: list[u.Button] = []

    def run(self) -> None:
        """Open the home screen and keep the same window for every level."""
        app = u.Ursina(title='Fly-in', size=(1152, 720),
                       fullscreen=True, development_mode=False)
        self.show()
        app.run()

    def show(self) -> None:
        """Release the previous scene and build the level selection screen."""
        u.scene.clear()
        self.viewer = None
        self.buttons = []
        ui = u.Entity(parent=u.camera.ui)
        add_window_background(ui)
        accent = u.color.hex(ACCENTS[self.group])
        u.Entity(parent=ui, model='quad', color=u.color.hex(PANEL),
                 scale=(.85, .50), y=-.07, z=1)
        u.Entity(parent=ui, model='quad', color=accent, y=.178,
                 scale=(.85, .006), z=.8)
        map_text(parent=ui, text='FLY-IN', origin=(0, 0), y=.276, scale=3.1,
                 color=u.color.hex(INK))
        map_text(parent=ui, text='Choisir un niveau', origin=(0, 0),
                 y=.142, scale=1.05, color=accent)
        tab_step = .162
        for i, (key, label) in enumerate(self.labels.items()):
            active = key == self.group
            tab_color = u.color.hex(ACCENTS[key])
            x = (i - (len(self.labels) - 1) / 2) * tab_step
            text_button(parent=ui, text=label, position=(x, .057, -.02),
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
            button = text_button(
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
        self.message = map_text(parent=ui, origin=(0, 0), position=(0, -.286),
                                scale=.70, color=u.color.hex('#f1b49e'))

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
