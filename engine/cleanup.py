"""Gives memory back after each file, so file number 500 starts like file number 1."""
import ctypes
import gc

from engine import downloader


def after_file(folder):
    """Forgets the resume notes of a finished file and returns free memory to the system."""
    downloader.forget(folder)
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass  # not glibc
