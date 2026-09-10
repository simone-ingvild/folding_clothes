import rtde_receive


class URController:
    """
    Read-only interface for communication with a Universal Robots manipulator.

    TCP pose convention:
        [x, y, z, rx, ry, rz]

    Position:
        x, y, z in metres

    Orientation:
        rx, ry, rz as a rotation vector in radians
    """

    def __init__(self, robot_ip: str):
        self.robot_ip = robot_ip
        self.receive_interface = None
        self.connected = False

    def connect(self) -> None:
        """Establish a read-only RTDE connection to the UR."""
        if self.connected:
            return

        try:
            self.receive_interface = rtde_receive.RTDEReceiveInterface(
                self.robot_ip
            )
            self.connected = True

        except Exception as exc:
            self.receive_interface = None
            self.connected = False

            raise ConnectionError(
                f"Could not connect to UR robot at {self.robot_ip}"
            ) from exc

    def disconnect(self) -> None:
        """Close the RTDE connection."""
        if self.receive_interface is not None:
            self.receive_interface.disconnect()

        self.receive_interface = None
        self.connected = False

    def get_tcp_pose(self) -> list[float]:
        """
        Return current TCP pose:
        [x, y, z, rx, ry, rz]
        """
        self._require_connection()
        return self.receive_interface.getActualTCPPose()

    def get_joint_positions(self) -> list[float]:
        """Return the six current joint positions in radians."""
        self._require_connection()
        return self.receive_interface.getActualQ()

    def _require_connection(self) -> None:
        if not self.connected or self.receive_interface is None:
            raise RuntimeError("Robot is not connected.")