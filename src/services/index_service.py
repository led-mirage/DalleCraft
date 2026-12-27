# DalleCraft
#
# Copyright (c) 2025-2026 led-mirage
# このソースコードは MITライセンス の下でライセンスされています。
# ライセンスの詳細については、このプロジェクトのLICENSEファイルを参照してください。

import base64
import binascii
import io
import json
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime

import openai
from PIL import Image, ImageOps, UnidentifiedImageError

from app_const import APP_NAME, CONFIG_FILE, IMAGE_DIR, PRICING_FILE
from app_window import AppWindow
from config import Config
from dalle import GPTImageClient
from image_clipboard import copy_image_to_clipboard
from session import LOG_DIR, SessionManager, SessionEntry, Session
from generation_logger import ImageGenerationLogger
from image_options import (
    OUTPUT_FORMAT_GIF,
    OUTPUT_FORMAT_PNG,
    normalize_gif_frame_count,
    normalize_gif_frame_duration_ms,
    normalize_image_size,
    normalize_output_format,
)
from model_options import (
    SUPPORTED_COMPLEXITIES,
    supports_complexity,
    supports_gif_output,
)
from pricing import PricingConfig

INPUT_IMAGE_DIR = os.path.join(LOG_DIR, "input-images")
SESSION_PREVIEW_FOLDER = "session-previews"


@dataclass(frozen=True)
class GenerationOptions:
    size: str
    quality: str
    complexity: str
    output_format: str
    frame_count: int | None = None
    frame_duration_ms: int | None = None


