
"""Plain (non-ROS) SpaceMouse reader used by robot_teleop.py."""

from __future__ import annotations

import time

import numpy as np
import pyspacemouse


class SpaceMouseReader:
    """
    poll() -> (motion[6] in [-1,1], [button0, button1])

    Output:
        motion[0] = TCP X translation
        motion[1] = TCP Y translation
        motion[2] = TCP Z translation
        motion[3] = TCP Roll
        motion[4] = TCP Pitch
        motion[5] = TCP Yaw

    Translation mapping:
        SpaceMouse Y -> TCP X
        SpaceMouse X -> TCP Y
        SpaceMouse Z -> TCP Z

    Rotation mapping:
        SpaceMouse Roll  -> TCP Roll
        SpaceMouse Pitch -> TCP Pitch
        SpaceMouse Yaw   -> TCP Yaw
    """

    def __init__(
        self,
        deadzone: float = 0.08,
        stale_timeout: float = 0.15,
        axis_signs: tuple = (1, 1, 1, 1, 1, 1),
    ) -> None:

        if not 0 <= deadzone < 1:
            raise ValueError("deadzone skal være mellem 0 og 1")

        if stale_timeout <= 0:
            raise ValueError("stale_timeout skal være positiv")

        self.deadzone = float(deadzone)
        self.stale_timeout = float(stale_timeout)

        self.axis_signs = np.asarray(axis_signs, dtype=float)

        if self.axis_signs.shape != (6,):
            raise ValueError("axis_signs skal indeholde 6 værdier")

        if not np.all(np.isin(self.axis_signs, [-1, 1])):
            raise ValueError("axis_signs skal kun indeholde -1 eller 1")

        self._device = None
        self._read = None

        self._last_stamp = None
        self._has_stamp = False
        self._last_change = 0.0

    def open(self) -> None:

        dev = pyspacemouse.open()

        if not dev:
            raise RuntimeError(
                "Kunne ikke åbne SpaceMouse "
                "(tjek USB, udev-regler og hidapi)"
            )

        self._device = dev

        self._read = (
            dev.read if hasattr(dev, "read")
            else pyspacemouse.read
        )

        self._last_stamp = None
        self._has_stamp = False
        self._last_change = time.monotonic()

    def _dz(self, value: float) -> float:

        value = float(value)

        if abs(value) < self.deadzone:
            return 0.0

        return (
            np.sign(value)
            * (abs(value) - self.deadzone)
            / (1.0 - self.deadzone)
        )

    def poll(self) -> tuple[np.ndarray, list[bool]]:

        zero = (np.zeros(6, dtype=float), [False, False])

        if self._read is None:
            return zero

        try:
            state = self._read()

        except Exception:
            return zero

        if state is None:
            return zero

        try:
            raw = np.asarray(
                [
                    state.x,
                    state.y,
                    state.z,
                    state.roll,
                    state.pitch,
                    state.yaw,
                ],
                dtype=float,
            )

            if raw.shape != (6,) or not np.all(np.isfinite(raw)):
                return zero

            now = time.monotonic()

            # Check whether fresh device data has arrived.
            stamp = getattr(state, "t", None)

            if stamp is None:
                # No timestamp available: successful read is considered fresh.
                self._last_change = now

            elif (
                not self._has_stamp
                or stamp != self._last_stamp
            ):
                self._last_stamp = stamp
                self._has_stamp = True
                self._last_change = now

            # Read buttons.
            buttons = list(
                getattr(state, "buttons", []) or []
            )

            buttons = [
                bool(b)
                for b in (buttons + [False, False])[:2]
            ]

            # Stop if the device data is stale.
            if now - self._last_change > self.stale_timeout:
                return zero

            # -------------------------------------------------
            # SPACEMOUSE -> TCP MAPPING
            # -------------------------------------------------

            motion = np.array(
                [
                    # Translation
                    self._dz(state.x),       # TCP X
                    -self._dz(state.y),      # TCP Y
                    self._dz(state.z),       # TCP Z

                    # Rotation
                    self._dz(state.roll),    # TCP Roll
                    self._dz(state.pitch),   # TCP Pitch
                    self._dz(state.yaw),     # TCP Yaw
                ],
                dtype=float,
            )

            # Individual direction inversion.
            motion *= self.axis_signs

            return motion, buttons

        except Exception:
            return zero

    def close(self) -> None:

        dev = self._device

        self._device = None
        self._read = None

        try:
            if dev is not None and hasattr(dev, "close"):
                dev.close()

            elif (
                dev is not None
                and hasattr(pyspacemouse, "close")
            ):
                pyspacemouse.close()

        except Exception:
            pass
