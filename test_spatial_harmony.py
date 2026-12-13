"""Tests du moteur spatial : python -m unittest test_spatial_harmony."""
import unittest
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from spatial_harmony import spatial_harmonize, harmonize_from_file, reference_version, _lab


class SpatialHarmonyTests(unittest.TestCase):
    def setUp(self):
        self.source = np.full((120, 180, 3), (100, 130, 160), np.uint8)
        self.reference = self.source.copy()
        self.reference[:, :90] = (160, 100, 130)
        self.reference[:, 90:] = (80, 160, 100)

    def test_identity(self):
        np.testing.assert_array_equal(spatial_harmonize(self.source, self.source, 100, 100), self.source)
        np.testing.assert_array_equal(spatial_harmonize(self.source, self.reference, 0), self.source)

    def test_same_color_different_spatial_correction(self):
        out = spatial_harmonize(self.source, self.reference, 100, 0)
        self.assertGreater(np.linalg.norm(out[60, 15].astype(float) - out[60, 165].astype(float)), 30)
        self.assertLess(float(np.mean(np.abs(_lab(out)[..., 0] - _lab(self.source)[..., 0]))), 2)
        np.testing.assert_array_equal(out, spatial_harmonize(self.source, self.reference, 100, 0))

    def test_invalid_aspect_ratio(self):
        with self.assertRaises(ValueError):
            spatial_harmonize(self.source, np.zeros((120, 120, 3), np.uint8))

    def test_reference_from_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.png"
            Image.fromarray(self.reference).save(path)
            self.assertIsNotNone(reference_version(path))
            np.testing.assert_array_equal(harmonize_from_file(self.source, str(path), 100, 0),
                                          spatial_harmonize(self.source, self.reference, 100, 0))


    def test_pipeline_placement_and_legacy_default(self):
        from unittest.mock import patch
        from processor import process_image, build_suffix
        from style_randomizer import DEFAULT_PARAMETERS
        from effects import posterize_np

        params = dict(DEFAULT_PARAMETERS, spatial_enabled=True, spatial_reference_path="reference.png",
                      blur_enabled=False, bloom_enabled=False, noise_enabled=False,
                      grade_enabled=False, contrast_enabled=False, vignette_enabled=False,
                      poster_mode="rgb", posterize_enabled=True, poster_levels=5)
        image = Image.fromarray(self.source)
        def correction(array, *args):
            return np.minimum(array.astype(np.uint16) + 15, 255).astype(np.uint8)

        with patch("processor.harmonize_from_file", side_effect=correction):
            pre = np.asarray(process_image(image, dict(params, spatial_stage="pre_posterize")))
            post = np.asarray(process_image(image, dict(params, spatial_stage="post_style")))
            legacy = dict(params)
            legacy.pop("spatial_stage")
            np.testing.assert_array_equal(pre, posterize_np(correction(self.source), 5))
            np.testing.assert_array_equal(post, correction(posterize_np(self.source, 5)))
            np.testing.assert_array_equal(np.asarray(process_image(image, legacy)), post)
        self.assertNotEqual(build_suffix(dict(params, spatial_stage="pre_posterize")),
                            build_suffix(dict(params, spatial_stage="post_style")))


if __name__ == "__main__":
    unittest.main()
