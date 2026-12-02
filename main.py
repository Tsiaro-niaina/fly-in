"""Entry point: loads a map, routes the drones and prints each turn."""

import argparse
import os
import sys
from pathlib import Path

from map_parser import MapParser, ParseError
from simulation import Simulation, SimulationError
from in_the_terminal import TerminalRenderer
from validator import ValidationError, ScheduleValidator


def make_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for map and display options."""
    parser = argparse.ArgumentParser(
        description="Route a fleet of drones through a network of zones.")
    parser.add_argument("map_file", nargs="?", help="path of the map to load")
    parser.add_argument(
        "--color", choices=("auto", "always", "never"), default="auto",
        help="color the zone names (auto: only when writing to a terminal)")
    parser.add_argument(
        "--gui", action="store_true",
        help="open the graphical level selector")
    parser.add_argument(
        "--states", action="store_true",
        help="show where every drone is after each turn")
    return parser


def use_color(mode: str) -> bool:
    """Return whether the selected mode enables colored terminal output."""
    if mode == "always":
        return True
    if mode == "never" or "NO_COLOR" in os.environ:
        return False
    return sys.stdout.isatty()


def main(argv: list[str]) -> int:
    """Run the simulation using argv and return the process exit status."""
    parser = make_parser()
    args = parser.parse_args(argv[1:])
    if args.gui:
        return open_window(args)
    if not args.map_file:
        parser.error("provide a map file or use --gui")
    try:
        simulation = load_simulation(Path(args.map_file))
    except (ParseError, SimulationError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    except ValidationError as err:
        print(f"Internal error, invalid schedule: {err}", file=sys.stderr)
        return 1
    except Exception as err:
        print(f"Unexpected error: {err!r}", file=sys.stderr)
        return 1

    print_schedule(simulation, args)
    return 0


def load_simulation(path: Path) -> Simulation:
    """Plan and validate the selected map before displaying it."""
    simulation = Simulation(MapParser().parse_file(str(path)))
    simulation.run()
    ScheduleValidator(simulation.graph).check(simulation.output_lines())
    return simulation


def print_schedule(simulation: Simulation, args: argparse.Namespace) -> None:
    """Print the selected map using the requested terminal options."""
    renderer = TerminalRenderer(
        simulation, color=use_color(args.color), states=args.states)
    try:
        print(renderer.render())
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return
    print(renderer.summary(), file=sys.stderr)


def open_window(args: argparse.Namespace) -> int:
    """Open the level selector and print each schedule when launched."""
    try:
        from level_menu import LevelMenu
    except ImportError:
        print("Error: install the viewer dependencies with 'make install'",
              file=sys.stderr)
        return 1
    try:
        initial = Path(args.map_file) if args.map_file else None
        menu = LevelMenu(initial, load_simulation,
                         lambda sim: print_schedule(sim, args))
        menu.run()
    except Exception as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
