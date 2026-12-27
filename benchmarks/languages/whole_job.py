"""A saved look back from start to end with another lookup: whole_job.py FOLDER scipy|plain|numba|rust [SOLVES].

FOLDER holds job.json and model.py, such as stories/NAME/simulation. Nothing in it is changed; the result goes to work/.
"""

import json
import os
import sys
import time

import lookups
from problem import WORK, backward

folder, way = sys.argv[1], sys.argv[2]
with open(os.path.join(folder, "job.json")) as handle:
    job = json.load(handle)
if len(sys.argv) > 3:
    job["solves"] = int(sys.argv[3])
start = time.perf_counter()
backward.Life.look = getattr(lookups, way)
result = backward.run(job, folder)
print(f"{way}: {time.perf_counter() - start:.1f} s, solves {job['solves']}")
with open(os.path.join(WORK, f"whole-{way}.json"), "w") as handle:
    json.dump(result, handle)
