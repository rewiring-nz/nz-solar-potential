"""Pruning keeps the newest N, protected versions and every milestone."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from publish_served import MILESTONE_EVERY, to_prune  # noqa: E402

assert MILESTONE_EVERY == 5
# v84..v91 with v88 live: keep v89-v91 (newest 3), v88 (live), v85 and v90 (milestones)
assert to_prune(range(84, 92), 3, {88}) == [84, 86, 87], to_prune(range(84, 92), 3, {88})
assert to_prune([80, 81, 90], 1) == [81]
assert to_prune([1, 2, 3], 0) == []
print("ok")
