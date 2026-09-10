from typing import Optional


class URController:
    """
    Interface for communication with a Universal Robots manipulator.

    Pose convention:
        [x, y, z, rx, ry, rz]

    Position:
        x, y, z in metres

    Orientation:
        rx, ry, rz as a rotation vector in radians
    """

    def __init__(self, robot_ip: str):
        self.robot_ip = robot_ip

        self.receive_interface: Optional[object] = None
        self.control_interface: Optional[object] = None

        self.connected = False

    def connect(self) -> None:
        """
        Establish communication with the UR controller.

        RTDE interfaces will be initialized here once the
        physical robot connection is available.
        """
        raise NotImplementedError(
            "Robot connection has not been configured yet."
        )

    def disconnect(self) -> None:
        """
        Close communication with the robot.
        """
        self.receive_interface = None
        self.control_interface = None
        self.connected = False

    def get_tcp_pose(self) -> list[float]:
        """
        Return the current TCP pose:

            [x, y, z, rx, ry, rz]
        """
        self._require_connection()

        raise NotImplementedError

    def get_joint_positions(self) -> list[float]:
        """
        Return the current six joint positions in radians.
        """
        self._require_connection()

        raise NotImplementedError

    def move_tcp(
        self,
        pose: list[float],
        speed: float = 0.05,
        acceleration: float = 0.1,
    ) -> None:
        """
        Move the TCP to an absolute Cartesian pose.

        Motion is intentionally disabled until tested
        on the physical robot.
        """
        self._validate_pose(pose)
        self._require_connection()

        raise NotImplementedError

    def stop(self) -> None:
        """
        Stop commanded robot motion.
        """
        self._require_connection()

        raise NotImplementedError

    def _require_connection(self) -> None:
        if not self.connected:
            raise RuntimeError("Robot is not connected.")

    @staticmethod
    def _validate_pose(pose: list[float]) -> None:
        if len(pose) != 6:
            raise ValueError(
                "UR pose must contain [x, y, z, rx, ry, rz]."
            )