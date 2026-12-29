import os

from app.memory import share_one_reserve

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy: its sums are small, so more threads only get in the way
share_one_reserve()
