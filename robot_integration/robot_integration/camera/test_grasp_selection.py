import ast
import subprocess
import unittest
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt

try:
    from robot_integration.camera import grasp_selection as current
except ModuleNotFoundError:
    from robot_integration.robot_integration.camera import (
        grasp_selection as current,
    )


FUNCTION_NAMES = (
    "select_lpap_grasp",
    "contour_protrusion_score",
    "garment_extremity_score",
    "eligible_pixels",
    "select_scored_grasp",
    "crop_depth",
    "depth_scores",
    "select_depth_scored_grasp",
)
CONSTANT_NAMES = (
    "CFG",
    "INPUT_SIZE",
    "CROP_MARGIN",
    "HEATMAP_THRESHOLD",
    "MIN_EDGE_DISTANCE",
    "PREFERRED_EDGE_DISTANCE",
    "EDGE_SIGMA",
    "HEATMAP_WEIGHT",
    "CONTOUR_WEIGHT",
    "EXTREMITY_WEIGHT",
    "ACCESSIBILITY_WEIGHT",
)
BASELINE_COMMIT = "8c21726a973eaab68e2f81308b4fd2bcbfa95e75"


def load_head_implementation():
    source = subprocess.check_output(
        [
            "git",
            "show",
            f"{BASELINE_COMMIT}:robot_integration/robot_integration/camera/"
            "grasp_evaluation/offline_grasp_evaluation.py",
        ],
        text=True,
    )
    tree = ast.parse(source)
    functions = {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name in FUNCTION_NAMES
    }
    settings = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and node.name == "Settings"
    )
    assignments = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                assignments[target.id] = node

    missing = set(FUNCTION_NAMES) - set(functions)
    if missing:
        raise AssertionError(f"Git HEAD loader missed functions: {sorted(missing)}")

    missing_constants = set(CONSTANT_NAMES) - set(assignments)
    if missing_constants:
        raise AssertionError(
            "Git HEAD loader missed constants: "
            f"{sorted(missing_constants)}"
        )

    selected = [settings]
    selected.extend(assignments[name] for name in CONSTANT_NAMES)
    selected.extend(functions[name] for name in FUNCTION_NAMES)

    namespace = {
        "cv2": cv2,
        "np": np,
        "distance_transform_edt": distance_transform_edt,
        "dataclass": dataclass,
    }
    exec(compile(ast.Module(body=selected, type_ignores=[]), "HEAD", "exec"), namespace)
    return namespace


def assert_array_equal_or_close(test_case, expected, actual):
    test_case.assertEqual(expected.shape, actual.shape)
    test_case.assertEqual(expected.dtype, actual.dtype)
    np.testing.assert_allclose(expected, actual, rtol=0.0, atol=1e-7, equal_nan=True)


class TestSharedGraspSelectionRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.head = load_head_implementation()

    def assert_same_selection(self, name, *args):
        expected = self.head[name](*args)
        actual = getattr(current, name)(*args)
        if isinstance(expected, dict):
            self.assertEqual(expected.keys(), actual.keys())
            for key in expected:
                if isinstance(expected[key], float):
                    self.assertAlmostEqual(expected[key], actual[key], places=7)
                else:
                    self.assertEqual(expected[key], actual[key])
        else:
            self.assertEqual(expected, actual)

    def test_normal_selection_matches_head(self):
        mask = np.zeros((320, 320), dtype=bool)
        mask[60:260, 70:250] = True
        heatmap = np.zeros((320, 320), dtype=np.float32)
        heatmap[140, 160] = 1.0
        heatmap[80, 90] = 0.8
        self.assert_same_selection("select_lpap_grasp", heatmap, mask)
        self.assert_same_selection("select_scored_grasp", heatmap, mask)

        depth = np.full((320, 320), 1000, dtype=np.float32)
        depth[130:180, 150:200] = 700
        for raised_side in ("near", "far"):
            expected_features = self.head["depth_scores"](
                depth, mask, raised_side
            )
            actual_features = current.depth_scores(depth, mask, raised_side)
            for expected, actual in zip(expected_features, actual_features):
                assert_array_equal_or_close(self, expected, actual)
            self.assert_same_selection(
                "select_depth_scored_grasp",
                heatmap,
                mask,
                *expected_features,
            )

    def test_threshold_fallback_matches_head(self):
        mask = np.zeros((320, 320), dtype=bool)
        mask[80:240, 80:240] = True
        heatmap = np.full((320, 320), 0.1, dtype=np.float32)
        for name in ("select_lpap_grasp", "select_scored_grasp"):
            result = self.head[name](heatmap, mask)
            self.assertTrue(result[-1] if isinstance(result, tuple) else result["fallback"])
            self.assert_same_selection(name, heatmap, mask)

    def test_boundary_crop_matches_head(self):
        depth = np.arange(100, dtype=np.float32).reshape(10, 10) + 1
        for crop in ((-4, -3, 12), (5, 6, 12), (0, 0, 10)):
            expected = self.head["crop_depth"](depth, crop)
            actual = current.crop_depth(depth, crop)
            assert_array_equal_or_close(self, expected, actual)
            self.assertEqual((320, 320), actual.shape)

    def test_invalid_depth_matches_head(self):
        mask = np.zeros((320, 320), dtype=bool)
        mask[40:280, 40:280] = True
        invalid = np.zeros((320, 320), dtype=np.float32)
        invalid[100, 100] = np.nan
        for implementation in (self.head["depth_scores"], current.depth_scores):
            with self.assertRaisesRegex(RuntimeError, "no valid pixels"):
                implementation(invalid, mask, "near")

    def test_constants_match_head(self):
        for name in CONSTANT_NAMES:
            expected = self.head[name]
            actual = getattr(current, name)
            if name == "CFG":
                for field_name, expected_value in vars(expected).items():
                    self.assertEqual(expected_value, getattr(actual, field_name))
            else:
                self.assertEqual(expected, actual)
        self.assertEqual(0.10, current.CFG.depth_weight)
        self.assertEqual(0.05, current.CFG.fold_weight)


if __name__ == "__main__":
    unittest.main()
