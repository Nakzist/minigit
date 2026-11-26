import os
import sys
import unittest
import datetime

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

def run_all_tests():
    loader = unittest.TestLoader()
    start_dir = os.path.dirname(__file__)
    suite = loader.discover(start_dir, pattern="test_*.py")

    log_path = os.path.join(start_dir, "test_run.log")
    
    stream = sys.stdout
    runner = unittest.TextTestRunner(stream=stream, verbosity=2)
    
    start_time = datetime.datetime.now()
    result = runner.run(suite)
    end_time = datetime.datetime.now()
    duration = (end_time - start_time).total_seconds()

    log_entry = (
        f"[{start_time.isoformat()}] "
        f"Ran: {result.testsRun}, "
        f"Errors: {len(result.errors)}, "
        f"Failures: {len(result.failures)}, "
        f"Skipped: {len(result.skipped)}, "
        f"Duration: {duration:.3f}s, "
        f"Success: {result.wasSuccessful()}\n"
    )

    with open(log_path, "a", encoding="utf-8") as f:
        f.write(log_entry)

    if not result.wasSuccessful():
        sys.exit(1)

if __name__ == "__main__":
    run_all_tests()

