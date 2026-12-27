import base64
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import Config
from session import Session, SessionEntry, SessionManager
from app_const import IMAGE_DIR
from services.index_service import INPUT_IMAGE_DIR, SESSION_PREVIEW_FOLDER, IndexService


class IndexServiceTest(unittest.TestCase):
    def create_service(self, config, session_manager=None):
        service = IndexService(
            window=None,
            config=config,
            session_manager=session_manager,
        )
        self.addCleanup(service.close)
        return service

    def create_png_base64(self, size=(8, 8)):
        buffer = io.BytesIO()
        Image.new("RGB", size, "red").save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    def create_gif_base64(self, size=(8, 8)):
        buffer = io.BytesIO()
        frames = [
            Image.new("RGB", size, "red"),
            Image.new("RGB", size, "blue"),
        ]
        frames[0].save(
            buffer,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            duration=200,
            loop=0,
        )
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    def create_mask_base64(self, size=(8, 8), selected=True):
        mask = Image.new("RGBA", size, (255, 255, 255, 255))
        if selected:
            mask.putpixel((0, 0), (0, 0, 0, 0))
        buffer = io.BytesIO()
        mask.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    @patch("services.index_service.GPTImageClient")
    def test_creates_foundry_client_with_selected_deployment(self, client_class):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        config.api_type = "foundry"
        config.model["id"] = "gpt-image-2.6-sunburst"
        config.foundry["deployments"]["gpt-image-2.6-sunburst"] = "sunburst-production"
        config.foundry["api_key_envvar"] = "TEST_FOUNDRY_KEY"
        config.foundry["endpoint_envvar"] = "TEST_FOUNDRY_ENDPOINT"
        service = self.create_service(config)

        with patch.dict(
            os.environ,
            {
                "TEST_FOUNDRY_KEY": "test-key",
                "TEST_FOUNDRY_ENDPOINT": "https://example.services.ai.azure.com/openai/v1/",
            },
        ):
            service.create_image_client()

        client_class.assert_called_once_with(
            api_key="test-key",
            base_url="https://example.services.ai.azure.com/openai/v1/",
            model="sunburst-production",
        )

    @patch("services.index_service.ImageGenerationLogger.log")
    @patch.object(Config, "save")
    def test_generates_with_and_saves_quick_options(self, config_save, log):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        config.model["id"] = "gpt-image-2.6-flare"
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        service = self.create_service(config, session_manager)
        token_usage = {
            "input_tokens": 10,
            "output_tokens": 1000,
            "total_tokens": 1010,
            "input_tokens_details": {
                "text_tokens": 10,
                "image_tokens": 0,
            },
        }
        service.gen_image = Mock(
            return_value=("aW1hZ2U=", "", 1.25, token_usage)
        )
        service.save_image = Mock(return_value="images/generated.png")
        service.save_resized_image = Mock(return_value="images/generated_thumbnail.png")

        result = service.api_gen_image(
            "a test image",
            {"output_format": "png", "size": "1536x1024", "quality": "high"},
        )

        service.gen_image.assert_called_once_with(
            "a test image",
            size="1536x1024",
            quality="high",
            complexity="high",
            input_image_paths=None,
            mask_path=None,
            output_format="png",
            frame_count=None,
            frame_duration_ms=None,
        )
        config_save.assert_called_once_with("config.json")
        self.assertEqual("1536x1024", config.model["size"])
        self.assertEqual("high", config.model["quality"])
        self.assertEqual("high", config.model["complexity"])
        self.assertEqual("1536x1024", result["image_size"])
        self.assertEqual("high", result["image_quality"])
        self.assertEqual("high", result["image_complexity"])
        self.assertEqual(token_usage, result["token_usage"])
        self.assertEqual("USD", result["cost_estimate"]["currency"])
        self.assertAlmostEqual(0.03005, result["cost_estimate"]["amount"])
        log.assert_called_once()

    @patch.object(Config, "save")
    def test_rejects_invalid_quick_options_without_generating(self, config_save):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        service.gen_image = Mock()

        result = service.api_gen_image(
            "a test image",
            {"output_format": "png", "size": "invalid", "quality": "high"},
        )

        self.assertIn("未対応の解像度", result["error_info"])
        service.gen_image.assert_not_called()
        config_save.assert_not_called()

    @patch("services.index_service.ImageGenerationLogger.log")
    @patch.object(Config, "save")
    def test_generates_animated_gif_with_quick_options(self, config_save, log):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        config.model["id"] = "gpt-image-2.6-flare"
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        service = self.create_service(config, session_manager)
        service.gen_image = Mock(return_value=("Z2lm", "", 2.5, {}))
        service.save_image = Mock(return_value="images/generated.gif")
        service.save_resized_image = Mock(
            return_value="images/generated_thumbnail.png"
        )

        result = service.api_gen_image(
            "a looping animation",
            {
                "output_format": "gif",
                "size": "2048x1152",
                "quality": "low",
                "frame_count": 6,
                "frame_duration_ms": 150,
            },
        )

        service.gen_image.assert_called_once_with(
            "a looping animation",
            size="auto",
            quality="low",
            complexity="high",
            input_image_paths=None,
            mask_path=None,
            output_format="gif",
            frame_count=6,
            frame_duration_ms=150,
        )
        service.save_image.assert_called_once_with("Z2lm", "gif")
        self.assertEqual("gif", config.model["output_format"])
        self.assertEqual(("low", 6, 150), config.get_gif_param())
        self.assertEqual("gif", result["output_format"])
        self.assertEqual("image/gif", result["mime_type"])
        self.assertEqual("auto", result["image_size"])
        self.assertEqual(6, result["frame_count"])
        config_save.assert_called_once_with("config.json")
        log.assert_called_once()

    def test_rejects_gif_output_for_gpt_image_2_5(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        config.model["id"] = "gpt-image-2.5-flare"
        service = self.create_service(config)

        with self.assertRaisesRegex(ValueError, "GPT Image 2.6"):
            service.resolve_generation_options({"output_format": "gif"})

    @patch.object(Config, "save")
    def test_rejects_masked_reference_for_gif_output(self, config_save):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        config.model["id"] = "gpt-image-2.6-flare"
        session_manager = SessionManager()
        session_manager.create_new_session()
        service = self.create_service(config, session_manager)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })
        service.api_set_input_image_mask(
            registered["input_image_id"],
            self.create_mask_base64(),
        )
        service.gen_image = Mock()

        result = service.api_gen_image(
            "animate this image",
            {
                "output_format": "gif",
                "quality": "auto",
                "frame_count": 9,
                "frame_duration_ms": 200,
                "input_image_ids": [registered["input_image_id"]],
            },
        )

        self.assertIn("範囲指定編集", result["error_info"])
        service.gen_image.assert_not_called()
        config_save.assert_not_called()

    @patch.object(Config, "save")
    def test_updates_generation_options_without_generating(self, config_save):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        result = service.api_update_generation_options(
            {
                "output_format": "png",
                "size": "1024x1536",
                "quality": "max",
                "complexity": "low",
            }
        )

        self.assertTrue(result["success"])
        self.assertEqual("1024x1536", config.model["size"])
        self.assertEqual("max", config.model["quality"])
        self.assertEqual("high", config.model["complexity"])
        self.assertNotIn("complexity", result)
        config_save.assert_called_once_with("config.json")

    def test_accepts_valid_custom_image_size(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        resolved = service.resolve_generation_options(
            {"output_format": "png", "size": "1536 × 864", "quality": "auto"}
        )

        self.assertEqual("1536x864", resolved.size)
        self.assertEqual("auto", resolved.quality)
        self.assertEqual("high", resolved.complexity)
        self.assertEqual("png", resolved.output_format)

    @patch.object(Config, "save")
    def test_adds_selected_custom_size_to_presets(self, config_save):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        result = service.api_update_generation_options(
            {"output_format": "png", "size": "1536x864", "quality": "auto"}
        )

        self.assertTrue(result["success"])
        self.assertIn("1536x864", config.model["size_presets"])
        config_save.assert_called_once_with("config.json")

    def test_registers_and_releases_pasted_image(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        result = service.api_register_input_image({
            "filename": "clipboard.png",
            "source": "clipboard",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })

        self.assertTrue(result["success"])
        self.assertEqual("clipboard.png", result["filename"])
        self.assertEqual("image/png", result["mime_type"])
        self.assertTrue(result["preview_base64"])
        self.assertFalse(result["resized"])
        self.assertEqual((8, 8), (result["original_width"], result["original_height"]))
        self.assertEqual((8, 8), (result["width"], result["height"]))
        self.assertEqual(result["original_size_bytes"], result["size_bytes"])
        self.assertIn(result["input_image_id"], service._pending_input_images)

        release_result = service.api_release_input_image(result["input_image_id"])
        self.assertTrue(release_result["success"])
        self.assertNotIn(result["input_image_id"], service._pending_input_images)

    def test_accepts_legacy_single_input_image_id(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })

        resolved = service.resolve_input_images({
            "input_image_id": registered["input_image_id"],
        })

        self.assertEqual(
            [registered["input_image_id"]],
            [image["id"] for image in resolved],
        )

    def test_registers_edit_mask_for_input_image(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })

        result = service.api_set_input_image_mask(
            registered["input_image_id"],
            self.create_mask_base64(),
        )

        self.assertTrue(result["success"])
        self.assertTrue(result["has_mask"])
        stored_mask = base64.b64decode(
            service.api_get_pending_input_image_mask_base64(
                registered["input_image_id"]
            )
        )
        with Image.open(io.BytesIO(stored_mask)) as mask:
            self.assertEqual((255, 255, 255, 0), mask.getpixel((0, 0)))
        mask_path = service._pending_input_images[
            registered["input_image_id"]
        ]["mask_path"]
        self.assertTrue(os.path.exists(mask_path))
        with Image.open(mask_path) as mask:
            self.assertEqual((8, 8), mask.size)
            self.assertEqual(0, mask.getchannel("A").getextrema()[0])

    def test_rejects_edit_mask_with_wrong_dimensions(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })

        result = service.api_set_input_image_mask(
            registered["input_image_id"],
            self.create_mask_base64((4, 4)),
        )

        self.assertFalse(result["success"])
        self.assertIn("サイズが一致しません", result["error_info"])

    def test_prepares_generated_image_for_editing(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = Mock()
        session_manager.get_current_session.return_value.find_entry.return_value = Mock(
            image_filename="generated.png"
        )
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as image_dir:
            image_path = Path(image_dir) / "generated.png"
            image_path.write_bytes(base64.b64decode(self.create_png_base64()))
            with patch("services.index_service.IMAGE_DIR", image_dir):
                result = service.api_prepare_image_edit(1)

        self.assertTrue(result["success"])
        self.assertEqual("generated.png", result["filename"])
        self.assertEqual("generated", result["source"])
        self.assertEqual(1, result["source_entry_id"])
        self.assertTrue(result["preview_base64"])
        self.assertIn(result["input_image_id"], service._pending_input_images)

    def test_rejects_generated_gif_as_edit_reference(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = Mock()
        session_manager.get_current_session.return_value.find_entry.return_value = Mock(
            image_filename="generated.gif",
            output_format="gif",
        )
        service = self.create_service(config, session_manager)

        result = service.api_prepare_image_edit(1)

        self.assertFalse(result["success"])
        self.assertIn("アニメーションGIF", result["error_info"])

    def test_rejects_edit_when_generated_image_is_missing(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = Mock()
        session_manager.get_current_session.return_value.find_entry.return_value = Mock(
            image_filename="missing.png"
        )
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as image_dir:
            with patch("services.index_service.IMAGE_DIR", image_dir):
                result = service.api_prepare_image_edit(1)

        self.assertFalse(result["success"])
        self.assertIn("画像ファイルが見つかりません", result["error_info"])

    @patch("services.index_service.copy_image_to_clipboard")
    def test_copies_generated_image_to_clipboard(self, copy_image):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = Mock()
        session_manager.get_current_session.return_value.find_entry.return_value = Mock(
            image_filename="generated.png"
        )
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as image_dir:
            image_path = Path(image_dir) / "generated.png"
            image_path.write_bytes(b"image")
            with patch("services.index_service.IMAGE_DIR", image_dir):
                result = service.api_copy_image(1)

        self.assertTrue(result["success"])
        self.assertFalse(result["first_frame_only"])
        copy_image.assert_called_once_with(str(image_path))

    @patch("services.index_service.copy_image_to_clipboard")
    def test_copies_only_first_frame_of_generated_gif(self, copy_image):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.6-flare", "auto",
            "auto", True, 1.0, "generated.gif", "generated_thumbnail.png",
            output_format="gif", frame_count=9, frame_duration_ms=200,
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as image_dir:
            image_path = Path(image_dir) / "generated.gif"
            image_path.write_bytes(base64.b64decode(self.create_gif_base64()))
            with patch("services.index_service.IMAGE_DIR", image_dir):
                result = service.api_copy_image(entry.id)

        self.assertTrue(result["success"])
        self.assertTrue(result["first_frame_only"])
        copy_image.assert_called_once_with(str(image_path))

    def test_saves_gif_and_creates_static_png_thumbnail(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        with tempfile.TemporaryDirectory() as image_dir:
            with patch("services.index_service.IMAGE_DIR", image_dir):
                image_path = service.save_image(self.create_gif_base64(), "gif")
                thumbnail_path = service.save_resized_image(image_path)

            self.assertTrue(image_path.endswith(".gif"))
            self.assertTrue(thumbnail_path.endswith("_thumbnail.png"))
            with Image.open(image_path) as animation:
                self.assertEqual(2, animation.n_frames)
            with Image.open(thumbnail_path) as thumbnail:
                self.assertEqual("PNG", thumbnail.format)
                self.assertEqual(1, getattr(thumbnail, "n_frames", 1))

    @patch("services.index_service.copy_image_to_clipboard")
    def test_copies_session_input_image_to_clipboard(self, copy_image):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
            input_images=[{"filename": "input.png", "original_name": "source.png"}],
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as input_dir:
            image_path = Path(input_dir) / "input.png"
            image_path.write_bytes(b"image")
            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_copy_input_image(entry.id, 0)

        self.assertTrue(result["success"])
        copy_image.assert_called_once_with(str(image_path))

    def test_saves_session_input_image_with_original_name(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
            input_images=[{"filename": "input.png", "original_name": "source.png"}],
        )
        session.add_entry(entry)

        with tempfile.TemporaryDirectory() as input_dir, tempfile.TemporaryDirectory() as output_dir:
            source_path = Path(input_dir) / "input.png"
            destination_path = Path(output_dir) / "saved.png"
            source_path.write_bytes(b"image")
            window = Mock()
            window.open_file_dialog.return_value = str(destination_path)
            service = IndexService(window, config, session_manager)
            self.addCleanup(service.close)

            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_save_input_image(entry.id, 0)

            self.assertTrue(result["success"])
            self.assertEqual(b"image", destination_path.read_bytes())
        window.open_file_dialog.assert_called_once_with("source.png")

    def test_prepares_session_input_image_for_reuse(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
            input_images=[{
                "filename": "input.png",
                "original_name": "source.png",
                "source": "drop",
                "mime_type": "image/png",
            }],
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as input_dir:
            (Path(input_dir) / "input.png").write_bytes(
                base64.b64decode(self.create_png_base64())
            )
            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_prepare_input_image(entry.id, 0)

        self.assertTrue(result["success"])
        self.assertEqual("source.png", result["filename"])
        self.assertEqual("drop", result["source"])
        self.assertIn(result["input_image_id"], service._pending_input_images)

    def test_returns_session_input_image_info(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        input_image = {
            "filename": "input.png",
            "original_name": "source.png",
            "mime_type": "image/png",
            "width": 1024,
            "height": 768,
            "size_bytes": 12345,
            "resized": False,
            "has_mask": True,
        }
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
            input_images=[input_image],
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        with tempfile.TemporaryDirectory() as input_dir:
            (Path(input_dir) / "input.png").write_bytes(b"image")
            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_get_input_image_info(entry.id, 0)

        self.assertTrue(result["success"])
        self.assertTrue(result["file_available"])
        self.assertEqual("source.png", result["original_name"])
        self.assertEqual(1024, result["width"])
        self.assertTrue(result["has_mask"])

    def test_rejects_non_image_input(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        result = service.api_register_input_image({
            "filename": "not-image.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": base64.b64encode(b"not an image").decode("ascii"),
        })

        self.assertFalse(result["success"])
        self.assertIn("PNG、JPEG、WebP", result["error_info"])

    def test_rejects_input_image_at_size_limit(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        service.MAX_INPUT_IMAGE_BYTES = 8

        result = service.api_register_input_image({
            "filename": "large.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": base64.b64encode(b"12345678").decode("ascii"),
        })

        self.assertFalse(result["success"])
        self.assertIn("20MB未満", result["error_info"])

    def test_resizes_input_image_long_edge_to_2048_pixels(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        result = service.api_register_input_image({
            "filename": "wide.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64((3000, 300)),
        })

        self.assertTrue(result["success"])
        self.assertTrue(result["resized"])
        self.assertEqual((3000, 300), (result["original_width"], result["original_height"]))
        self.assertEqual((2048, 205), (result["width"], result["height"]))
        self.assertIn("3000×300", result["resize_message"])
        self.assertIn("2048×205", result["resize_message"])
        pending = service._pending_input_images[result["input_image_id"]]
        with Image.open(pending["path"]) as image:
            self.assertEqual((2048, 205), image.size)

    def test_preserves_png_transparency_when_resizing(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        buffer = io.BytesIO()
        Image.new("RGBA", (2050, 2), (255, 0, 0, 0)).save(buffer, format="PNG")

        result = service.api_register_input_image({
            "filename": "transparent.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": base64.b64encode(buffer.getvalue()).decode("ascii"),
        })

        self.assertTrue(result["success"])
        pending = service._pending_input_images[result["input_image_id"]]
        with Image.open(pending["path"]) as image:
            self.assertIn("A", image.getbands())
            self.assertEqual(0, image.getchannel("A").getextrema()[1])

    @patch("services.index_service.ImageGenerationLogger.log")
    @patch.object(Config, "save")
    def test_generates_edit_with_registered_input_image(self, config_save, log):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        service = self.create_service(config, session_manager)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })
        pending_path = service._pending_input_images[registered["input_image_id"]]["path"]
        service.gen_image = Mock(return_value=("aW1hZ2U=", "", 1.25, {}))
        service.save_image = Mock(return_value="images/generated.png")
        service.save_resized_image = Mock(return_value="images/generated_thumbnail.png")
        service.persist_input_image = Mock(return_value={
            "filename": "input_image.png",
            "thumbnail_filename": "input_image_thumbnail.png",
            "original_name": "source.png",
            "source": "drop",
            "mime_type": "image/png",
        })

        result = service.api_gen_image(
            "edit this image",
            {
                "output_format": "png",
                "size": config.model["size"],
                "quality": config.model["quality"],
                "input_image_ids": [registered["input_image_id"]],
            },
        )

        service.gen_image.assert_called_once_with(
            "edit this image",
            size=config.model["size"],
            quality=config.model["quality"],
            complexity=config.model["complexity"],
            input_image_paths=[pending_path],
            mask_path=None,
            output_format="png",
            frame_count=None,
            frame_duration_ms=None,
        )
        self.assertEqual("source.png", result["input_images"][0]["original_name"])
        self.assertNotIn(registered["input_image_id"], service._pending_input_images)
        log.assert_called_once()

    @patch("services.index_service.ImageGenerationLogger.log")
    @patch.object(Config, "save")
    def test_generates_edit_with_registered_mask(self, config_save, log):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        service = self.create_service(config, session_manager)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "generated",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })
        service.api_set_input_image_mask(
            registered["input_image_id"],
            self.create_mask_base64(),
        )
        pending = service._pending_input_images[registered["input_image_id"]]
        service.gen_image = Mock(return_value=("aW1hZ2U=", "", 1.25, {}))
        service.save_image = Mock(return_value="images/generated.png")
        service.save_resized_image = Mock(return_value="images/generated_thumbnail.png")
        service.persist_input_image = Mock(return_value={
            "filename": "input_image.png",
            "thumbnail_filename": "input_image_thumbnail.png",
            "original_name": "source.png",
            "source": "generated",
            "mime_type": "image/png",
            "mask_filename": "input_mask.png",
            "has_mask": True,
        })

        result = service.api_gen_image(
            "change only the selected area",
            {
                "output_format": "png",
                "size": config.model["size"],
                "quality": config.model["quality"],
                "input_image_ids": [registered["input_image_id"]],
            },
        )

        service.gen_image.assert_called_once_with(
            "change only the selected area",
            size=config.model["size"],
            quality=config.model["quality"],
            complexity=config.model["complexity"],
            input_image_paths=[pending["path"]],
            mask_path=pending["mask_path"],
            output_format="png",
            frame_count=None,
            frame_duration_ms=None,
        )
        self.assertTrue(result["input_images"][0]["has_mask"])
        log.assert_called_once()

    @patch("services.index_service.ImageGenerationLogger.log")
    @patch.object(Config, "save")
    def test_generates_edit_with_two_registered_input_images(self, config_save, log):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        service = self.create_service(config, session_manager)
        registered_images = [
            service.api_register_input_image({
                "filename": filename,
                "source": "drop",
                "mime_type": "image/png",
                "image_base64": self.create_png_base64(),
            })
            for filename in ("first.png", "second.png")
        ]
        input_ids = [image["input_image_id"] for image in registered_images]
        pending_paths = [
            service._pending_input_images[input_id]["path"]
            for input_id in input_ids
        ]
        service.gen_image = Mock(return_value=("aW1hZ2U=", "", 1.25, {}))
        service.save_image = Mock(return_value="images/generated.png")
        service.save_resized_image = Mock(return_value="images/generated_thumbnail.png")
        service.persist_input_image = Mock(side_effect=[
            {"original_name": "first.png"},
            {"original_name": "second.png"},
        ])

        result = service.api_gen_image(
            "edit the first image using the second image",
            {
                "output_format": "png",
                "size": config.model["size"],
                "quality": config.model["quality"],
                "input_image_ids": input_ids,
            },
        )

        service.gen_image.assert_called_once_with(
            "edit the first image using the second image",
            size=config.model["size"],
            quality=config.model["quality"],
            complexity=config.model["complexity"],
            input_image_paths=pending_paths,
            mask_path=None,
            output_format="png",
            frame_count=None,
            frame_duration_ms=None,
        )
        self.assertEqual(
            ["first.png", "second.png"],
            [image["original_name"] for image in result["input_images"]],
        )
        self.assertTrue(
            all(input_id not in service._pending_input_images for input_id in input_ids)
        )
        log.assert_called_once()

    def test_rejects_more_than_two_input_images(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)

        with self.assertRaisesRegex(ValueError, "入力画像は最大2枚までです"):
            service.resolve_input_images({"input_image_ids": ["one", "two", "three"]})

    def test_regenerates_with_original_prompt_and_input_images(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        original = SessionEntry(
            "original prompt",
            "",
            "openai",
            "gpt-image-2.5-flare",
            "1024x1024",
            "high",
            True,
            1.0,
            "generated.png",
            "generated_thumbnail.png",
            input_images=[
                {
                    "filename": "input-1.png",
                    "original_name": "source-1.png",
                    "source": "drop",
                    "mime_type": "image/png",
                },
                {
                    "filename": "input-2.png",
                    "original_name": "source-2.png",
                    "source": "drop",
                    "mime_type": "image/png",
                },
            ],
        )
        session.add_entry(original)
        service = self.create_service(config, session_manager)
        service.api_gen_image = Mock(return_value={"id": 2, "success": True})

        with tempfile.TemporaryDirectory() as input_dir:
            for filename in ("input-1.png", "input-2.png"):
                input_path = Path(input_dir) / filename
                input_path.write_bytes(base64.b64decode(self.create_png_base64()))
            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_regenerate_image(
                    original.id,
                    {
                        "size": "1536x1024",
                        "quality": "high",
                        "input_image_id": "unrelated-pending-image",
                        "input_image_ids": ["another-unrelated-image"],
                    },
                )

        self.assertTrue(result["success"])
        prompt, options = service.api_gen_image.call_args.args
        self.assertEqual("original prompt", prompt)
        self.assertEqual("1536x1024", options["size"])
        self.assertEqual("high", options["quality"])
        self.assertNotIn("input_image_id", options)
        self.assertEqual(2, len(options["input_image_ids"]))
        self.assertNotEqual(["another-unrelated-image"], options["input_image_ids"])
        self.assertTrue(
            all(
                input_id not in service._pending_input_images
                for input_id in options["input_image_ids"]
            )
        )

    def test_regenerates_with_original_edit_mask(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        original = SessionEntry(
            "original prompt",
            "",
            "openai",
            "gpt-image-2.5-flare",
            "1024x1024",
            "high",
            True,
            1.0,
            "generated.png",
            "generated_thumbnail.png",
            input_images=[{
                "filename": "input.png",
                "original_name": "source.png",
                "source": "generated",
                "mime_type": "image/png",
                "mask_filename": "mask.png",
                "has_mask": True,
            }],
        )
        session.add_entry(original)
        service = self.create_service(config, session_manager)
        service.api_gen_image = Mock(return_value={"id": 2, "success": True})
        service.register_edit_mask = Mock(wraps=service.register_edit_mask)

        with tempfile.TemporaryDirectory() as input_dir:
            (Path(input_dir) / "input.png").write_bytes(
                base64.b64decode(self.create_png_base64())
            )
            (Path(input_dir) / "mask.png").write_bytes(
                base64.b64decode(self.create_mask_base64())
            )
            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_regenerate_image(original.id)

        self.assertTrue(result["success"])
        service.register_edit_mask.assert_called_once()
        _, mask_base64 = service.register_edit_mask.call_args.args
        self.assertEqual(self.create_mask_base64(), mask_base64)

    def test_regeneration_without_original_input_ignores_pending_input(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        original = SessionEntry(
            "original prompt",
            "",
            "openai",
            "gpt-image-2.5-flare",
            "1024x1024",
            "high",
            True,
            1.0,
            "generated.png",
            "generated_thumbnail.png",
        )
        session.add_entry(original)
        service = self.create_service(config, session_manager)
        service.api_gen_image = Mock(return_value={"id": 2, "success": True})

        service.api_regenerate_image(
            original.id,
            {
                "size": "1024x1024",
                "quality": "high",
                "input_image_id": "unrelated-pending-image",
            },
        )

        _, options = service.api_gen_image.call_args.args
        self.assertNotIn("input_image_id", options)
        self.assertNotIn("input_image_ids", options)

    def test_regeneration_fails_when_original_input_file_is_missing(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        original = SessionEntry(
            "original prompt",
            "",
            "openai",
            "gpt-image-2.5-flare",
            "1024x1024",
            "high",
            True,
            1.0,
            "generated.png",
            "generated_thumbnail.png",
            input_images=[{"filename": "missing.png"}],
        )
        session.add_entry(original)
        service = self.create_service(config, session_manager)
        service.api_gen_image = Mock()

        with tempfile.TemporaryDirectory() as input_dir:
            with patch("services.index_service.INPUT_IMAGE_DIR", input_dir):
                result = service.api_regenerate_image(original.id)

        self.assertIn("元の参照画像ファイルが見つかりません", result["error_info"])
        service.api_gen_image.assert_not_called()

    def test_removes_generated_and_input_image_files(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        service.remove_managed_file = Mock()
        entry = SessionEntry(
            "prompt",
            "",
            "openai",
            "gpt-image-2.5-flare",
            "1024x1024",
            "high",
            True,
            1.0,
            "generated.png",
            "generated_thumbnail.png",
            input_images=[{
                "filename": "input.png",
                "thumbnail_filename": "input_thumbnail.png",
                "mask_filename": "input_mask.png",
            }],
        )

        service.remove_entry_files(entry)

        self.assertEqual(
            [
                call("generated.png"),
                call("generated_thumbnail.png"),
                call("generated.png.webp", os.path.join(IMAGE_DIR, SESSION_PREVIEW_FOLDER)),
                call("input.png", INPUT_IMAGE_DIR),
                call("input.png", IMAGE_DIR),
                call("input_thumbnail.png", INPUT_IMAGE_DIR),
                call("input_thumbnail.png", IMAGE_DIR),
                call("input_mask.png", INPUT_IMAGE_DIR),
                call("input_mask.png", IMAGE_DIR),
            ],
            service.remove_managed_file.call_args_list,
        )

    def test_lists_sessions_in_pages_without_loading_images(self):
        manager = SessionManager()
        current = manager.create_new_session()
        service = self.create_service(None, manager)
        with tempfile.TemporaryDirectory() as log_dir, patch("session.LOG_DIR", log_dir):
            for index in range(25):
                current.logfile_name = f"Session_{index}.json"
                current.session_name = f"Session {index}"
                self.assertTrue(current.save_to_file())
                timestamp = 1_700_000_000 + index
                os.utime(Path(log_dir) / current.logfile_name, (timestamp, timestamp))
            (Path(log_dir) / "Session_broken.json").write_text("{", encoding="utf-8")

            with patch("services.index_service.Image.open") as open_image:
                first = service.api_list_sessions()
                second = service.api_list_sessions(first["next_offset"])

        self.assertEqual(24, len(first["sessions"]))
        self.assertEqual("Session 24", first["sessions"][0]["name"])
        self.assertTrue(first["sessions"][0]["is_current"])
        self.assertEqual("Session 1", first["sessions"][-1]["name"])
        self.assertEqual(["Session 0"], [row["name"] for row in second["sessions"]])
        self.assertIsNone(second["next_offset"])
        open_image.assert_not_called()

    def test_session_previews_prioritize_recent_favorites_and_reuse_cache(self):
        manager = SessionManager()
        session = manager.create_new_session()
        service = self.create_service(None, manager)
        with (
            tempfile.TemporaryDirectory() as log_dir,
            tempfile.TemporaryDirectory() as image_dir,
            patch("session.LOG_DIR", log_dir),
            patch("services.index_service.IMAGE_DIR", image_dir),
        ):
            for color, favorite in (
                ("red", True), ("green", True), ("purple", False),
                ("blue", False), ("yellow", False), ("missing", True),
            ):
                filename = f"{color}.png"
                if color != "missing":
                    Image.new("RGB", (300, 150), color).save(Path(image_dir) / filename)
                session.add_entry(SessionEntry(
                    "prompt", "", "openai", "model", "", "", True, 1.0, filename, "", favorite=favorite,
                ))
            self.assertTrue(session.save_to_file())

            previews = service.api_get_session_previews(session.logfile_name)
            with patch("services.index_service.Image.open") as open_image:
                self.assertEqual(previews, service.api_get_session_previews(session.logfile_name))
                open_image.assert_not_called()

            self.assertEqual(3, len(previews))
            with patch("services.index_service.Image.open", wraps=Image.open) as open_image:
                four_previews = service.api_get_session_previews(session.logfile_name, 4)
                open_image.assert_called_once_with(str(Path(image_dir) / "blue.png"))
            self.assertEqual(4, len(four_previews))
            self.assertEqual(previews, four_previews[:3])
            with patch("services.index_service.Image.open", wraps=Image.open) as open_image:
                five_previews = service.api_get_session_previews(session.logfile_name, 5)
                open_image.assert_called_once_with(str(Path(image_dir) / "purple.png"))
            self.assertEqual(5, len(five_previews))
            self.assertEqual(four_previews, five_previews[:4])
            with self.assertRaises(ValueError):
                service.api_get_session_previews(session.logfile_name, 6)

            expected_colors = [(0, 128, 0), (255, 0, 0), (255, 255, 0), (0, 0, 255), (128, 0, 128)]
            for data, expected in zip(five_previews, expected_colors):
                with Image.open(io.BytesIO(base64.b64decode(data))) as preview:
                    self.assertEqual("WEBP", preview.format)
                    self.assertEqual((160, 80), preview.size)
                    for channel, expected_channel in zip(preview.getpixel((80, 40)), expected):
                        self.assertAlmostEqual(expected_channel, channel, delta=5)

    def test_opens_saved_session_even_when_an_output_is_missing(self):
        manager = SessionManager()
        current = manager.create_new_session()
        target = Session()
        target.logfile_name = "Session_target.json"
        target.add_entry(SessionEntry(
            "missing output", "", "openai", "model", "", "", True, 1.0, "missing.png", "",
        ))
        target.add_entry(SessionEntry(
            "following entry", "", "openai", "model", "", "", False, 1.0, "", "", error_info="error",
        ))
        service = self.create_service(None, manager)
        service.window = Mock()
        with tempfile.TemporaryDirectory() as log_dir, patch("session.LOG_DIR", log_dir):
            self.assertTrue(target.save_to_file())
            self.assertFalse(service.api_open_session("../Session_target.json"))
            self.assertIs(current, manager.get_current_session())
            self.assertTrue(service.api_open_session(target.logfile_name))

        self.assertEqual(target.logfile_name, manager.get_current_session().logfile_name)
        service.window.set_window_title.assert_called_once_with(target.logfile_name)
        scripts = [call.args[0] for call in service.window.evaluate_js.call_args_list]
        entries = [json.loads(script[len("addEntry("):-1]) for script in scripts if script.startswith("addEntry(")]
        self.assertEqual(["missing output", "following entry"], [entry["prompt"] for entry in entries])
        self.assertEqual("", entries[0]["image_base64"])

    def test_renames_saved_session_without_switching_or_rewriting_history_fields(self):
        manager = SessionManager()
        current = manager.create_new_session()
        current.session_name = "現在のセッション"
        service = self.create_service(None, manager)
        historical = Session()
        historical.logfile_name = "Session_history.json"
        with tempfile.TemporaryDirectory() as log_dir, patch("session.LOG_DIR", log_dir):
            self.assertTrue(historical.save_to_file())
            before = Session.read_log(historical.logfile_name)
            before["legacy_field"] = {"preserve": True}
            path = Path(log_dir) / historical.logfile_name
            path.write_text(json.dumps(before), encoding="utf-8")

            result = service.api_rename_session(historical.logfile_name, "  過去の作業  ")
            after = Session.read_log(historical.logfile_name)

        self.assertEqual({"success": True, "name": "過去の作業", "saved_at": after["saved_at"]}, result)
        self.assertEqual(dict(before, session_name="過去の作業", saved_at=result["saved_at"]), after)
        self.assertIs(current, manager.get_current_session())
        self.assertEqual("現在のセッション", current.session_name)

    def test_renames_current_session_and_returns_the_main_view_name(self):
        manager = SessionManager()
        current = manager.create_new_session()
        service = self.create_service(None, manager)
        with tempfile.TemporaryDirectory() as log_dir, patch("session.LOG_DIR", log_dir):
            self.assertTrue(current.save_to_file())

            renamed = service.api_rename_session(current.logfile_name, "新しい名前")
            self.assertEqual("新しい名前", current.session_name)
            self.assertEqual("新しい名前", renamed["current_name"])
            self.assertEqual(current.saved_at.isoformat(), renamed["saved_at"])

            cleared = service.api_rename_session(current.logfile_name, "   ")
            self.assertEqual("DalleCraft", cleared["current_name"])
            self.assertEqual("", cleared["name"])
            self.assertEqual("", current.session_name)
            self.assertEqual("", Session.read_log(current.logfile_name)["session_name"])

    def test_failed_session_rename_preserves_saved_and_current_name(self):
        manager = SessionManager()
        current = manager.create_new_session()
        current.session_name = "元の名前"
        service = self.create_service(None, manager)
        with tempfile.TemporaryDirectory() as log_dir, patch("session.LOG_DIR", log_dir):
            self.assertTrue(current.save_to_file())
            before = Session.read_log(current.logfile_name)
            with patch("session.os.replace", side_effect=PermissionError):
                result = service.api_rename_session(current.logfile_name, "保存できない名前")

            self.assertEqual({"success": False}, result)
            self.assertEqual(before, Session.read_log(current.logfile_name))
            self.assertEqual({"success": False}, service.api_rename_session("../Session_other.json", "New"))
        self.assertEqual("元の名前", current.session_name)

    def test_deleting_entry_keeps_session_usage_history(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        entry = SessionEntry(
            "prompt",
            "",
            "openai",
            "gpt-image-2.5-flare",
            "1024x1024",
            "high",
            True,
            1.0,
            "generated.png",
            "generated_thumbnail.png",
            token_usage={"total_tokens": 1010},
            cost_estimate={"currency": "USD", "amount": 0.03},
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)
        service.remove_entry_files = Mock()

        service.api_delete_entry(entry.id)

        self.assertIsNone(session.find_entry(entry.id))
        self.assertEqual(1, len(session.usage_history))
        self.assertEqual(0.03, session.usage_history[0]["cost_estimate"]["amount"])
        session.save_to_file.assert_called_once_with()

        service.window = Mock()
        service.api_refresh_index_view()
        evaluated_scripts = [
            called.args[0]
            for called in service.window.evaluate_js.call_args_list
        ]
        self.assertTrue(any(
            script.startswith("setSessionUsageHistory(")
            and '"amount": 0.03' in script
            for script in evaluated_scripts
        ))

    def test_sets_favorite_and_saves_session(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        result = service.api_set_favorite(entry.id, True)

        self.assertEqual({"success": True, "favorite": True}, result)
        self.assertTrue(entry.favorite)
        session.save_to_file.assert_called_once_with()

    def test_does_not_change_favorite_when_save_fails(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=False)
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        result = service.api_set_favorite(entry.id, True)

        self.assertFalse(result["success"])
        self.assertFalse(entry.favorite)

    def test_rejects_favorite_change_for_missing_entry(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session_manager.create_new_session()
        service = self.create_service(config, session_manager)

        result = service.api_set_favorite(999, True)

        self.assertFalse(result["success"])

    def test_sets_image_name_without_png_extension(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        result = service.api_set_image_name(entry.id, "  夕焼けの海.png  ")

        self.assertEqual(
            {"success": True, "image_name": "夕焼けの海", "adjusted": False},
            result,
        )
        self.assertEqual("夕焼けの海", entry.image_name)
        session.save_to_file.assert_called_once_with()

    def test_adds_number_to_duplicate_image_name(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        first_entry = SessionEntry(
            "first", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "first.png", "first_thumbnail.png",
            image_name="Cat",
        )
        second_entry = SessionEntry(
            "second", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "second.png", "second_thumbnail.png",
        )
        session.add_entry(first_entry)
        session.add_entry(second_entry)
        service = self.create_service(config, session_manager)

        result = service.api_set_image_name(second_entry.id, "cat")

        self.assertTrue(result["adjusted"])
        self.assertEqual("cat (2)", result["image_name"])
        self.assertEqual("cat (2)", second_entry.image_name)

    def test_rejects_invalid_image_name(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        for image_name in ("bad/name", "CON", "trailing."):
            with self.subTest(image_name=image_name):
                result = service.api_set_image_name(entry.id, image_name)
                self.assertFalse(result["success"])

        self.assertEqual("", entry.image_name)
        session.save_to_file.assert_not_called()

    def test_removes_image_name_with_empty_value(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.save_to_file = Mock(return_value=True)
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
            image_name="old name",
        )
        session.add_entry(entry)
        service = self.create_service(config, session_manager)

        result = service.api_set_image_name(entry.id, "   ")

        self.assertTrue(result["success"])
        self.assertEqual("", entry.image_name)

    def test_uses_image_name_as_save_dialog_default(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        entry = SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
            image_name="夕焼けの海",
        )
        session.add_entry(entry)
        window = Mock()
        window.open_file_dialog.return_value = None
        service = IndexService(window, config, session_manager)
        self.addCleanup(service.close)

        service.api_save_image(entry.id)

        window.open_file_dialog.assert_called_once_with("夕焼けの海.png")

    def test_exports_all_session_images_without_overwriting_existing_files(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        entries = [
            SessionEntry(
                "first", "", "openai", "gpt-image-2.5-flare", "1024x1024",
                "high", True, 1.0, "first.png", "first_thumbnail.png",
                image_name="夕焼け",
            ),
            SessionEntry(
                "second", "", "openai", "gpt-image-2.5-flare", "1024x1024",
                "high", True, 1.0, "second.png", "second_thumbnail.png",
                favorite=True,
            ),
            SessionEntry(
                "missing", "", "openai", "gpt-image-2.5-flare", "1024x1024",
                "high", True, 1.0, "missing.png", "missing_thumbnail.png",
            ),
        ]
        for entry in entries:
            session.add_entry(entry)

        with tempfile.TemporaryDirectory() as image_dir, tempfile.TemporaryDirectory() as export_dir:
            (Path(image_dir) / "first.png").write_bytes(b"first")
            (Path(image_dir) / "second.png").write_bytes(b"second")
            (Path(export_dir) / "夕焼け.png").write_bytes(b"existing")
            window = Mock()
            window.open_folder_dialog.return_value = export_dir
            service = IndexService(window, config, session_manager)
            self.addCleanup(service.close)

            with patch("services.index_service.IMAGE_DIR", image_dir):
                result = service.api_export_session_images("all")

            self.assertTrue(result["success"])
            self.assertEqual(2, result["saved_count"])
            self.assertEqual(1, result["skipped_count"])
            self.assertEqual(b"existing", (Path(export_dir) / "夕焼け.png").read_bytes())
            self.assertEqual(b"first", (Path(export_dir) / "夕焼け (2).png").read_bytes())
            self.assertEqual(b"second", (Path(export_dir) / "second.png").read_bytes())

    def test_exports_only_favorite_session_images(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        for filename, favorite in (("ordinary.png", False), ("favorite.png", True)):
            session.add_entry(SessionEntry(
                filename, "", "openai", "gpt-image-2.5-flare", "1024x1024",
                "high", True, 1.0, filename, f"{filename}_thumbnail.png",
                favorite=favorite,
            ))

        with tempfile.TemporaryDirectory() as image_dir, tempfile.TemporaryDirectory() as export_dir:
            for filename in ("ordinary.png", "favorite.png"):
                (Path(image_dir) / filename).write_bytes(filename.encode("ascii"))
            window = Mock()
            window.open_folder_dialog.return_value = export_dir
            service = IndexService(window, config, session_manager)
            self.addCleanup(service.close)

            with patch("services.index_service.IMAGE_DIR", image_dir):
                result = service.api_export_session_images("favorites")

            self.assertTrue(result["success"])
            self.assertEqual(1, result["saved_count"])
            self.assertFalse((Path(export_dir) / "ordinary.png").exists())
            self.assertTrue((Path(export_dir) / "favorite.png").exists())

    def test_cancels_session_image_export_without_copying(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session = session_manager.create_new_session()
        session.add_entry(SessionEntry(
            "prompt", "", "openai", "gpt-image-2.5-flare", "1024x1024",
            "high", True, 1.0, "generated.png", "generated_thumbnail.png",
        ))
        window = Mock()
        window.open_folder_dialog.return_value = None
        service = IndexService(window, config, session_manager)
        self.addCleanup(service.close)

        result = service.api_export_session_images("all")

        self.assertFalse(result["success"])
        self.assertTrue(result["canceled"])
        self.assertEqual(0, result["saved_count"])

    def test_rejects_invalid_session_image_export_target(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        session_manager = SessionManager()
        session_manager.create_new_session()
        window = Mock()
        service = IndexService(window, config, session_manager)
        self.addCleanup(service.close)

        result = service.api_export_session_images("invalid")

        self.assertFalse(result["success"])
        window.open_folder_dialog.assert_not_called()

    def test_persists_input_images_under_log_directory(self):
        config = Config(Path(__file__).resolve().parents[1] / "config.json")
        service = self.create_service(config)
        registered = service.api_register_input_image({
            "filename": "source.png",
            "source": "drop",
            "mime_type": "image/png",
            "image_base64": self.create_png_base64(),
        })
        service.api_set_input_image_mask(
            registered["input_image_id"],
            self.create_mask_base64(),
        )
        pending = service._pending_input_images[registered["input_image_id"]]

        with tempfile.TemporaryDirectory() as directory:
            input_directory = Path(directory) / "logs" / "input-images"
            with patch("services.index_service.INPUT_IMAGE_DIR", str(input_directory)):
                metadata = service.persist_input_image(pending)

            self.assertTrue((input_directory / metadata["filename"]).exists())
            self.assertTrue(
                (input_directory / metadata["thumbnail_filename"]).exists()
            )
            self.assertTrue((input_directory / metadata["mask_filename"]).exists())
            self.assertTrue(metadata["has_mask"])
            self.assertEqual(8, metadata["original_width"])
            self.assertEqual(8, metadata["width"])
            self.assertFalse(metadata["resized"])


if __name__ == "__main__":
    unittest.main()
