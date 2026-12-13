"""Régressions de la postérisation : python -m unittest test_palette."""

import json
import unittest

import numpy as np
from PIL import Image

from effects import add_noise, apply_vignette, adjust_contrast, bloom, color_grade, gaussian_blur, posterize_np
from palette_engine import DEFAULT_PALETTE, extract_palette, generated_palette, normalize_palette, posterize_palette, shade_rows
from processor import build_suffix, process_image
from palette_matching import RGB_ANCHORS, normalize_anchors, remap_rgb, extract_reference, match_reference
from style_randomizer import DEFAULT_PARAMETERS


class PaletteTests(unittest.TestCase):
    def setUp(self):
        self.array = np.random.default_rng(42).integers(0, 256, (48, 64, 3), dtype=np.uint8)
        self.image = Image.fromarray(self.array)

    def test_shades_and_json_roundtrip(self):
        colors = normalize_palette(json.loads(json.dumps(DEFAULT_PALETTE)))
        self.assertEqual(colors, DEFAULT_PALETTE)
        for levels in (2, 5, 20):
            rows = shade_rows(colors, levels)
            self.assertEqual(len(rows), len(colors))
            self.assertTrue(all(len(row) == levels for row in rows))
            self.assertLessEqual(len(generated_palette(colors, levels)), len(colors) * levels)

    def test_output_is_in_palette_and_deterministic(self):
        for levels in (2, 5, 20):
            result = posterize_palette(self.array, DEFAULT_PALETTE, levels)
            self.assertEqual(result.shape, self.array.shape)
            self.assertEqual(result.dtype, np.uint8)
            self.assertTrue(set(map(tuple, result.reshape(-1, 3))) <= set(generated_palette(DEFAULT_PALETTE, levels)))
            np.testing.assert_array_equal(result, posterize_palette(self.array, DEFAULT_PALETTE, levels))

    def test_extract_reference(self):
        colors = extract_palette(self.image, 8)
        self.assertEqual(colors, extract_palette(self.image, 8))
        self.assertEqual(len(colors), 8)
        self.assertEqual(len(extract_palette(Image.new("RGB", (8, 8), "red"))), 2)

    def test_legacy_rgb_unchanged(self):
        p = dict(DEFAULT_PARAMETERS, noise_amount=3, contrast_enabled=True,
                 contrast_factor=1.1, vignette_enabled=True)
        p.pop("poster_mode")
        p.pop("poster_palette")
        expected = gaussian_blur(self.array, p["blur_kernel"])
        expected = bloom(expected, p["bloom_threshold"], p["bloom_intensity"])
        expected = posterize_np(expected, p["poster_levels"])
        expected = add_noise(expected, p["noise_amount"], seed=p["noise_seed"])
        expected = color_grade(expected, p["blue_strength"], p["yellow_strength"])
        expected = adjust_contrast(expected, p["contrast_factor"])
        expected = apply_vignette(expected, p["vignette_amount"])
        np.testing.assert_array_equal(np.asarray(process_image(self.image, p)), expected)
        np.testing.assert_array_equal(np.asarray(process_image(self.image, dict(p, poster_mode="rgb"))), expected)

    def test_pipeline_and_suffix(self):
        p = dict(DEFAULT_PARAMETERS, poster_mode="palette", poster_palette=DEFAULT_PALETTE,
                 blur_enabled=False, bloom_enabled=False, noise_enabled=False)
        expected = posterize_palette(color_grade(self.array, p["blue_strength"], p["yellow_strength"]),
                                    DEFAULT_PALETTE, p["poster_levels"])
        np.testing.assert_array_equal(np.asarray(process_image(self.image, p)), expected)
        other = dict(p, poster_palette=("#112233", "#ABCDEF"))
        self.assertNotEqual(build_suffix(p), build_suffix(other))
        rgb = dict(p, poster_mode="rgb")
        self.assertEqual(build_suffix(rgb), build_suffix(dict(rgb, poster_palette=other["poster_palette"])))
        disabled = dict(p, posterize_enabled=False)
        np.testing.assert_array_equal(np.asarray(process_image(self.image, disabled)),
                                      np.asarray(process_image(self.image, dict(disabled, poster_mode="rgb"))))


    def test_custom_rgb_identity(self):
        params = dict(DEFAULT_PARAMETERS, noise_amount=5, contrast_enabled=True,
                      contrast_factor=1.2, vignette_enabled=True)
        classic = process_image(self.image, dict(params, poster_mode="rgb"))
        custom = process_image(self.image, dict(params, poster_mode="custom"))
        np.testing.assert_array_equal(np.asarray(classic), np.asarray(custom))
        self.assertEqual(build_suffix(dict(params, poster_mode="rgb")),
                         build_suffix(dict(params, poster_mode="custom")))

    def test_rgb_anchor_mapping(self):
        anchors = list(RGB_ANCHORS)
        anchors[4] = "#802020"
        source = np.array([[[255, 0, 0], [255, 255, 255], [128, 0, 0]]], dtype=np.uint8)
        out = remap_rgb(source, anchors)
        np.testing.assert_array_equal(out[0, 0], [128, 32, 32])
        np.testing.assert_array_equal(out[0, 1], [255, 255, 255])
        np.testing.assert_array_equal(out[0, 2], [64, 16, 16])
        self.assertEqual(normalize_anchors(json.loads(json.dumps(anchors))), tuple(anchors))

    def test_reference_uses_actual_colors(self):
        a = np.array([[[0, 0, 0], [30, 50, 180], [255, 200, 30]]], dtype=np.uint8)
        reference = extract_reference(Image.fromarray(a))
        self.assertEqual(set(reference), {"#000000", "#1E32B4", "#FFC81E"})
        np.testing.assert_array_equal(match_reference(a, reference), a)
        result = match_reference(self.array, reference)
        self.assertTrue(set(map(tuple, result.reshape(-1, 3))) <= set(map(tuple, a.reshape(-1, 3))))
        p = dict(DEFAULT_PARAMETERS, poster_mode="custom", poster_reference=reference)
        result = np.asarray(process_image(self.image, p))
        self.assertTrue(set(map(tuple, result.reshape(-1, 3))) <= set(map(tuple, a.reshape(-1, 3))))
        self.assertNotEqual(build_suffix(p), build_suffix(dict(p, poster_reference=())))


if __name__ == "__main__":
    unittest.main()
