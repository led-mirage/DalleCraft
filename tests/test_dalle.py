import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dalle import (
    GPTImageClient,
    get_openai_model_name,
    normalize_foundry_endpoint,
)


class GPTImageClientTest(unittest.TestCase):
    def test_model_name_matches_variant(self):
        self.assertEqual("gpt-image-2.5-flare", get_openai_model_name("flare"))
        self.assertEqual("gpt-image-2.5-sunburst", get_openai_model_name("sunburst"))
        self.assertEqual(
            "gpt-image-2.6-flare",
            get_openai_model_name("flare", "2.6"),
        )
        self.assertEqual(
            "gpt-image-2.6-sunburst",
            get_openai_model_name("sunburst", "2.6"),
        )

    def test_normalizes_foundry_resource_and_v1_endpoints(self):
        self.assertEqual(
            "https://example.openai.azure.com/openai/v1/",
            normalize_foundry_endpoint("https://example.openai.azure.com"),
        )
        self.assertEqual(
            "https://example.services.ai.azure.com/openai/v1/",
            normalize_foundry_endpoint("https://example.services.ai.azure.com/openai/v1/"),
        )

    @patch("dalle.OpenAI")
    def test_generates_png_with_shared_gpt_image_parameters(self, openai_class):
        image = SimpleNamespace(b64_json="aW1hZ2U=", revised_prompt=None)
        usage = SimpleNamespace(
            input_tokens=12,
            output_tokens=1000,
            total_tokens=1012,
            input_tokens_details=SimpleNamespace(
                text_tokens=12,
                image_tokens=0,
            ),
            output_tokens_details=SimpleNamespace(
                text_tokens=0,
                image_tokens=1000,
            ),
        )
        openai_class.return_value.images.generate.return_value = SimpleNamespace(
            data=[image],
            usage=usage,
        )

        client = GPTImageClient(
            api_key="test-key",
            model="flare-production",
            base_url="https://example.openai.azure.com",
        )
        image_b64, revised_prompt, token_usage = client.gen_image(
            "a test image",
            size="1536x1024",
            quality="max",
            complexity="medium",
        )

        openai_class.assert_called_once_with(
            api_key="test-key",
            base_url="https://example.openai.azure.com/openai/v1/",
        )
        openai_class.return_value.images.generate.assert_called_once_with(
            model="flare-production",
            prompt="a test image",
            size="1536x1024",
            quality="max",
            complexity="medium",
            output_format="png",
            n=1,
        )
        self.assertEqual("aW1hZ2U=", image_b64)
        self.assertEqual("", revised_prompt)
        self.assertEqual(12, token_usage["input_tokens"])
        self.assertEqual(1000, token_usage["output_tokens"])
        self.assertEqual(1012, token_usage["total_tokens"])
        self.assertEqual(
            {"text_tokens": 12, "image_tokens": 0},
            token_usage["input_tokens_details"],
        )
        self.assertEqual(
            {"text_tokens": 0, "image_tokens": 1000},
            token_usage["output_tokens_details"],
        )

    @patch("dalle.OpenAI")
    def test_edits_png_with_input_image(self, openai_class):
        image = SimpleNamespace(b64_json="ZWRpdGVk", revised_prompt="revised")
        openai_class.return_value.images.edit.return_value = SimpleNamespace(data=[image])

        client = GPTImageClient(api_key="test-key", model="gpt-image-2.5-sunburst")
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.png"
            input_path.write_bytes(b"test image")
            image_b64, revised_prompt, token_usage = client.edit_image(
                "edit this image",
                str(input_path),
                size="1024x1024",
                quality="high",
            )

        call = openai_class.return_value.images.edit.call_args
        self.assertEqual("gpt-image-2.5-sunburst", call.kwargs["model"])
        self.assertEqual("edit this image", call.kwargs["prompt"])
        self.assertEqual("1024x1024", call.kwargs["size"])
        self.assertEqual("high", call.kwargs["quality"])
        self.assertEqual("opaque", call.kwargs["background"])
        self.assertEqual("png", call.kwargs["output_format"])
        self.assertEqual(1, call.kwargs["n"])
        self.assertEqual(str(input_path), call.kwargs["image"].name)
        self.assertEqual("ZWRpdGVk", image_b64)
        self.assertEqual("revised", revised_prompt)
        self.assertEqual({}, token_usage)

    @patch("dalle.OpenAI")
    def test_generates_animated_gif(self, openai_class):
        image = SimpleNamespace(b64_json="Z2lm", revised_prompt=None)
        openai_class.return_value.images.generate.return_value = SimpleNamespace(
            data=[image]
        )
        client = GPTImageClient(api_key="test-key", model="gpt-image-2.6-flare")

        client.gen_image(
            "a looping animation",
            size="auto",
            quality="low",
            output_format="gif",
            frame_count=6,
            frame_duration_ms=150,
        )

        openai_class.return_value.images.generate.assert_called_once_with(
            model="gpt-image-2.6-flare",
            prompt="a looping animation",
            size="auto",
            quality="low",
            output_format="gif",
            n=1,
            frame_count=6,
            frame_duration_ms=150,
        )

    @patch("dalle.OpenAI")
    def test_edits_still_reference_into_animated_gif(self, openai_class):
        image = SimpleNamespace(b64_json="Z2lm", revised_prompt=None)
        openai_class.return_value.images.edit.return_value = SimpleNamespace(data=[image])
        client = GPTImageClient(api_key="test-key", model="gpt-image-2.6-sunburst")

        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.png"
            input_path.write_bytes(b"test image")
            client.edit_image(
                "animate this image",
                str(input_path),
                output_format="gif",
                frame_count=9,
                frame_duration_ms=200,
            )

        call = openai_class.return_value.images.edit.call_args
        self.assertEqual("gif", call.kwargs["output_format"])
        self.assertEqual(9, call.kwargs["frame_count"])
        self.assertEqual(200, call.kwargs["frame_duration_ms"])

    @patch("dalle.OpenAI")
    def test_rejects_mask_for_animated_gif(self, openai_class):
        client = GPTImageClient(api_key="test-key", model="gpt-image-2.6-flare")

        with self.assertRaisesRegex(ValueError, "範囲指定編集"):
            client.edit_image(
                "animate this image",
                "input.png",
                mask_path="mask.png",
                output_format="gif",
                frame_count=9,
                frame_duration_ms=200,
            )

        openai_class.return_value.images.edit.assert_not_called()

    @patch("dalle.OpenAI")
    def test_edits_gpt_image_2_6_with_complexity(self, openai_class):
        image = SimpleNamespace(b64_json="ZWRpdGVk", revised_prompt=None)
        openai_class.return_value.images.edit.return_value = SimpleNamespace(data=[image])

        client = GPTImageClient(api_key="test-key", model="gpt-image-2.6-flare")
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.png"
            input_path.write_bytes(b"test image")
            client.edit_image(
                "edit this image",
                str(input_path),
                complexity="low",
            )

        call = openai_class.return_value.images.edit.call_args
        self.assertEqual("low", call.kwargs["complexity"])

    @patch("dalle.OpenAI")
    def test_edits_png_with_two_input_images_in_order(self, openai_class):
        image = SimpleNamespace(b64_json="ZWRpdGVk", revised_prompt=None)
        openai_class.return_value.images.edit.return_value = SimpleNamespace(data=[image])

        client = GPTImageClient(api_key="test-key", model="gpt-image-2.5-flare")
        with tempfile.TemporaryDirectory() as directory:
            first_path = Path(directory) / "first.png"
            second_path = Path(directory) / "second.png"
            first_path.write_bytes(b"first image")
            second_path.write_bytes(b"second image")
            image_b64, revised_prompt, token_usage = client.edit_image(
                "make the first image look like the second",
                [str(first_path), str(second_path)],
            )

        call = openai_class.return_value.images.edit.call_args
        self.assertEqual(
            [str(first_path), str(second_path)],
            [input_image.name for input_image in call.kwargs["image"]],
        )
        self.assertTrue(all(input_image.closed for input_image in call.kwargs["image"]))
        self.assertEqual("ZWRpdGVk", image_b64)
        self.assertEqual("", revised_prompt)
        self.assertEqual({}, token_usage)

    @patch("dalle.OpenAI")
    def test_edits_png_with_mask(self, openai_class):
        image = SimpleNamespace(b64_json="ZWRpdGVk", revised_prompt=None)
        openai_class.return_value.images.edit.return_value = SimpleNamespace(data=[image])

        client = GPTImageClient(api_key="test-key", model="gpt-image-2.5-sunburst")
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "input.png"
            mask_path = Path(directory) / "mask.png"
            input_path.write_bytes(b"input image")
            mask_path.write_bytes(b"mask image")
            client.edit_image(
                "edit the selected area",
                str(input_path),
                mask_path=str(mask_path),
            )

        call = openai_class.return_value.images.edit.call_args
        self.assertEqual(str(input_path), call.kwargs["image"].name)
        self.assertEqual(str(mask_path), call.kwargs["mask"].name)
        self.assertTrue(call.kwargs["mask"].closed)
        self.assertIn("edit the selected area", call.kwargs["prompt"])
        self.assertIn("fully transparent area", call.kwargs["prompt"])
        self.assertIn("black or blank patch", call.kwargs["prompt"])
        self.assertNotIn("markup", call.kwargs)


if __name__ == "__main__":
    unittest.main()
