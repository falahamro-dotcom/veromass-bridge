"""No network, no credentials: LOCALAPPDATA points at a temp folder before
any Bridge module computes its paths from it."""
import os
import sys
import tempfile

os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="veromass-bridge-tests-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
