from robot.ur_controller import URController
from robot.gripper_controller import GripperController


ROBOT_IP = "192.168.X.X"  # Replace with actual UR IP


def main():
    robot = URController(ROBOT_IP)
    gripper = GripperController(robot)

    try:
        print(f"Connecting to UR at {ROBOT_IP}...")

        robot.connect()

        print("Connected.")
        print("TCP pose:", robot.get_tcp_pose())
        print("Joint positions:", robot.get_joint_positions())

    except ConnectionError as error:
        print(error)

    finally:
        if robot.connected:
            robot.disconnect()
            print("Disconnected.")


if __name__ == "__main__":
    main()