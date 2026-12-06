"""Command line interface: goldfish cards | static | sim | check | compare | serve.

    main.py      main(): the goldfish command
    parser.py    the arguments
    commands.py  one function per command
    loading.py   shared steps: settings, card data, decks and output files"""

from goldfish.cli.loading import apply_bar_args
from goldfish.cli.main import main
from goldfish.cli.parser import build_parser

__all__ = ["apply_bar_args", "build_parser", "main"]
