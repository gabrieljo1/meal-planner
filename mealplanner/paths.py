"""Where the planner keeps its runtime files (daily log, batch state, price
cache, fetched recipes). By default that's the project folder, the parent of
this package, which is where the .gitignore rules for them live. Set the
MEALPLANNER_DATA environment variable to keep them somewhere else."""
import os
from pathlib import Path

DATA_DIR = str(Path(os.environ.get("MEALPLANNER_DATA") or Path(__file__).resolve().parent.parent))
