"""Developer CLI: `python -m app.devtools --help` (Epic 1 step 7, DL-15). Not imported by the app."""
import sys

from app.devtools.dev_cli import DevCli

sys.exit(DevCli().main(sys.argv[1:]))
