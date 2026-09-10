class GripperController:
    """
    Interface for the OnRobot 2FG7 mounted directly on the UR robot.

    The gripper is controlled through the UR/OnRobot integration,
    rather than through a separate network connection.
    """

    MIN_FORCE_N = 20.0
    MAX_FORCE_N = 140.0

    def __init__(self, ur_controller):
        self.ur = ur_controller

    def open(self) -> None:
        """
        Open the gripper.
        """
        self._require_robot_connection()

        # OnRobot command will be implemented here.
        raise NotImplementedError

    def close(self) -> None:
        """
        Close the gripper.
        """
        self._require_robot_connection()

        # OnRobot command will be implemented here.
        raise NotImplementedError

    def grip(self, width_mm: float, force_n: float) -> None:
        """
        Grip an object using a target width and force.
        """
        self._require_robot_connection()
        self._validate_width(width_mm)
        self._validate_force(force_n)

        # OnRobot command will be implemented here.
        raise NotImplementedError

    def _require_robot_connection(self) -> None:
        if not self.ur.connected:
            raise RuntimeError(
                "UR robot must be connected before controlling the gripper."
            )

    @staticmethod
    def _validate_width(width_mm: float) -> None:
        if width_mm < 0:
            raise ValueError("Grip width cannot be negative.")

    @classmethod
    def _validate_force(cls, force_n: float) -> None:
        if not cls.MIN_FORCE_N <= force_n <= cls.MAX_FORCE_N:
            raise ValueError(
                f"2FG7 force must be between "
                f"{cls.MIN_FORCE_N} and {cls.MAX_FORCE_N} N."
            )