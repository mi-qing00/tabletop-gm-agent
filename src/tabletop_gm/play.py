"""`python -m tabletop_gm.play`: play in the terminal (M3 plan, T17).

The work is in `pipeline/play.py`; this module is only the entry point,
so observing stays inside the pipeline (ADR 0040).
"""

import sys

from tabletop_gm.pipeline.play import main

if __name__ == "__main__":
    sys.exit(main())
