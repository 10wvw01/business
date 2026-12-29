import lab
from lab import compose, WORK, BASE

lab.PROJECT = "yunhe-qualification"
import bench, faults

if __name__ == "__main__":
    import sys, runpy

    for arg in sys.argv[1:]:
        if arg == "pack":
            lab.pack_image()
        elif arg == "test":
            lab.test()
        else:
            runpy.run_module(arg, run_name="__main__")
