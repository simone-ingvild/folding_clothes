# Launch files

Run from the repo root: `ros2 launch launch/<file>`

| File | Use | Adds to camera + UR driver + MoveIt + gripper |
|---|---|---|
| `launch_data_collection.py` | Record demos with SpaceMouse | `robot_teleop_ros` |
| `launch_data_collection_without_mouse.py` | Record demos without SpaceMouse | — |
| `launch.py` | Run VLA, no auto-stop (runs to `MAX_STEPS`) | `vla_wrapper`, `moveit_controller` |
| `launch_autostop.py` | Run VLA with auto-stop (unfold + whole fold) | as `launch.py` + LPAP node + `check_fold_done` + aligned depth |

Notes:
- `check_fold_done` only stops "fold the shirt right/left", and needs the LPAP node's measurements.
- Never run the VLA with `robot_teleop_ros`: it switches to `twist_controller`, so the arm can't follow the VLA.

## Quick fix: LPAP node dies (`No module named 'scipy'` / `'ultralytics'`)

`launch_autostop.py` runs LPAP with the system Python (`LPAP_PYTHON` at the top). Install its two missing packages once:

```bash
python3 -m pip install --user --break-system-packages scipy ultralytics
```

Check that pip did not upgrade torch, numpy or opencv (the VLA uses them too).
