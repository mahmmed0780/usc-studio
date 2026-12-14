"""Run the complete offline test suite."""
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    folder=Path(__file__).resolve().parent/"usc_studio"/"scripts"
    for script in ["selftest.py", "test_benchmark.py", "test_refine.py", "test_catalog.py", "test_portable.py"]:
        subprocess.run([sys.executable,"-B",str(folder/script)],check=True)
