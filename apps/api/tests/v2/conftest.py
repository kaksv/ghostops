import os
import sys

os.environ.setdefault("GHOSTOPS_DATABASE_URL", "sqlite:////tmp/ghostops-test.db")
os.environ.setdefault("GHOSTOPS_AI_PROVIDER", "none")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
