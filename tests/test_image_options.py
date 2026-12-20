import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from image_options import (
    normalize_gif_frame_count,
    normalize_gif_frame_duration_ms,
    normalize_image_size,
    normalize_image_size_presets,
    normalize_output_format,
)


class ImageOptionsTest(unittest.TestCase):
    def test_accepts_and_normalizes_supported_sizes(self):
        expected = {
            "auto": "auto",
            " 1536 × 864 ": "1536x864",
            "3840X2160": "3840x2160",
            "3072x1024": "3072x1024",
        }

        for value, normalized in expected.items():
            with self.subTest(value=value):
                self.assertEqual(normalized, normalize_image_size(value))

    def test_rejects_sizes_outside_api_constraints(self):
        invalid_sizes = (
            None,
            1024,
            "invalid",
            "1920x1080",
            "640x640",
            "4096x1024",
            "3088x1024",
            "3840x2304",
        )

        for value in invalid_sizes:
            with self.subTest(value=value):
                self.assertIsNone(normalize_image_size(value))

    def test_normalizes_deduplicates_and_filters_presets(self):
        presets = normalize_image_size_presets([
            "auto",
            "1536 × 864",
            "1536x864",
            "1920x1080",
        ])

        self.assertEqual(["auto", "1536x864"], presets)
        self.assertEqual(["auto"], normalize_image_size_presets([]))

    def test_normalizes_animated_gif_options(self):
        self.assertEqual("gif", normalize_output_format(" GIF "))
        self.assertEqual(2, normalize_gif_frame_count(2))
        self.assertEqual(16, normalize_gif_frame_count("16"))
        self.assertIsNone(normalize_gif_frame_count(17))
        self.assertEqual(20, normalize_gif_frame_duration_ms(20))
        self.assertEqual(2000, normalize_gif_frame_duration_ms("2000"))
        self.assertIsNone(normalize_gif_frame_duration_ms(205))


if __name__ == "__main__":
    unittest.main()
