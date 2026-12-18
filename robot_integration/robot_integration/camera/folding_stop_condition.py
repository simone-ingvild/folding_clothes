import math


class FoldStopCondition:
    """
    Experimental T-shirt folding stop condition using mask geometry only.

    area_ratio is current segmented-mask area divided by its area in a
    fully unfolded reference image. rectangularity is mask contour area
    divided by the area of its minimum rotated bounding rectangle.
    """

    def __init__(
        self,
        max_area_ratio=0.65,
        min_rectangularity=0.75,
        required_stable_frames=10,
    ):
        if not math.isfinite(max_area_ratio) or max_area_ratio <= 0.0:
            raise ValueError("max_area_ratio must be finite and > 0")

        if (
            not math.isfinite(min_rectangularity)
            or not 0.0 <= min_rectangularity <= 1.0
        ):
            raise ValueError("min_rectangularity must be between 0.0 and 1.0")

        if required_stable_frames < 1:
            raise ValueError("required_stable_frames must be >= 1")

        self.max_area_ratio = max_area_ratio
        self.min_rectangularity = min_rectangularity
        self.required_stable_frames = required_stable_frames
        self.stable_frames = 0

    def update(self, area_ratio, rectangularity):
        if area_ratio is None or rectangularity is None:
            self.reset()
            return "INVALID"

        if not math.isfinite(area_ratio) or not math.isfinite(rectangularity):
            self.reset()
            return "INVALID"

        if area_ratio <= 0.0 or not 0.0 <= rectangularity <= 1.0:
            self.reset()
            return "INVALID"

        candidate = (
            area_ratio <= self.max_area_ratio
            and rectangularity >= self.min_rectangularity
        )

        if not candidate:
            self.stable_frames = 0
            return "CONTINUE"

        self.stable_frames += 1
        if self.stable_frames >= self.required_stable_frames:
            return "FOLD_DONE"

        return "FOLD_CANDIDATE"

    def reset(self):
        self.stable_frames = 0
