"""Use little memory, so that everything fits on a small device. Linux only. Elsewhere nothing happens."""
import ctypes
from contextlib import suppress


def share_one_reserve() -> None:
    """Every call runs in threads of its own. By default each thread keeps its own reserve of memory, which adds up."""
    with suppress(OSError, AttributeError):
        ctypes.CDLL("libc.so.6").mallopt(-8, 1)  # M_ARENA_MAX = 1


def give_back() -> None:
    """Return memory that is no longer used to the system."""
    with suppress(OSError, AttributeError):
        ctypes.CDLL("libc.so.6").malloc_trim(0)
