"""Entry point: loads a map, routes the drones and prints each turn."""

import argparse
import os
import sys
from pathlib import Path

from map_parser import MapParser, ParseError
from simulation import Simulation, SimulationError
from in_the_terminal import TerminalRenderer
from validator import ValidationError, ScheduleValidator


class Cli:
    """Command-line front end, from the options to the exit status."""

    def __init__(self, argv: list[str]) -> None:
        """Read the arguments given after the program name."""
        self.parser = self._make_parser()
        self.args = self.parser.parse_args(argv)

    @staticmethod
    def _make_parser() -> argparse.ArgumentParser:
        """Build the command-line parser for map and display options."""
        parser = argparse.ArgumentParser(
            description="Route a fleet of drones through a network of zones.")
        parser.add_argument("map_file", nargs="?",
                            help="path of the map to load")
        parser.add_argument(
            "--color", choices=("auto", "always", "never"), default="auto",
            help="color the zone names (auto: only when writing to a "
                 "terminal)")
        parser.add_argument(
            "--gui", action="store_true",
            help="open the graphical level selector")
        parser.add_argument(
            "--states", action="store_true",
            help="show where every drone is after each turn")
        return parser

    def run(self) -> int:
        """Run the program and return the process exit status."""
        if self.args.gui:
            return self._open_window()
        if not self.args.map_file:
            self.parser.error("provide a map file or use --gui")
        try:
            simulation = self.load_simulation(Path(self.args.map_file))
        except (ParseError, SimulationError) as err:
            print(f"Error: {err}", file=sys.stderr)
            return 1
        except ValidationError as err:
            print(f"Internal error, invalid schedule: {err}", file=sys.stderr)
            return 1
        except Exception as err:
            print(f"Unexpected error: {err!r}", file=sys.stderr)
            return 1

        self.print_schedule(simulation)
        return 0

    @staticmethod
    def load_simulation(path: Path) -> Simulation:
        """Plan and validate the selected map before displaying it."""
        simulation = Simulation(MapParser().parse_file(str(path)))
        simulation.run()
        ScheduleValidator(simulation.graph).check(simulation.output_lines())
        return simulation

    def print_schedule(self, simulation: Simulation) -> None:
        """Print the schedule using the requested terminal options."""
        renderer = TerminalRenderer(
            simulation, color=self._use_color(), states=self.args.states)
        try:
            print(renderer.render())
            sys.stdout.flush()
        except BrokenPipeError:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            return
        print(renderer.summary(), file=sys.stderr)

    def _use_color(self) -> bool:
        """Return whether the --color option enables colored output."""
        if self.args.color == "always":
            return True
        if self.args.color == "never" or "NO_COLOR" in os.environ:
            return False
        return sys.stdout.isatty()

    def _open_window(self) -> int:
        """Open the level selector and print each schedule when launched."""
        try:
            from level_menu import LevelMenu
        except ImportError:
            print("Error: install the viewer dependencies with 'make install'",
                  file=sys.stderr)
            return 1
        try:
            initial = Path(self.args.map_file) if self.args.map_file else None
            menu = LevelMenu(initial, self.load_simulation,
                             self.print_schedule)
            menu.run()
        except Exception as err:
            print(f"Error: {err}", file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(Cli(sys.argv[1:]).run())
