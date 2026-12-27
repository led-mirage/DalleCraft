# DalleCraft
#
# Copyright (c) 2025-2026 led-mirage
# このソースコードは MITライセンス の下でライセンスされています。
# ライセンスの詳細については、このプロジェクトのLICENSEファイルを参照してください。

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from app_service import AppService
    from index_service import IndexService
    from config_service import ConfigService


class Api:
    def __init__(self, app_service: "AppService", index_service: "IndexService", config_service: "ConfigService"):
        self.app_service = app_service
        self.index_service = index_service
        self.config_service = config_service

    # --------------------------------------------------------------------------
    # AppService
    # --------------------------------------------------------------------------

    def api_get_app_info(self):
        return self.app_service.api_get_app_info()

    def api_get_config(self) -> dict:
        return self.app_service.api_get_config()

    # --------------------------------------------------------------------------
    # IndexService
    # --------------------------------------------------------------------------

    def api_refresh_index_view(self):
        return self.index_service.api_refresh_index_view()

    def api_gen_image(self, prompt: str, options: dict | None = None) -> dict:
        return self.index_service.api_gen_image(prompt, options)

    def api_regenerate_image(self, entry_id: int, options: dict | None = None) -> dict:
        return self.index_service.api_regenerate_image(entry_id, options)

    def api_update_generation_options(self, options: dict) -> dict:
        return self.index_service.api_update_generation_options(options)

    def api_register_input_image(self, image_data: dict) -> dict:
        return self.index_service.api_register_input_image(image_data)

    def api_prepare_image_edit(self, entry_id: int) -> dict:
        return self.index_service.api_prepare_image_edit(entry_id)

    def api_set_input_image_mask(
        self,
        input_image_id: str,
        mask_base64: str,
    ) -> dict:
        return self.index_service.api_set_input_image_mask(input_image_id, mask_base64)

    def api_release_input_image(self, input_image_id: str) -> dict:
        return self.index_service.api_release_input_image(input_image_id)

    def api_get_pending_input_image_base64(self, input_image_id: str) -> str:
        return self.index_service.api_get_pending_input_image_base64(input_image_id)

    def api_get_pending_input_image_mask_base64(self, input_image_id: str) -> str:
        return self.index_service.api_get_pending_input_image_mask_base64(input_image_id)

    def api_save_image(self, entry_id: int):
        return self.index_service.api_save_image(entry_id)

    def api_save_input_image(self, entry_id: int, image_index: int) -> dict:
        return self.index_service.api_save_input_image(entry_id, image_index)

    def api_export_session_images(self, target: str) -> dict:
        return self.index_service.api_export_session_images(target)

    def api_copy_image(self, entry_id: int) -> dict:
        return self.index_service.api_copy_image(entry_id)

    def api_copy_input_image(self, entry_id: int, image_index: int) -> dict:
        return self.index_service.api_copy_input_image(entry_id, image_index)

    def api_get_image_base64(self, entry_id: int) -> str:
        return self.index_service.api_get_image_base64(entry_id)

    def api_get_input_image_base64(self, entry_id: int, image_index: int = 0) -> str:
        return self.index_service.api_get_input_image_base64(entry_id, image_index)

    def api_prepare_input_image(self, entry_id: int, image_index: int) -> dict:
        return self.index_service.api_prepare_input_image(entry_id, image_index)

    def api_get_input_image_info(self, entry_id: int, image_index: int) -> dict:
        return self.index_service.api_get_input_image_info(entry_id, image_index)

    def api_get_image_info(self, entry_id: int) -> dict:
        return self.index_service.api_get_image_info(entry_id)

    def api_set_favorite(self, entry_id: int, favorite: bool) -> dict:
        return self.index_service.api_set_favorite(entry_id, favorite)

    def api_set_image_name(self, entry_id: int, image_name: str) -> dict:
        return self.index_service.api_set_image_name(entry_id, image_name)

    def api_list_sessions(self, offset: int = 0) -> dict:
        return self.index_service.api_list_sessions(offset)

    def api_get_session_previews(self, filename: str, limit: int = 3) -> list[str]:
        return self.index_service.api_get_session_previews(filename, limit)

    def api_open_session(self, filename: str) -> bool:
        return self.index_service.api_open_session(filename)

    def api_rename_session(self, filename: str, name: str) -> dict:
        return self.index_service.api_rename_session(filename, name)

    def api_prev_session(self):
        return self.index_service.api_prev_session()

    def api_next_session(self):
        return self.index_service.api_next_session()

    def api_new_session(self):
        return self.index_service.api_new_session()

    def api_delete_entry(self, entry_id: int):
        return self.index_service.api_delete_entry(entry_id)

    def api_delete_current_session(self):
        return self.index_service.api_delete_current_session()

    def api_set_session_name(self, session_name: str):
        return self.index_service.api_set_session_name(session_name)

    # --------------------------------------------------------------------------
    # ConfigService
    # --------------------------------------------------------------------------

    def api_open_config(self, prompt: str):
        return self.config_service.api_open_config(prompt)

    def api_take_prompt_draft(self) -> str | None:
        return self.config_service.api_take_prompt_draft()

    def api_cancel_config(self):
        return self.config_service.api_cancel_config()

    def api_set_session_history_columns(self, columns: int) -> bool:
        return self.config_service.api_set_session_history_columns(columns)

    def api_submit_config(self, config_dict: dict):
        return self.config_service.api_submit_config(config_dict)
