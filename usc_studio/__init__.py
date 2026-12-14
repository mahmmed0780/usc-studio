"""Command entry point for the standalone USC distribution."""
import subprocess
import sys
from pathlib import Path


def main():
    script=Path(__file__).resolve().parent/"scripts"/"usc.py"
    return subprocess.call([sys.executable,"-B",str(script),*sys.argv[1:]])
