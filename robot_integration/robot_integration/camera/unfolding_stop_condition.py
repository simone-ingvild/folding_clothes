from collections import deque
import math


class UnfoldingStopCondition:
    """
    Experimental T-shirt unfolding stopping condition.

    INVALID means the measurement cannot support a decision.
    STOP requires consecutive valid observations satisfying
    both the flatness and silhouette criteria.
    """

    def __init__(
        self,
        solidity_threshold=0.90,
        height_spread_threshold_mm=20.0,
        required_stable_frames=5,
    ):
        if required_stable_frames < 1:
            raise ValueError("required_stable_frames must be >= 1")

        self.solidity_threshold = solidity_threshold
        self.height_spread_threshold_mm = height_spread_threshold_mm
        self.required_stable_frames = required_stable_frames
        self.history = deque(maxlen=required_stable_frames)

    def update(self, solidity, height_spread_mm):
        # Missing or non-finite measurements cannot support a decision.
        if solidity is None or height_spread_mm is None:
            self.reset()
            return "INVALID"

        if not math.isfinite(solidity) or not math.isfinite(height_spread_mm):
            self.reset()
            return "INVALID"

        # Reject measurements outside physically meaningful ranges.
        if not 0.0 <= solidity <= 1.0 or height_spread_mm < 0.0:
            self.reset()
            return "INVALID"

        flat = height_spread_mm < self.height_spread_threshold_mm
        unfolded = solidity < self.solidity_threshold
        candidate = flat and unfolded

        self.history.append(candidate)

        if not candidate:
            return "CONTINUE"

        if (
            len(self.history) == self.required_stable_frames
            and all(self.history)
        ):
            return "STOP"

        return "STOP_CANDIDATE"

    def reset(self):
        self.history.clear()
