"""Run unittest discovery once per Python version, sharing its modules across CPUs."""

import io
import os
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor


def run_module(suite):
    # Keep output together even if two modules report failures at the same time.
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    return result.testsRun, result.wasSuccessful(), log.getvalue()


def main():
    suites = unittest.defaultTestLoader.discover("tests", top_level_dir="tests")
    expected = suites.countTestCases()
    if not expected:
        sys.exit("No runner tests discovered")
    # Start larger modules first. Processes isolate patches, time zones and fake clocks.
    modules = sorted(suites, key=lambda suite: suite.countTestCases(), reverse=True)
    ran = 0
    passed = True
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        for count, ok, log in pool.map(run_module, modules):
            print(log, flush=True)
            ran += count
            passed &= ok
    print(f"Ran {ran} of {expected} discovered tests")
    return 0 if passed and ran == expected else 1


if __name__ == "__main__":
    sys.exit(main())
