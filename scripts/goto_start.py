"""Move the robot to a recorded start pose via MoveIt (same path as moveit_test.py),
then open the live onion-skin view (live_align.py) to place the shirt.
Usage: python3 scripts/goto_start.py [name] [-y] [--no-align]
  (default name: start, -y skips the prompt, --no-align only moves)"""
import json, os, sys
from pathlib import Path
import rclpy
from robot_integration.robot.ur_controller_moveit import URMoveItController

HERE = Path(__file__).parent

args = [a for a in sys.argv[1:] if not a.startswith('-')]
name = args[0] if args else 'start'
q = json.loads((HERE / 'start_poses.json').read_text())[name]
if '-y' not in sys.argv:
    input(f"Move to '{name}' {[round(v, 3) for v in q]}? Enter = go, Ctrl+C = abort ")
rclpy.init()
ok = URMoveItController().move_joints(q)
print('Done.' if ok else 'Move FAILED.', flush=True)
if not ok:
    os._exit(1)  # skip teardown: MoveItPy's destructor segfaults
if '--no-align' in sys.argv:
    os._exit(0)
# Replace this process with the live view (also skips the MoveItPy teardown).
os.execv(sys.executable, [sys.executable, str(HERE / 'live_align.py'), name])
