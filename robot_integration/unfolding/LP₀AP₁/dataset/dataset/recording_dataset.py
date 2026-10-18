#The code is this file is copied from https://huggingface.co/docs/lerobot/main/en/il_robots and changed to fit UR5e robot and the realsence camera. 
from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
from lerobot.cameras.opencv import OpenCVCameraConfig
from lerobot.utils.visualization_utils import init_visualization
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.common.control_utils import init_keyboard_listener
from lerobot.utils.utils import log_say
from lerobot.scripts.lerobot_record import make_default_processors, record_loop

ROBOT_IP = "192.168.1.101"
DATASET_ID = "favn/UR5E_FOLDING_SHIRT"

NUM_EPISODES = 5
FPS = 30
EPISODE_TIME_SEC = 60
RESET_TIME_SEC = 10
TASK_DESCRIPTION = "Fold a shirt"

def main():
    robot_config = SO101FollowerConfig(
        port="/dev/tty.usbmodem5AB90687491", #CHANGE port to robot
        id="ur5e",
        cameras={
            "top": OpenCVCameraConfig(index_or_path=1, width=640, height=480, fps=30)
        }
    )
    TARGET_HZ = 30
    TIME_PER_FRAME = 1.0 / TARGET_HZ

    # The features matches this dataset https://huggingface.co/datasets/lerobot/berkeley_autolab_ur5
    features = {
            "observation.images.image_with_depth": {
                "dtype": "video",
                "shape": [480, 640, 3],
                "names": ["height","width","channel"],
            },
            "observation.images.image": {
                "dtype": "video",
                "shape": [480, 640, 3],
                "names": ["height","width","channel"],

            },
            "observation.state": {
                "dtype": "float32",
                "shape": [8],
                "names": {"motors": [ "motor_0","motor_1","motor_2","motor_3","motor_4","motor_5", "motor_6", "motor_7"]}
            },
            "action": {"dtype": "float32",
                    "shape": [7],
                    "names": {"motors": ["motor_0","motor_1","motor_2","motor_3","motor_4","motor_5","motor_6"]}
                },
    }

        # Create the dataset
    dataset = LeRobotDataset.create(
        repo_id=DATASET_ID,
        fps=FPS,
        features=features,
        robot_type=robot.name,
        use_videos=True,
        image_writer_threads=4,
        )

    robot = SO101Follower(robot_config)
    # Initialize the keyboard listener and rerun visualization
    _, events = init_keyboard_listener()
    init_visualization("rerun", session_name="recording")
    robot.connect()
    episode_idx = 0

    # Create the required processors
    robot_action_processor, robot_observation_processor = make_default_processors()


    while episode_idx < NUM_EPISODES and not events["stop_recording"]:
        log_say(f"Recording episode {episode_idx + 1} of {NUM_EPISODES}")

        record_loop(
            robot=robot,
            events=events,
            fps=FPS,
            robot_action_processor=robot_action_processor,
            robot_observation_processor=robot_observation_processor,
            dataset=dataset,
            control_time_s=EPISODE_TIME_SEC,
            single_task=TASK_DESCRIPTION,
            display_data=True,
        )

        # Reset the environment if not stopping or re-recording
        if not events["stop_recording"] and (episode_idx < NUM_EPISODES - 1 or events["rerecord_episode"]):
            log_say("Reset the environment")
            record_loop(
                robot=robot,
                events=events,
                fps=FPS,
                robot_action_processor=robot_action_processor,
                robot_observation_processor=robot_observation_processor,
                control_time_s=RESET_TIME_SEC,
                single_task=TASK_DESCRIPTION,
                display_data=True,
            )

        if events["rerecord_episode"]:
            log_say("Re-recording episode")
            events["rerecord_episode"] = False
            events["exit_early"] = False
            dataset.clear_episode_buffer()
            continue

        dataset.save_episode()
        episode_idx += 1

    # finalize dataset
    log_say("Finalizing dataset...")
    dataset.finalize()
    # Clean up
    log_say("Stop recording")
    robot.disconnect()
    # dataset.push_to_hub()


if __name__ == "__main__":
    main()