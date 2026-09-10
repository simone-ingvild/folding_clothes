from robot.ur_controller import URController
from robot.gripper_controller import GripperController


ROBOT_IP = "192.168.X.X"  # Replace with actual UR IP later


def main():
    robot = URController(ROBOT_IP)
    gripper = GripperController(robot)

    print("Robot integration initialized.")
    print(f"Configured UR IP: {robot.robot_ip}")


if __name__ == "__main__":
    main()