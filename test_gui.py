"""Check 2D replay coordinates, controls and scene rendering."""

from pathlib import Path

import pytest
import ursina as u
from panda3d.core import loadPrcFileData

from in_the_window import UrsinaRenderer
from map_parser import MapParser
from simulation import Simulation


@pytest.fixture(scope='module')
def app() -> u.Ursina:
    """Create a real offscreen graphics buffer for replay tests."""
    loadPrcFileData('', 'load-display p3headlessgl\naudio-library-name null')
    return u.Ursina(window_type='offscreen', development_mode=False,
                    fullscreen=False, size=(800, 500))


@pytest.mark.parametrize('path', sorted(Path('maps').rglob('*.txt')))
def test_replay(path: Path, app: u.Ursina) -> None:
    """Render the start, midpoint and delivery state of each map."""
    simulation = Simulation(MapParser().parse_file(str(path)))
    simulation.run()
    viewer = UrsinaRenderer(simulation)
    viewer.build_scene()
    assert viewer.drones[0].texture.path.name == 'drone1.png'
    if len(viewer.drones) > 1:
        assert viewer.drones[1].texture.path.name == 'drone2.png'
        viewer.input('scroll up')
        assert viewer.zoom > 1
        viewer.input('a')
        assert viewer.pan.x > 0
    for turn in (0.0, simulation.turns / 2, float(simulation.turns)):
        viewer.turn = turn
        viewer.draw()
        app.graphicsEngine.renderFrame()
        assert sum(d.enabled for d in viewer.drones) == sum(
            turn < len(route) - 1 for route in simulation.paths)
    viewer.input('left arrow')
    assert viewer.turn == simulation.turns - 1
    assert not viewer.playing
    viewer.input('r')
    assert viewer.playing and viewer.turn == 0
    u.scene.clear()


def test_restricted_transit() -> None:
    """Place a drone halfway along a two-turn connection after takeoff."""
    graph = MapParser().parse_text(
        'nb_drones: 1\nstart_hub: s 0 0\n'
        'end_hub: e 2 0 [zone=restricted]\nconnection: s-e')
    simulation = Simulation(graph)
    simulation.run()
    viewer = UrsinaRenderer(simulation)
    path = simulation.paths[0]
    x, y = viewer.point(1, path, 1)
    assert x == pytest.approx(
        (viewer.location(graph.start)[0] + viewer.location(graph.end)[0]) / 2)
    assert y == pytest.approx(viewer.point(1, path, 0)[1])


def test_level_selection_and_return(app: u.Ursina, tmp_path: Path) -> None:
    """Launch two levels and recover from an unavailable custom map."""
    from level_menu import LevelMenu
    from main import load_simulation

    schedules: list[Simulation] = []
    menu = LevelMenu(tmp_path / 'missing.txt', load_simulation,
                     schedules.append)
    menu.show()
    menu.buttons[0].on_click()
    assert menu.message.text and not schedules
    menu.choose_group('hard')
    assert len(menu.buttons) == 3
    menu.buttons[0].on_click()
    assert schedules[-1].graph.nb_drones == 8
    assert menu.viewer is not None
    menu.viewer.input('escape')
    assert menu.viewer is None and len(menu.buttons) == 3
    menu.choose_group('challenger')
    menu.buttons[0].on_click()
    assert schedules[-1].turns == 43
    app.graphicsEngine.renderFrame()
    u.scene.clear()


def test_background_fills_resized_viewport(app: u.Ursina) -> None:
    """Keep the background full size in the menu and after launching a map."""
    from level_menu import LevelMenu
    from main import load_simulation

    menu = LevelMenu(None, load_simulation, lambda sim: None)
    width, height = app.win.get_size()
    try:
        menu.show()
        for size in ((620, 500), (960, 500)):
            app.win.set_size(*size)
            background, = (entity for entity in u.scene.entities
                           if entity.name == 'map-background')
            background.update()
            aspect = size[0] / size[1]
            assert background.scale_x == pytest.approx(aspect)
            assert background.scale_y == pytest.approx(1)
            image_aspect = background.texture.width / background.texture.height
            assert background.texture_scale.x == pytest.approx(
                min(1, aspect / image_aspect))
            assert background.texture_scale.y == pytest.approx(
                min(1, image_aspect / aspect))
            assert u.camera.ui_lens.get_film_size().x == pytest.approx(
                20 * aspect)
            app.graphicsEngine.renderFrame()
            if menu.viewer is None:
                menu.buttons[0].on_click()
    finally:
        u.scene.clear()
        app.win.set_size(width, height)
    assert menu.viewer is not None
