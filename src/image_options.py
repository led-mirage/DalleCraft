# DalleCraft
#
# Copyright (c) 2025-2026 led-mirage
# このソースコードは MITライセンス の下でライセンスされています。
# ライセンスの詳細については、このプロジェクトのLICENSEファイルを参照してください。

import re


DEFAULT_IMAGE_SIZE_PRESETS = (
    "auto",
    "1024x1024",
    "1536x1024",
    "1024x1536",
    "1792x1008",
    "1008x1792",
    "1920x1280",
    "1280x1920",
    "2048x1152",
    "1152x2048",
)

MIN_IMAGE_PIXELS = 655_360
MAX_IMAGE_PIXELS = 8_294_400
MAX_IMAGE_EDGE = 3840

OUTPUT_FORMAT_PNG = "png"
OUTPUT_FORMAT_GIF = "gif"
SUPPORTED_OUTPUT_FORMATS = (OUTPUT_FORMAT_PNG, OUTPUT_FORMAT_GIF)

DEFAULT_GIF_FRAME_COUNT = 9
MIN_GIF_FRAME_COUNT = 2
MAX_GIF_FRAME_COUNT = 16
DEFAULT_GIF_FRAME_DURATION_MS = 200
MIN_GIF_FRAME_DURATION_MS = 20
MAX_GIF_FRAME_DURATION_MS = 2000
GIF_FRAME_DURATION_STEP_MS = 10

_IMAGE_SIZE_PATTERN = re.compile(r"^(\d+)x(\d+)$")


def normalize_image_size(value) -> str | None:
    if not isinstance(value, str):
        return None

    normalized = "".join(value.strip().lower().replace("×", "x").split())
    if normalized == "auto":
        return normalized

    match = _IMAGE_SIZE_PATTERN.fullmatch(normalized)
    if match is None:
        return None

    width, height = map(int, match.groups())
    if width % 16 != 0 or height % 16 != 0:
        return None
    if max(width, height) > MAX_IMAGE_EDGE:
        return None
    if max(width, height) > min(width, height) * 3:
        return None

    pixels = width * height
    if not MIN_IMAGE_PIXELS <= pixels <= MAX_IMAGE_PIXELS:
        return None
    return normalized


def normalize_image_size_presets(values) -> list[str]:
    if not isinstance(values, (list, tuple)):
        values = DEFAULT_IMAGE_SIZE_PRESETS

    presets = []
    for value in values:
        normalized = normalize_image_size(value)
        if normalized is not None and normalized not in presets:
            presets.append(normalized)
    return presets or ["auto"]


def normalize_output_format(value) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip().lower()
    return normalized if normalized in SUPPORTED_OUTPUT_FORMATS else None


def normalize_gif_frame_count(value) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        normalized = int(value)
    except (TypeError, ValueError):
        return None
    if not MIN_GIF_FRAME_COUNT <= normalized <= MAX_GIF_FRAME_COUNT:
        return None
    return normalized


def normalize_gif_frame_duration_ms(value) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        normalized = int(value)
    except (TypeError, ValueError):
        return None
    if not MIN_GIF_FRAME_DURATION_MS <= normalized <= MAX_GIF_FRAME_DURATION_MS:
        return None
    if normalized % GIF_FRAME_DURATION_STEP_MS != 0:
        return None
    return normalized