class IndexService:
    MAX_INPUT_IMAGES = 2
    MAX_INPUT_IMAGE_BYTES = 20 * 1024 * 1024
    MAX_EDIT_MASK_BYTES = 4 * 1024 * 1024
    MAX_INPUT_IMAGE_EDGE = 2048
    MAX_IMAGE_NAME_LENGTH = 100
    SESSION_PAGE_SIZE = 24
    MAX_SESSION_PREVIEW_COUNT = 5
    SESSION_PREVIEW_EDGE = 160
    INVALID_IMAGE_NAME_CHARACTERS = set('<>:"/\\|?*')
    WINDOWS_RESERVED_NAMES = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{number}" for number in range(1, 10)),
        *(f"LPT{number}" for number in range(1, 10)),
    }
    INPUT_IMAGE_FORMATS = {
        "PNG": (".png", "image/png"),
        "JPEG": (".jpg", "image/jpeg"),
        "WEBP": (".webp", "image/webp"),
    }
    VALID_IMAGE_QUALITIES = {
        "auto",
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    }

    def __init__(
        self,
        window: AppWindow,
        config: Config,
        session_manager: SessionManager,
        pricing: PricingConfig | None = None,
    ):
        self.window = window
        self.config = config
        self.session_manager = session_manager
        if pricing is None:
            try:
                pricing = PricingConfig(PRICING_FILE)
            except (OSError, ValueError, json.JSONDecodeError) as error:
                print(f"料金設定ファイルの読み込みエラー: {error}")
                pricing = PricingConfig()
        self.pricing = pricing
        self._input_image_temp_dir = tempfile.TemporaryDirectory(prefix="dallecraft-input-")
        self._pending_input_images: dict[str, dict] = {}

    def close(self):
        for input_image_id in list(self._pending_input_images):
            self.release_input_image(input_image_id)
        self._input_image_temp_dir.cleanup()

    def gen_image(
        self,
        prompt: str,
        size: str | None = None,
        quality: str | None = None,
        complexity: str | None = None,
        input_image_paths: list[str] | None = None,
        mask_path: str | None = None,
        output_format: str = OUTPUT_FORMAT_PNG,
        frame_count: int | None = None,
        frame_duration_ms: int | None = None,
    ) -> tuple[str, str, float, dict]:
        start_time = time.time()
        image_client = self.create_image_client()

        configured_size, configured_quality = self.config.get_model_param()
        size = configured_size if size is None else size
        quality = configured_quality if quality is None else quality
        complexity = self.config.get_complexity() if complexity is None else complexity
        api_complexity = (
            complexity
            if supports_complexity(self.config.model["id"])
            else None
        )
        if input_image_paths:
            image_b64, revised_prompt, token_usage = image_client.edit_image(
                prompt,
                input_image_paths,
                size=size,
                quality=quality,
                complexity=api_complexity,
                mask_path=mask_path,
                output_format=output_format,
                frame_count=frame_count,
                frame_duration_ms=frame_duration_ms,
            )
        else:
            image_b64, revised_prompt, token_usage = image_client.gen_image(
                prompt,
                size=size,
                quality=quality,
                complexity=api_complexity,
                output_format=output_format,
                frame_count=frame_count,
                frame_duration_ms=frame_duration_ms,
            )

        elapsed_time = time.time() - start_time
        return image_b64, revised_prompt, elapsed_time, token_usage

    def resolve_generation_options(self, options: dict | None = None) -> GenerationOptions:
        configured_size, configured_quality = self.config.get_model_param()
        configured_complexity = self.config.get_complexity()
        if options is None:
            options = {}
        elif not isinstance(options, dict):
            raise ValueError("生成オプションの形式が正しくありません。")

        configured_output_format = self.config.model.get(
            "output_format",
            OUTPUT_FORMAT_PNG,
        )
        if not supports_gif_output(self.config.model["id"]):
            configured_output_format = OUTPUT_FORMAT_PNG
        output_format = normalize_output_format(
            options.get("output_format", configured_output_format)
        )
        if output_format is None:
            raise ValueError("未対応の出力形式です。")
        if output_format == OUTPUT_FORMAT_GIF and not supports_gif_output(
            self.config.model["id"]
        ):
            raise ValueError("アニメーションGIFはGPT Image 2.6でのみ生成できます。")

        if output_format == OUTPUT_FORMAT_GIF:
            configured_gif_quality, configured_frame_count, configured_duration = (
                self.config.get_gif_param()
            )
            size = "auto"
            quality = options.get("quality", configured_gif_quality)
            frame_count = normalize_gif_frame_count(
                options.get("frame_count", configured_frame_count)
            )
            frame_duration_ms = normalize_gif_frame_duration_ms(
                options.get("frame_duration_ms", configured_duration)
            )
            if frame_count is None:
                raise ValueError("GIFのフレーム数は2～16で指定してください。")
            if frame_duration_ms is None:
                raise ValueError(
                    "GIFのフレーム間隔は20～2000msの範囲で、10ms単位で指定してください。"
                )
        else:
            size = options.get("size", configured_size)
            quality = options.get("quality", configured_quality)
            frame_count = None
            frame_duration_ms = None

        complexity = configured_complexity
        normalized_size = normalize_image_size(size)
        if normalized_size is None:
            raise ValueError(f"未対応の解像度です: {size}")
        if quality not in self.VALID_IMAGE_QUALITIES:
            raise ValueError(f"未対応の品質です: {quality}")
        if complexity not in SUPPORTED_COMPLEXITIES:
            raise ValueError(f"未対応の計画量です: {complexity}")
        return GenerationOptions(
            size=normalized_size,
            quality=quality,
            complexity=complexity,
            output_format=output_format,
            frame_count=frame_count,
            frame_duration_ms=frame_duration_ms,
        )

    def update_generation_options(self, options: GenerationOptions) -> bool:
        changed = self.config.model.get("output_format") != options.output_format
        self.config.model["output_format"] = options.output_format
        if options.output_format == OUTPUT_FORMAT_GIF:
            gif = self.config.model["gif"]
            changed = changed or (
                gif["quality"],
                gif["frame_count"],
                gif["frame_duration_ms"],
            ) != (
                options.quality,
                options.frame_count,
                options.frame_duration_ms,
            )
            gif["quality"] = options.quality
            gif["frame_count"] = options.frame_count
            gif["frame_duration_ms"] = options.frame_duration_ms
        else:
            changed = changed or self.config.get_model_param() != (
                options.size,
                options.quality,
            )
            self.config.model["size"] = options.size
            if options.size not in self.config.model["size_presets"]:
                self.config.model["size_presets"].append(options.size)
            self.config.model["quality"] = options.quality
        if not changed:
            return False
        self.config.save(CONFIG_FILE)
        return True

    def normalize_input_image(self, image_bytes: bytes) -> dict:
        try:
            with Image.open(io.BytesIO(image_bytes)) as image:
                image_format = image.format
                image.verify()

            if image_format not in self.INPUT_IMAGE_FORMATS:
                raise ValueError("PNG、JPEG、WebP形式の画像を貼り付けてください。")

            with Image.open(io.BytesIO(image_bytes)) as image:
                normalized_image = ImageOps.exif_transpose(image)
                original_width, original_height = normalized_image.size
                resized = max(original_width, original_height) > self.MAX_INPUT_IMAGE_EDGE

                if resized:
                    normalized_image.thumbnail(
                        (self.MAX_INPUT_IMAGE_EDGE, self.MAX_INPUT_IMAGE_EDGE),
                        Image.Resampling.LANCZOS,
                    )
                    output = io.BytesIO()
                    if image_format == "JPEG":
                        if normalized_image.mode not in ("RGB", "L"):
                            normalized_image = normalized_image.convert("RGB")
                        normalized_image.save(
                            output,
                            format="JPEG",
                            quality=90,
                            optimize=True,
                        )
                    elif image_format == "WEBP":
                        normalized_image.save(
                            output,
                            format="WEBP",
                            quality=90,
                            method=4,
                        )
                    else:
                        normalized_image.save(output, format="PNG", optimize=True)
                    normalized_bytes = output.getvalue()
                else:
                    normalized_bytes = image_bytes

                width, height = normalized_image.size
        except (Image.DecompressionBombError, UnidentifiedImageError, OSError, ValueError) as e:
            if isinstance(e, ValueError) and str(e).startswith("PNG、JPEG、WebP"):
                raise
            raise ValueError("PNG、JPEG、WebP形式の画像を貼り付けてください。") from e

        return {
            "image_bytes": normalized_bytes,
            "image_format": image_format,
            "original_width": original_width,
            "original_height": original_height,
            "width": width,
            "height": height,
            "original_size_bytes": len(image_bytes),
            "size_bytes": len(normalized_bytes),
            "resized": resized,
        }

    def register_input_image(self, image_data: dict) -> dict:
        if not isinstance(image_data, dict):
            raise ValueError("貼り付け画像の形式が正しくありません。")

        encoded_image = image_data.get("image_base64", "")
        if not isinstance(encoded_image, str) or not encoded_image:
            raise ValueError("貼り付け画像のデータがありません。")
        if encoded_image.startswith("data:"):
            try:
                encoded_image = encoded_image.split(",", 1)[1]
            except IndexError as e:
                raise ValueError("貼り付け画像のデータが正しくありません。") from e

        try:
            image_bytes = base64.b64decode(encoded_image, validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError("貼り付け画像を読み込めませんでした。") from e

        if len(image_bytes) >= self.MAX_INPUT_IMAGE_BYTES:
            raise ValueError("貼り付け画像は20MB未満にしてください。")

        normalized = self.normalize_input_image(image_bytes)
        image_bytes = normalized["image_bytes"]
        image_format = normalized["image_format"]

        extension, mime_type = self.INPUT_IMAGE_FORMATS[image_format]
        input_image_id = uuid.uuid4().hex
        temp_path = os.path.join(
            self._input_image_temp_dir.name,
            f"{input_image_id}{extension}",
        )
        with open(temp_path, "wb") as image_file:
            image_file.write(image_bytes)

        try:
            preview_base64 = self.create_image_preview_base64(temp_path)
        except Exception:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

        source = image_data.get("source", "clipboard")
        if source not in ("clipboard", "drop", "generated"):
            source = "clipboard"
        default_name = f"pasted-image{extension}"
        original_name = os.path.basename(image_data.get("filename") or default_name)
        pending_image = {
            "id": input_image_id,
            "path": temp_path,
            "original_name": original_name,
            "source": source,
            "mime_type": mime_type,
            "extension": extension,
            "original_width": normalized["original_width"],
            "original_height": normalized["original_height"],
            "width": normalized["width"],
            "height": normalized["height"],
            "original_size_bytes": normalized["original_size_bytes"],
            "size_bytes": normalized["size_bytes"],
            "resized": normalized["resized"],
        }
        self._pending_input_images[input_image_id] = pending_image

        result = {
            "success": True,
            "input_image_id": input_image_id,
            "filename": original_name,
            "source": source,
            "mime_type": mime_type,
            "preview_base64": preview_base64,
            "original_width": normalized["original_width"],
            "original_height": normalized["original_height"],
            "width": normalized["width"],
            "height": normalized["height"],
            "original_size_bytes": normalized["original_size_bytes"],
            "size_bytes": normalized["size_bytes"],
            "resized": normalized["resized"],
        }
        if normalized["resized"]:
            result["resize_message"] = (
                f"入力画像を {normalized['original_width']}×{normalized['original_height']} から "
                f"{normalized['width']}×{normalized['height']} に縮小しました。"
            )
        return result

    def register_edit_mask(self, input_image_id: str, mask_base64: str) -> dict:
        pending_image = self._pending_input_images.get(input_image_id)
        if pending_image is None or not os.path.exists(pending_image["path"]):
            raise ValueError("編集元の画像が見つかりません。もう一度選択してください。")
        if not isinstance(mask_base64, str) or not mask_base64:
            raise ValueError("編集範囲のデータがありません。")
        if mask_base64.startswith("data:"):
            try:
                mask_base64 = mask_base64.split(",", 1)[1]
            except IndexError as e:
                raise ValueError("編集範囲のデータが正しくありません。") from e

        try:
            mask_bytes = base64.b64decode(mask_base64, validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError("編集範囲を読み込めませんでした。") from e
        if len(mask_bytes) >= self.MAX_EDIT_MASK_BYTES:
            raise ValueError("編集範囲のマスクは4MB未満にしてください。")

        try:
            with Image.open(io.BytesIO(mask_bytes)) as mask:
                mask.load()
                if mask.format != "PNG":
                    raise ValueError("編集範囲のマスクはPNG形式にしてください。")
                if mask.size != (pending_image["width"], pending_image["height"]):
                    raise ValueError("編集範囲のマスクと元画像のサイズが一致しません。")
                if "A" not in mask.getbands() or mask.getchannel("A").getextrema()[0] != 0:
                    raise ValueError("編集範囲が指定されていません。")

                # Canvasで透明化した画素はRGBが黒になることがある。
                # APIはアルファ値で編集範囲を判定するが、透明画素のRGBも白に
                # 統一して、黒い塗りつぶしとして解釈される余地をなくす。
                normalized_mask = Image.new("RGBA", mask.size, (255, 255, 255, 255))
                normalized_mask.putalpha(mask.getchannel("A"))
                mask_output = io.BytesIO()
                normalized_mask.save(mask_output, format="PNG", optimize=True)
                mask_bytes = mask_output.getvalue()

        except (Image.DecompressionBombError, UnidentifiedImageError, OSError) as e:
            raise ValueError("編集範囲のマスクはPNG形式にしてください。") from e

        if len(mask_bytes) >= self.MAX_EDIT_MASK_BYTES:
            raise ValueError("編集範囲のマスクは4MB未満にしてください。")

        mask_path = os.path.join(
            self._input_image_temp_dir.name,
            f"{input_image_id}_mask.png",
        )
        previous_mask_path = pending_image.get("mask_path", "")
        if (
            previous_mask_path
            and previous_mask_path != mask_path
            and os.path.exists(previous_mask_path)
        ):
            os.remove(previous_mask_path)
        with open(mask_path, "wb") as mask_file:
            mask_file.write(mask_bytes)
        pending_image["mask_path"] = mask_path

        return {
            "success": True,
            "input_image_id": input_image_id,
            "has_mask": True,
            "mask_size_bytes": len(mask_bytes),
        }

    def release_input_image(self, input_image_id: str) -> bool:
        pending_image = self._pending_input_images.pop(input_image_id, None)
        if pending_image is None:
            return False
        for image_path in (
            pending_image["path"],
            pending_image.get("mask_path", ""),
        ):
            if image_path and os.path.exists(image_path):
                os.remove(image_path)
        return True

    def resolve_input_images(self, options: dict | None) -> list[dict]:
        if not options:
            return []

        input_image_ids = options.get("input_image_ids")
        if input_image_ids is None:
            # 従来の単一画像リクエストとの互換性を維持する。
            legacy_input_image_id = options.get("input_image_id")
            input_image_ids = [legacy_input_image_id] if legacy_input_image_id else []

        if not isinstance(input_image_ids, list):
            raise ValueError("貼り付け画像のID一覧が正しくありません。")
        if len(input_image_ids) > self.MAX_INPUT_IMAGES:
            raise ValueError(f"入力画像は最大{self.MAX_INPUT_IMAGES}枚までです。")
        if any(
            not isinstance(input_image_id, str) or not input_image_id
            for input_image_id in input_image_ids
        ):
            raise ValueError("貼り付け画像のIDが正しくありません。")
        if len(set(input_image_ids)) != len(input_image_ids):
            raise ValueError("同じ入力画像が複数指定されています。")

        pending_images = []
        for input_image_id in input_image_ids:
            pending_image = self._pending_input_images.get(input_image_id)
            if pending_image is None or not os.path.exists(pending_image["path"]):
                raise ValueError("貼り付け画像が見つかりません。もう一度貼り付けてください。")
            pending_images.append(pending_image)
        return pending_images

    def create_image_preview_base64(self, image_path: str, max_size=(256, 256)) -> str:
        with Image.open(image_path) as image:
            preview = ImageOps.exif_transpose(image)
            preview.thumbnail(max_size, Image.Resampling.LANCZOS)
            if preview.mode not in ("RGB", "RGBA"):
                preview = preview.convert("RGBA")
            preview_buffer = io.BytesIO()
            preview.save(preview_buffer, format="PNG")
        return base64.b64encode(preview_buffer.getvalue()).decode("utf-8")

    def persist_input_image(self, pending_image: dict) -> dict:
        os.makedirs(INPUT_IMAGE_DIR, exist_ok=True)

        input_filename = f"input_image_{uuid.uuid4().hex}{pending_image['extension']}"
        input_path = os.path.join(INPUT_IMAGE_DIR, input_filename)
        shutil.copy2(pending_image["path"], input_path)

        thumbnail_filename = f"{os.path.splitext(input_filename)[0]}_thumbnail.png"
        thumbnail_path = os.path.join(INPUT_IMAGE_DIR, thumbnail_filename)
        thumbnail_data = base64.b64decode(self.create_image_preview_base64(input_path))
        with open(thumbnail_path, "wb") as thumbnail_file:
            thumbnail_file.write(thumbnail_data)

        mask_filename = ""
        mask_path = pending_image.get("mask_path", "")
        if mask_path:
            mask_filename = f"input_mask_{uuid.uuid4().hex}.png"
            shutil.copy2(mask_path, os.path.join(INPUT_IMAGE_DIR, mask_filename))

        return {
            "filename": input_filename,
            "thumbnail_filename": thumbnail_filename,
            "original_name": pending_image["original_name"],
            "source": pending_image["source"],
            "mime_type": pending_image["mime_type"],
            "original_width": pending_image["original_width"],
            "original_height": pending_image["original_height"],
            "width": pending_image["width"],
            "height": pending_image["height"],
            "original_size_bytes": pending_image["original_size_bytes"],
            "size_bytes": pending_image["size_bytes"],
            "resized": pending_image["resized"],
            "mask_filename": mask_filename,
            "has_mask": bool(mask_filename),
        }

    def get_stored_input_image_path(self, filename: str) -> str:
        if not filename:
            return ""
        if os.path.basename(filename) != filename:
            return ""
        input_path = os.path.join(INPUT_IMAGE_DIR, filename)
        if os.path.exists(input_path):
            return input_path

        # Compatibility with input images created before logs/input-images was used.
        legacy_path = os.path.join(IMAGE_DIR, filename)
        if os.path.exists(legacy_path):
            return legacy_path
        return input_path

    def get_session_input_image(self, entry_id: int, image_index: int) -> dict | None:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id) if session else None
        if (
            entry is None
            or not isinstance(image_index, int)
            or isinstance(image_index, bool)
            or not 0 <= image_index < len(entry.input_images)
        ):
            return None
        return entry.input_images[image_index]

    def add_input_image_previews(self, entry_dict: dict):
        for input_image in entry_dict.get("input_images", []):
            thumbnail_filename = input_image.get("thumbnail_filename", "")
            thumbnail_path = self.get_stored_input_image_path(thumbnail_filename)
            if thumbnail_filename and os.path.exists(thumbnail_path):
                with open(thumbnail_path, "rb") as image_file:
                    input_image["thumbnail_base64"] = base64.b64encode(
                        image_file.read()
                    ).decode("utf-8")

    def remove_managed_file(self, filename: str, directory: str = IMAGE_DIR):
        if not filename:
            return
        if os.path.basename(filename) != filename:
            return
        file_path = os.path.join(directory, filename)
        if os.path.exists(file_path):
            os.remove(file_path)

    def remove_entry_files(self, entry: SessionEntry):
        if entry.success:
            self.remove_managed_file(entry.image_filename)
            self.remove_managed_file(entry.thumbnail_filename)
            if entry.image_filename:
                try:
                    self.remove_managed_file(
                        f"{entry.image_filename}.webp",
                        os.path.join(IMAGE_DIR, SESSION_PREVIEW_FOLDER),
                    )
                except OSError:
                    pass  # キャッシュを削除できなくても元画像の削除は完了させる。
        for input_image in entry.input_images:
            for filename in (
                input_image.get("filename", ""),
                input_image.get("thumbnail_filename", ""),
                input_image.get("mask_filename", ""),
            ):
                if filename:
                    self.remove_managed_file(filename, INPUT_IMAGE_DIR)
                    self.remove_managed_file(filename, IMAGE_DIR)

    def create_image_client(self) -> GPTImageClient:
        model_name = self.config.get_model_name()
        if self.config.api_type == "openai":
            return GPTImageClient(
                api_key=os.environ[self.config.openai["api_key_envvar"]],
                model=model_name,
            )
        return GPTImageClient(
            api_key=os.environ[self.config.foundry["api_key_envvar"]],
            base_url=os.environ[self.config.foundry["endpoint_envvar"]],
            model=model_name,
        )

    def save_image(self, image_b64: str, output_format: str = OUTPUT_FORMAT_PNG) -> str:
        if not os.path.isdir(IMAGE_DIR):
            os.mkdir(IMAGE_DIR)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        extension = ".gif" if output_format == OUTPUT_FORMAT_GIF else ".png"
        image_path = os.path.join(
            IMAGE_DIR,
            f"generated_image_{timestamp}{extension}",
        )

        generated_image = base64.b64decode(image_b64)
        with open(image_path, "wb") as image_file:
            image_file.write(generated_image)

        return image_path

    def save_resized_image(self, image_path: str, ratio: float = 0.5) -> str:
        with Image.open(image_path) as image:
            image.seek(0)
            width, height = image.size
            new_width = max(1, int(width * ratio))
            new_height = max(1, int(height * ratio))
            frame = image.convert("RGBA") if image.mode != "RGB" else image.copy()
            resized_img = frame.resize(
                (new_width, new_height),
                Image.Resampling.LANCZOS,
            )

        file_name, _ = os.path.splitext(image_path)
        new_file_path = f"{file_name}_thumbnail.png"
        resized_img.save(new_file_path, format="PNG")
        return new_file_path

    def get_managed_image_path(self, filename: str) -> str | None:
        if (
            not isinstance(filename, str)
            or not filename
            or ":" in filename
            or os.path.basename(filename) != filename
        ):
            return None
        return os.path.join(IMAGE_DIR, filename)

    def read_session_image(self, session: Session, entry: SessionEntry) -> str:
        thumbnail_path = self.get_managed_image_path(entry.thumbnail_filename)
        try:
            if not thumbnail_path or not os.path.isfile(thumbnail_path):
                original_path = self.get_managed_image_path(entry.image_filename)
                if not original_path or not os.path.isfile(original_path):
                    return ""
                thumbnail_path = self.save_resized_image(original_path)
                entry.thumbnail_filename = os.path.basename(thumbnail_path)
                session.save_to_file()
            with open(thumbnail_path, "rb") as image_file:
                return base64.b64encode(image_file.read()).decode("ascii")
        except (OSError, ValueError, Image.DecompressionBombError):
            return ""

    def refresh_view(self, session: Session):
        if session:
            self.window.evaluate_js("clearContents()")
            session_name = session.session_name if session.session_name else APP_NAME
            self.window.evaluate_js(f"setSessionName({json.dumps(session_name)})")
            for entry in session.entries:
                entry_dict = entry.to_dict()
                self.add_input_image_previews(entry_dict)
                if entry.success:
                    entry_dict["image_base64"] = self.read_session_image(session, entry)
                self.window.evaluate_js(f"addEntry({json.dumps(entry_dict)})")
            self.window.evaluate_js(
                f"setSessionUsageHistory({json.dumps(session.get_usage_history())})"
            )

    # --------------------------------------------------------------------------
    # JavaScriptから呼び出されるAPI群
    # --------------------------------------------------------------------------

    def api_refresh_index_view(self):
        session = self.session_manager.get_current_session()
        if len(session.entries) > 0 or len(session.usage_history) > 0:
            self.refresh_view(session)

    def api_update_generation_options(self, options: dict) -> dict:
        try:
            resolved = self.resolve_generation_options(options)
            self.update_generation_options(resolved)
            return {
                "success": True,
                "size": resolved.size,
                "quality": resolved.quality,
                "output_format": resolved.output_format,
                "frame_count": resolved.frame_count,
                "frame_duration_ms": resolved.frame_duration_ms,
            }
        except (TypeError, ValueError) as e:
            return {"success": False, "error_info": str(e)}

    def api_register_input_image(self, image_data: dict) -> dict:
        try:
            return self.register_input_image(image_data)
        except Exception as e:
            return {"success": False, "error_info": str(e)}

    def api_set_input_image_mask(self, input_image_id: str, mask_base64: str) -> dict:
        try:
            return self.register_edit_mask(input_image_id, mask_base64)
        except Exception as e:
            return {"success": False, "error_info": str(e)}

    def api_prepare_image_edit(self, entry_id: int) -> dict:
        try:
            session = self.session_manager.get_current_session()
            entry = session.find_entry(entry_id)
            if entry is None:
                return {
                    "success": False,
                    "error_info": "編集元の画像が見つかりません。",
                }
            if getattr(entry, "output_format", OUTPUT_FORMAT_PNG) == OUTPUT_FORMAT_GIF:
                return {
                    "success": False,
                    "error_info": "アニメーションGIFを参照画像として再編集することはできません。",
                }

            image_filename = entry.image_filename
            if not image_filename:
                return {
                    "success": False,
                    "error_info": "編集元の画像ファイルが見つかりません。",
                }
            image_path = os.path.join(IMAGE_DIR, image_filename)
            if not os.path.exists(image_path):
                return {
                    "success": False,
                    "error_info": "編集元の画像ファイルが見つかりません。",
                }

            with open(image_path, "rb") as image_file:
                image_base64 = base64.b64encode(image_file.read()).decode("ascii")

            result = self.register_input_image({
                "filename": image_filename,
                "source": "generated",
                "mime_type": "image/png",
                "image_base64": image_base64,
            })
            result["source_entry_id"] = entry_id
            self._pending_input_images[result["input_image_id"]][
                "source_entry_id"
            ] = entry_id
            return result
        except Exception as e:
            return {"success": False, "error_info": str(e)}

    def api_release_input_image(self, input_image_id: str) -> dict:
        return {"success": self.release_input_image(input_image_id)}

    def api_get_pending_input_image_base64(self, input_image_id: str) -> str:
        pending_image = self._pending_input_images.get(input_image_id)
        if pending_image is None:
            return ""
        image_path = pending_image["path"]
        if not os.path.exists(image_path):
            return ""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    def api_get_pending_input_image_mask_base64(self, input_image_id: str) -> str:
        pending_image = self._pending_input_images.get(input_image_id)
        if pending_image is None:
            return ""
        mask_path = pending_image.get("mask_path", "")
        if not mask_path or not os.path.exists(mask_path):
            return ""
        with open(mask_path, "rb") as mask_file:
            return base64.b64encode(mask_file.read()).decode("utf-8")

    def api_gen_image(self, prompt: str, options: dict | None = None) -> dict:
        api_type = self.config.api_type
        model_name = self.config.model["id"]
        configured_size, configured_quality = self.config.get_model_param()
        generation_options = GenerationOptions(
            size=configured_size,
            quality=configured_quality,
            complexity=self.config.get_complexity(),
            output_format=OUTPUT_FORMAT_PNG,
        )
        pending_input_images = []
        try:
            model_name = self.config.get_model_name()
            generation_options = self.resolve_generation_options(options)
            pending_input_images = self.resolve_input_images(options)
            if (
                generation_options.output_format == OUTPUT_FORMAT_GIF
                and any(image.get("mask_path") for image in pending_input_images)
            ):
                raise ValueError(
                    "アニメーションGIFでは範囲指定編集を利用できません。"
                    "編集範囲を解除してから生成してください。"
                )
            if options is not None:
                self.update_generation_options(generation_options)
            image_b64, revised_prompt, elapsed_time, token_usage = self.gen_image(
                prompt,
                size=generation_options.size,
                quality=generation_options.quality,
                complexity=generation_options.complexity,
                input_image_paths=[
                    pending_input_image["path"]
                    for pending_input_image in pending_input_images
                ] or None,
                mask_path=(
                    pending_input_images[0].get("mask_path")
                    if pending_input_images else None
                ),
                output_format=generation_options.output_format,
                frame_count=generation_options.frame_count,
                frame_duration_ms=generation_options.frame_duration_ms,
            )
            cost_estimate = self.pricing.estimate(
                api_type,
                model_name,
                token_usage,
            )
            image_path = self.save_image(
                image_b64,
                generation_options.output_format,
            )
            image_filename = os.path.basename(image_path)
            thumbnail_path = self.save_resized_image(image_path)
            thumbnail_filename = os.path.basename(thumbnail_path)
            input_images = [
                self.persist_input_image(pending_input_image)
                for pending_input_image in pending_input_images
            ]
            entry = SessionEntry(
                prompt,
                revised_prompt,
                api_type,
                model_name,
                generation_options.size,
                generation_options.quality,
                True,
                elapsed_time,
                image_filename,
                thumbnail_filename,
                input_images=input_images,
                token_usage=token_usage,
                cost_estimate=cost_estimate,
                image_complexity=(
                    generation_options.complexity
                    if supports_complexity(self.config.model["id"])
                    else ""
                ),
                output_format=generation_options.output_format,
                frame_count=generation_options.frame_count,
                frame_duration_ms=generation_options.frame_duration_ms,
            )
            session = self.session_manager.get_current_session()
            session.add_entry(entry)
            session.save_to_file()
            ImageGenerationLogger.log(entry)
            entry_dict = entry.to_dict()
            if os.path.isfile(thumbnail_path):
                with open(thumbnail_path, "rb") as thumbnail_file:
                    entry_dict["image_base64"] = base64.b64encode(
                        thumbnail_file.read()
                    ).decode("ascii")
            else:
                entry_dict["image_base64"] = image_b64
            self.add_input_image_previews(entry_dict)
            for pending_input_image in pending_input_images:
                self.release_input_image(pending_input_image["id"])
            return entry_dict
        except openai.BadRequestError as e:
            input_images = []
            for pending_input_image in pending_input_images:
                try:
                    input_images.append(self.persist_input_image(pending_input_image))
                except OSError:
                    input_images.append({
                        "filename": "",
                        "thumbnail_filename": "",
                        "original_name": pending_input_image["original_name"],
                        "source": pending_input_image["source"],
                        "mime_type": pending_input_image["mime_type"],
                        "original_width": pending_input_image["original_width"],
                        "original_height": pending_input_image["original_height"],
                        "width": pending_input_image["width"],
                        "height": pending_input_image["height"],
                        "original_size_bytes": pending_input_image["original_size_bytes"],
                        "size_bytes": pending_input_image["size_bytes"],
                        "resized": pending_input_image["resized"],
                        "mask_filename": "",
                        "has_mask": bool(pending_input_image.get("mask_path")),
                    })
            entry = SessionEntry(
                prompt,
                "",
                api_type,
                model_name,
                generation_options.size,
                generation_options.quality,
                False,
                0.0,
                "",
                "",
                str(e),
                input_images=input_images,
                image_complexity=(
                    generation_options.complexity
                    if supports_complexity(self.config.model["id"])
                    else ""
                ),
                output_format=generation_options.output_format,
                frame_count=generation_options.frame_count,
                frame_duration_ms=generation_options.frame_duration_ms,
            )
            session = self.session_manager.get_current_session()
            session.add_entry(entry)
            session.save_to_file()
            ImageGenerationLogger.log(entry)
            entry_dict = entry.to_dict()
            self.add_input_image_previews(entry_dict)
            return entry_dict
        except KeyError as e:
            return {"error_info": f"環境変数 {e} が見つかりません。"}
        except Exception as e:
            return {"error_info": str(e)}

    def api_regenerate_image(self, entry_id: int, options: dict | None = None) -> dict:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        if entry is None:
            return {"error_info": "再作成する画像が見つかりません。"}
        if options is not None and not isinstance(options, dict):
            return {"error_info": "生成オプションの形式が正しくありません。"}

        # 入力欄で準備中の参照画像は再作成リクエストへ混ぜない。
        regeneration_options = dict(options or {})
        regeneration_options.pop("input_image_id", None)
        regeneration_options.pop("input_image_ids", None)
        regenerated_input_ids = []
        try:
            if len(entry.input_images) > self.MAX_INPUT_IMAGES:
                return {"error_info": f"入力画像は最大{self.MAX_INPUT_IMAGES}枚までです。"}

            for image_index, input_image in enumerate(entry.input_images):
                input_filename = input_image.get("filename", "")
                input_path = self.get_stored_input_image_path(input_filename)
                if not input_filename or not os.path.exists(input_path):
                    return {"error_info": "元の参照画像ファイルが見つかりません。"}

                with open(input_path, "rb") as image_file:
                    image_base64 = base64.b64encode(image_file.read()).decode("ascii")
                registered = self.register_input_image({
                    "filename": input_image.get("original_name") or input_filename,
                    "source": input_image.get("source", "clipboard"),
                    "mime_type": input_image.get("mime_type", "image/png"),
                    "image_base64": image_base64,
                })
                regenerated_input_ids.append(registered["input_image_id"])

                mask_filename = input_image.get("mask_filename", "")
                if image_index == 0 and mask_filename:
                    mask_path = self.get_stored_input_image_path(mask_filename)
                    if not os.path.exists(mask_path):
                        return {"error_info": "元の編集範囲マスクが見つかりません。"}
                    with open(mask_path, "rb") as mask_file:
                        mask_base64 = base64.b64encode(mask_file.read()).decode("ascii")
                    self.register_edit_mask(registered["input_image_id"], mask_base64)

            if regenerated_input_ids:
                regeneration_options["input_image_ids"] = regenerated_input_ids

            return self.api_gen_image(entry.prompt, regeneration_options)
        except Exception as e:
            return {"error_info": str(e)}
        finally:
            for regenerated_input_id in regenerated_input_ids:
                self.release_input_image(regenerated_input_id)

    def api_save_image(self, entry_id: int):
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        dst_path = self.window.open_file_dialog(entry.get_export_filename())
        if dst_path:
            src_path = os.path.join(IMAGE_DIR, entry.image_filename)
            shutil.copy2(src_path, dst_path)

    def api_save_input_image(self, entry_id: int, image_index: int) -> dict:
        input_image = self.get_session_input_image(entry_id, image_index)
        if input_image is None:
            return {
                "success": False,
                "canceled": False,
                "error_info": "保存する添付画像が見つかりません。",
            }

        input_filename = input_image.get("filename", "")
        source_path = self.get_stored_input_image_path(input_filename)
        if not input_filename or not os.path.isfile(source_path):
            return {
                "success": False,
                "canceled": False,
                "error_info": "添付画像ファイルが見つかりません。",
            }

        export_filename = os.path.basename(
            input_image.get("original_name") or input_filename
        )
        if not os.path.splitext(export_filename)[1]:
            export_filename += os.path.splitext(input_filename)[1]
        destination_path = self.window.open_file_dialog(export_filename)
        if not destination_path:
            return {"success": False, "canceled": True, "error_info": ""}

        try:
            shutil.copy2(source_path, destination_path)
            return {"success": True, "canceled": False, "error_info": ""}
        except (OSError, ValueError) as error:
            return {
                "success": False,
                "canceled": False,
                "error_info": f"添付画像を保存できませんでした。\n{error}",
            }

    @staticmethod
    def create_unique_export_path(directory: str, filename: str) -> str:
        destination_path = os.path.join(directory, filename)
        if not os.path.exists(destination_path):
            return destination_path

        base_name, extension = os.path.splitext(filename)
        number = 2
        while True:
            destination_path = os.path.join(
                directory,
                f"{base_name} ({number}){extension}",
            )
            if not os.path.exists(destination_path):
                return destination_path
            number += 1

    def api_export_session_images(self, target: str) -> dict:
        if target not in {"all", "favorites"}:
            return {
                "success": False,
                "canceled": False,
                "saved_count": 0,
                "skipped_count": 0,
                "error_info": "保存対象の指定が正しくありません。",
            }

        session = self.session_manager.get_current_session()
        entries = [
            entry
            for entry in session.entries
            if entry.success
            and entry.image_filename
            and (target == "all" or entry.favorite)
        ]
        if not entries:
            target_name = "お気に入り画像" if target == "favorites" else "画像"
            return {
                "success": False,
                "canceled": False,
                "saved_count": 0,
                "skipped_count": 0,
                "error_info": f"保存できる{target_name}がありません。",
            }

        destination_directory = self.window.open_folder_dialog()
        if not destination_directory:
            return {
                "success": False,
                "canceled": True,
                "saved_count": 0,
                "skipped_count": 0,
                "error_info": "",
            }
        if not os.path.isdir(destination_directory):
            return {
                "success": False,
                "canceled": False,
                "saved_count": 0,
                "skipped_count": len(entries),
                "error_info": "保存先フォルダーが見つかりません。",
            }

        saved_count = 0
        skipped_count = 0
        image_directory = os.path.abspath(IMAGE_DIR)
        for entry in entries:
            try:
                source_path = os.path.abspath(
                    os.path.join(image_directory, entry.image_filename)
                )
                if (
                    os.path.commonpath([image_directory, source_path])
                    != image_directory
                    or not os.path.isfile(source_path)
                ):
                    skipped_count += 1
                    continue

                export_filename = os.path.basename(entry.get_export_filename())
                if not export_filename:
                    skipped_count += 1
                    continue
                destination_path = self.create_unique_export_path(
                    destination_directory,
                    export_filename,
                )
                shutil.copy2(source_path, destination_path)
                saved_count += 1
            except (OSError, ValueError):
                skipped_count += 1

        if saved_count == 0:
            error_info = "画像を保存できませんでした。元画像と保存先を確認してください。"
        elif skipped_count:
            error_info = (
                f"{saved_count}枚を保存しました。"
                f"{skipped_count}枚は保存できませんでした。"
            )
        else:
            error_info = ""

        return {
            "success": saved_count > 0,
            "canceled": False,
            "saved_count": saved_count,
            "skipped_count": skipped_count,
            "error_info": error_info,
        }

    def api_copy_image(self, entry_id: int) -> dict:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        if entry is None or not entry.image_filename:
            return {"success": False, "error_info": "コピーする画像が見つかりません。"}

        image_path = os.path.join(IMAGE_DIR, entry.image_filename)
        if not os.path.exists(image_path):
            return {"success": False, "error_info": "画像ファイルが見つかりません。"}

        try:
            copy_image_to_clipboard(image_path)
            return {
                "success": True,
                "first_frame_only": (
                    getattr(entry, "output_format", OUTPUT_FORMAT_PNG)
                    == OUTPUT_FORMAT_GIF
                ),
            }
        except Exception as e:
            return {
                "success": False,
                "error_info": f"画像をクリップボードにコピーできませんでした。\n{e}",
            }

    def api_copy_input_image(self, entry_id: int, image_index: int) -> dict:
        input_image = self.get_session_input_image(entry_id, image_index)
        if input_image is None:
            return {"success": False, "error_info": "コピーする添付画像が見つかりません。"}

        input_filename = input_image.get("filename", "")
        image_path = self.get_stored_input_image_path(input_filename)
        if not input_filename or not os.path.isfile(image_path):
            return {"success": False, "error_info": "添付画像ファイルが見つかりません。"}

        try:
            copy_image_to_clipboard(image_path)
            return {"success": True}
        except Exception as error:
            return {
                "success": False,
                "error_info": f"添付画像をクリップボードにコピーできませんでした。\n{error}",
            }

    def api_get_image_base64(self, entry_id: int) -> str:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        image_path = os.path.join(IMAGE_DIR, entry.image_filename)
        if os.path.exists(image_path):
            with open(image_path, "rb") as image_file:
                image_b64 = base64.b64encode(image_file.read()).decode("utf-8")
                return image_b64
        else:
            return ""

    def api_get_input_image_base64(self, entry_id: int, image_index: int = 0) -> str:
        input_image = self.get_session_input_image(entry_id, image_index)
        if input_image is None:
            return ""
        input_filename = input_image.get("filename", "")
        input_path = self.get_stored_input_image_path(input_filename)
        if not input_filename or not os.path.exists(input_path):
            return ""
        with open(input_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    def api_prepare_input_image(self, entry_id: int, image_index: int) -> dict:
        try:
            input_image = self.get_session_input_image(entry_id, image_index)
            if input_image is None:
                return {
                    "success": False,
                    "error_info": "再利用する添付画像が見つかりません。",
                }

            input_filename = input_image.get("filename", "")
            image_path = self.get_stored_input_image_path(input_filename)
            if not input_filename or not os.path.isfile(image_path):
                return {
                    "success": False,
                    "error_info": "添付画像ファイルが見つかりません。",
                }

            with open(image_path, "rb") as image_file:
                image_base64 = base64.b64encode(image_file.read()).decode("ascii")
            return self.register_input_image({
                "filename": input_image.get("original_name") or input_filename,
                "source": input_image.get("source", "clipboard"),
                "mime_type": input_image.get("mime_type", "image/png"),
                "image_base64": image_base64,
            })
        except Exception as error:
            return {"success": False, "error_info": str(error)}

    def api_get_input_image_info(self, entry_id: int, image_index: int) -> dict:
        input_image = self.get_session_input_image(entry_id, image_index)
        if input_image is None:
            return {
                "success": False,
                "error_info": "情報を表示する添付画像が見つかりません。",
            }

        info = dict(input_image)
        info["success"] = True
        info["file_available"] = os.path.isfile(
            self.get_stored_input_image_path(input_image.get("filename", ""))
        )
        return info

    def api_get_image_info(self, entry_id: int) -> dict:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        return entry.to_dict()

    def api_set_favorite(self, entry_id: int, favorite: bool) -> dict:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        if entry is None or not entry.success:
            return {
                "success": False,
                "error_info": "お気に入りを変更する画像が見つかりません。",
            }

        previous_favorite = entry.favorite
        entry.favorite = bool(favorite)
        if not session.save_to_file():
            entry.favorite = previous_favorite
            return {
                "success": False,
                "error_info": "お気に入りを保存できませんでした。",
            }

        return {"success": True, "favorite": entry.favorite}

    @classmethod
    def normalize_image_name(cls, image_name: str) -> str:
        if not isinstance(image_name, str):
            raise ValueError("画像名を文字列で入力してください。")

        normalized_name = image_name.strip()
        for extension in (".png", ".gif"):
            if normalized_name.lower().endswith(extension):
                normalized_name = normalized_name[:-len(extension)].rstrip()
                break
        if not normalized_name:
            return ""
        if len(normalized_name) > cls.MAX_IMAGE_NAME_LENGTH:
            raise ValueError(
                f"画像名は{cls.MAX_IMAGE_NAME_LENGTH}文字以内で入力してください。"
            )
        if normalized_name.endswith("."):
            raise ValueError("画像名の末尾にピリオドは使用できません。")
        if any(
            character in cls.INVALID_IMAGE_NAME_CHARACTERS or ord(character) < 32
            for character in normalized_name
        ):
            raise ValueError('画像名に < > : " / \\ | ? * は使用できません。')

        first_component = normalized_name.split(".", 1)[0].upper()
        if first_component in cls.WINDOWS_RESERVED_NAMES:
            raise ValueError(f"「{normalized_name}」は画像名に使用できません。")
        return normalized_name

    @classmethod
    def create_unique_image_name(
        cls,
        session: Session,
        entry_id: int,
        image_name: str,
    ) -> str:
        used_names = {
            (
                entry.image_name
                or os.path.splitext(entry.image_filename)[0]
            ).casefold()
            for entry in session.entries
            if entry.id != entry_id and entry.success and entry.image_filename
        }
        if image_name.casefold() not in used_names:
            return image_name

        number = 2
        while True:
            suffix = f" ({number})"
            base_name = image_name[:cls.MAX_IMAGE_NAME_LENGTH - len(suffix)].rstrip()
            candidate = f"{base_name}{suffix}"
            if candidate.casefold() not in used_names:
                return candidate
            number += 1

    def api_set_image_name(self, entry_id: int, image_name: str) -> dict:
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        if entry is None or not entry.success:
            return {
                "success": False,
                "error_info": "名前を変更する画像が見つかりません。",
            }

        try:
            normalized_name = self.normalize_image_name(image_name)
        except ValueError as error:
            return {"success": False, "error_info": str(error)}

        unique_name = (
            self.create_unique_image_name(session, entry_id, normalized_name)
            if normalized_name
            else ""
        )
        previous_name = entry.image_name
        entry.image_name = unique_name
        if not session.save_to_file():
            entry.image_name = previous_name
            return {
                "success": False,
                "error_info": "画像名を保存できませんでした。",
            }

        return {
            "success": True,
            "image_name": entry.image_name,
            "adjusted": entry.image_name != normalized_name,
        }

    def api_list_sessions(self, offset: int = 0) -> dict:
        if type(offset) is not int or offset < 0:
            raise ValueError("セッション一覧の開始位置が不正です。")
        logfiles = self.session_manager.get_logfiles()[::-1]
        current = self.session_manager.get_current_session()
        sessions = []
        while offset < len(logfiles) and len(sessions) < self.SESSION_PAGE_SIZE:
            filename = logfiles[offset]
            offset += 1
            try:
                data = Session.read_log(filename)
                created_at = datetime.fromisoformat(data["created_at"])
                saved_at = datetime.fromisoformat(data["saved_at"])
                image_count = sum(
                    bool(entry.get("success") and entry.get("image_filename"))
                    for entry in data["entries"] if isinstance(entry, dict)
                )
            except (OSError, ValueError, KeyError, TypeError):
                continue
            sessions.append({
                "filename": filename,
                "name": data.get("session_name"),
                "created_at": created_at.isoformat(),
                "saved_at": saved_at.isoformat(),
                "image_count": image_count,
                "is_current": current is not None and filename == current.logfile_name,
            })
        return {"sessions": sessions, "next_offset": offset if offset < len(logfiles) else None}

    def api_get_session_previews(self, filename: str, limit: int = 3) -> list[str]:
        if type(limit) is not int or not 1 <= limit <= self.MAX_SESSION_PREVIEW_COUNT:
            raise ValueError("サムネイルの取得枚数が不正です。")
        session = self.session_manager.load_session(filename)
        if session is None:
            return []
        entries = (entry for entry in reversed(session.entries) if entry.success and entry.image_filename)
        previews = []
        for entry in sorted(entries, key=lambda entry: not entry.favorite):
            preview = self.get_session_preview(entry)
            if preview:
                previews.append(preview)
                if len(previews) == limit:
                    break
        return previews

    def get_session_preview(self, entry: SessionEntry) -> str:
        image_path = self.get_managed_image_path(entry.image_filename)
        if image_path is None:
            return ""
        cache_dir = os.path.join(IMAGE_DIR, SESSION_PREVIEW_FOLDER)
        cache_path = os.path.join(cache_dir, f"{entry.image_filename}.webp")
        source_paths = (self.get_managed_image_path(entry.thumbnail_filename), image_path)
        for source_path in source_paths:
            if source_path is None or not os.path.isfile(source_path):
                continue
            try:
                if os.stat(cache_path).st_mtime_ns >= os.stat(source_path).st_mtime_ns:
                    with open(cache_path, "rb") as cache_file:
                        return base64.b64encode(cache_file.read()).decode("ascii")
            except OSError:
                pass
            try:
                with Image.open(source_path) as image:
                    image.thumbnail((self.SESSION_PREVIEW_EDGE, self.SESSION_PREVIEW_EDGE), Image.Resampling.LANCZOS)
                    buffer = io.BytesIO()
                    image.save(buffer, format="WEBP", quality=75)
            except (OSError, ValueError, Image.DecompressionBombError):
                continue
            preview = buffer.getvalue()
            try:
                os.makedirs(cache_dir, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=cache_dir) as temp_dir:
                    temp_path = os.path.join(temp_dir, "preview.webp")
                    with open(temp_path, "wb") as cache_file:
                        cache_file.write(preview)
                    os.replace(temp_path, cache_path)
            except OSError:
                pass  # キャッシュに書き込めなくても一覧には表示する。
            return base64.b64encode(preview).decode("ascii")
        return ""

    def show_session(self, session: Session | None) -> bool:
        if session:
            self.window.set_window_title(session.logfile_name)
            self.refresh_view(session)
            return True
        return False

    def api_open_session(self, filename: str) -> bool:
        current = self.session_manager.get_current_session()
        if current is not None and current.logfile_name == filename:
            return True
        return self.show_session(self.session_manager.open_session(filename))

    def api_rename_session(self, filename: str, name: str) -> dict:
        if not isinstance(name, str):
            return {"success": False}
        name = name.strip()
        saved_at = self.session_manager.rename_saved_session(filename, name)
        if saved_at is None:
            return {"success": False}
        result = {"success": True, "name": name, "saved_at": saved_at.isoformat()}
        current = self.session_manager.get_current_session()
        if current is not None and current.logfile_name == filename:
            result["current_name"] = name or APP_NAME
        return result

    def api_prev_session(self):
        self.show_session(self.session_manager.previous_session())

    def api_next_session(self):
        self.show_session(self.session_manager.next_session())

    def api_new_session(self):
        self.show_session(self.session_manager.create_new_session())

    def api_delete_entry(self, entry_id: int):
        session = self.session_manager.get_current_session()
        entry = session.find_entry(entry_id)
        if entry:
            self.remove_entry_files(entry)
        session.remove_entry(entry_id)
        session.save_to_file()

    def api_delete_current_session(self):
        session = self.session_manager.get_current_session()
        for entry in session.entries:
            self.remove_entry_files(entry)
        session = self.session_manager.delete_current_session()
        self.refresh_view(session)

    def api_set_session_name(self, session_name: str):
        session = self.session_manager.get_current_session()
        if session:
            session.session_name = session_name
            session.save_to_file()
