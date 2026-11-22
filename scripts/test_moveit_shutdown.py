
import os
import sys
from pathlib import Path

from moveit.planning import MoveItPy
from moveit_configs_utils import MoveItConfigsBuilder


def main():
    try:
        config = (
            MoveItConfigsBuilder(
                robot_name="ur",
                package_name="ur_moveit_config",
            )
            .robot_description_semantic(
                Path("srdf") / "ur.srdf.xacro",
                {"name": "ur5e"},
            )
            .planning_pipelines(
                pipelines=["ompl"],
                default_planning_pipeline="ompl",
            )
            .to_moveit_configs()
        )

        parameters = config.to_dict()
        parameters["planning_pipelines.pipeline_names"] = ["ompl"]

        moveit = MoveItPy(
            node_name="moveit_shutdown_test",
            config_dict=parameters,
        )

        print("MoveItPy initialized successfully.", flush=True)

        planning_component = moveit.get_planning_component(
            "ur_manipulator"
        )

        print("Planning component initialized.", flush=True)

        print("\nMoveItPy initialization test PASSED.", flush=True)

        # Intentionally skip C++ destructor execution.
        # This is a temporary diagnostic workaround.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)

    except BaseException as exc:
        print(f"TEST FAILED: {exc}", flush=True)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == "__main__":
    main()
