import re
import unittest
from html.parser import HTMLParser
from pathlib import Path


class _IdCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, _tag, attrs):
        self.ids.update(value for key, value in attrs if key == "id")


class ConfigHtmlTest(unittest.TestCase):
    def test_javascript_references_existing_elements(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "config.html"
        ).read_text(encoding="utf-8")
        parser = _IdCollector()
        parser.feed(source)
        references = set(re.findall(r'getElementById\("([^"]+)"\)', source))

        self.assertEqual(references - parser.ids, set())

    def test_builds_image_size_options_from_config(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "config.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="image-size-options"', source)
        self.assertIn('src="js/image-size.js"', source)
        self.assertIn("populateImageSizeRadios(", source)
        self.assertIn("config.model.size_presets", source)

    def test_lists_gpt_image_2_5_and_2_6_models(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "config.html"
        ).read_text(encoding="utf-8")

        for model_id in (
            "gpt-image-2.6-flare",
            "gpt-image-2.6-sunburst",
            "gpt-image-2.5-flare",
            "gpt-image-2.5-sunburst",
        ):
            self.assertIn(f'value="{model_id}"', source)
        self.assertIn('name="imageComplexity"', source)
        self.assertIn("生成前の計画量", source)
        self.assertIn("config.foundry.deployments", source)

class IndexHtmlTest(unittest.TestCase):
    def test_quick_setting_elements_exist(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")
        parser = _IdCollector()
        parser.feed(source)

        self.assertIn("quick-image-size", parser.ids)
        self.assertIn("quick-image-quality", parser.ids)
        self.assertIn("quick-output-format", parser.ids)
        self.assertIn("quick-gif-frame-count", parser.ids)
        self.assertIn("quick-gif-frame-duration", parser.ids)
        self.assertIn("quick-gif-duration", parser.ids)
        self.assertNotIn("quick-image-complexity", parser.ids)
        self.assertIn("image-info-complexity", parser.ids)
        self.assertIn("current-api-type", parser.ids)
        self.assertIn("session-cost-estimate", parser.ids)
        self.assertIn("prompt-input-container", parser.ids)
        self.assertIn("input-image-previews", parser.ids)

    def test_switches_quick_settings_for_animated_gif(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")
        stylesheet = (
            Path(__file__).parents[1] / "src" / "html" / "css" / "style.css"
        ).read_text(encoding="utf-8")

        self.assertIn('modelConfig.id.startsWith("gpt-image-2.6-")', source)
        self.assertIn('activeQuickOutputFormat === "gif"', source)
        self.assertIn('output_format: outputFormat', source)
        self.assertIn('options.frame_count', source)
        self.assertIn('options.frame_duration_ms', source)
        self.assertIn('document.getElementById("quick-image-size-group").hidden', source)
        self.assertIn('document.getElementById("quick-gif-settings").hidden', source)
        self.assertRegex(
            stylesheet,
            r"\.quick-setting-group\[hidden\]\s*\{\s*display:\s*none;\s*\}",
        )
        self.assertIn('img.dataset.outputFormat = entry.output_format || "png"', source)
        self.assertIn('gifBadge.className = "gif-badge"', source)
        self.assertIn('image.has_mask && !isGifOutputSelected()', source)

    def test_builds_image_size_options_from_config(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('src="js/image-size.js"', source)
        self.assertIn("populateImageSizeSelect(sizeSelect, sizePresets, size)", source)
        self.assertIn("modelConfig.size_presets", source)

    def test_formats_image_size_labels_dynamically(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "js" / "image-size.js"
        ).read_text(encoding="utf-8")

        self.assertIn("function formatImageSizeLabel(size)", source)
        self.assertIn('width > height ? "横長" : "縦長"', source)
        self.assertIn("imageSizeGreatestCommonDivisor(width, height)", source)

    def test_quick_quality_labels_are_english(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        for label in ("Auto", "Low", "Medium", "High", "XHigh", "Max"):
            self.assertRegex(source, rf'<option value="[^"]+">{label}</option>')

    def test_displays_current_api_type(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn("initCurrentApiType(config.api_type)", source)
        self.assertIn('openai: "OpenAI"', source)
        self.assertIn('foundry: "Microsoft Foundry"', source)

    def test_preserves_prompt_while_config_view_is_open(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn("pywebview.api.api_open_config(prompt)", source)
        self.assertIn("await pywebview.api.api_take_prompt_draft()", source)
        self.assertIn("prompt.value = promptDraft", source)
        self.assertIn("prompt.focus()", source)

    def test_supports_paste_and_drop_input_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('prompt.addEventListener("paste", handleInputImagePaste)', source)
        self.assertIn('container.addEventListener("drop", handleInputImageDrop)', source)
        self.assertIn("file.size >= 20 * 1024 * 1024", source)
        self.assertIn("result.resize_message", source)
        self.assertIn("const MAX_INPUT_IMAGES = 2", source)
        self.assertIn("options.input_image_ids", source)
        self.assertIn("inputImages.forEach((inputImage, imageIndex)", source)

    def test_supports_copying_generated_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="copy-image"', source)
        self.assertIn("pywebview.api.api_copy_image(cardId)", source)
        self.assertIn("画像をクリップボードにコピーしました", source)

    def test_groups_image_context_menu_commands(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")
        menu_source = source[
            source.index('menuContent += `<button id="copy-image"'):
            source.index('const menu = document.createElement("div")')
        ]

        command_ids = (
            "copy-image",
            "saveas",
            "rename-image",
            "edit-from-image",
            "masked-edit-from-image",
            "regenerate",
            "delete-card",
            "image-info",
        )
        command_positions = [menu_source.index(f'id="{command_id}"') for command_id in command_ids]

        self.assertEqual(command_positions, sorted(command_positions))
        self.assertEqual(menu_source.count('class="contextmenu-separator"'), 2)

    def test_supports_session_input_image_context_menu(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")
        parser = _IdCollector()
        parser.feed(source)

        for command_id in (
            "copy-input-image",
            "save-input-image",
            "reuse-input-image",
            "input-image-info",
        ):
            self.assertIn(f'id="{command_id}"', source)
        self.assertIn("showInputImageContextMenu(event, entryId, imageIndex)", source)
        self.assertIn("pywebview.api.api_copy_input_image(entryId, imageIndex)", source)
        self.assertIn("pywebview.api.api_save_input_image(entryId, imageIndex)", source)
        self.assertIn("pywebview.api.api_prepare_input_image(entryId, imageIndex)", source)
        self.assertIn("pywebview.api.api_get_input_image_info(entryId, imageIndex)", source)
        self.assertIn("pendingInputImages.push(result)", source)
        self.assertIn("input-image-info-modal", parser.ids)

    def test_supports_zooming_modal_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="image-modal-viewport"', source)
        self.assertIn('viewport.addEventListener("wheel"', source)
        self.assertIn('modalImg.addEventListener("mousedown"', source)
        self.assertIn('modalImg.addEventListener("dblclick"', source)
        self.assertIn("function clampImageModalPosition()", source)

    def test_navigates_between_generated_images_in_modal(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")
        parser = _IdCollector()
        parser.feed(source)

        self.assertIn("image-modal-prev", parser.ids)
        self.assertIn("image-modal-next", parser.ids)
        self.assertIn("function getImageModalNavigationItems()", source)
        self.assertIn("async function navigateImageModal(direction)", source)
        self.assertIn("updateImageModalNavigation();", source)
        self.assertIn('modalImg.dataset.kind !== "output"', source)
        self.assertIn("function updateImageModalNavigationHover(", source)
        self.assertIn("function updateImageModalNavigationGeometry()", source)
        self.assertIn("modalImg.getBoundingClientRect()", source)
        self.assertIn('event.key === "ArrowLeft"', source)
        self.assertIn('event.key === "ArrowRight"', source)
        self.assertIn("images.length <= 1", source)
        self.assertIn("% images.length", source)

    def test_regenerates_with_the_original_entry(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn("regenerateImage(parseInt(target.dataset.entryId))", source)
        self.assertIn("pywebview.api.api_regenerate_image(entryId, getQuickSettings())", source)

    def test_supports_favoriting_generated_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('favoriteButton.className = "favorite-button"', source)
        self.assertIn("updateFavoriteButton(favoriteButton, Boolean(entry.favorite))", source)
        self.assertIn("pywebview.api.api_set_favorite(entryId, favorite)", source)
        self.assertIn('button.setAttribute("aria-pressed"', source)

    def test_filters_session_to_favorite_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="favorites-filter-button"', source)
        self.assertIn("function toggleFavoritesFilter()", source)
        self.assertIn("function applyFavoritesFilter()", source)
        self.assertIn('card.classList.add("favorite-filter-visible")', source)
        self.assertIn('card.classList.toggle("favorite-filter-visible", isFavorite)', source)
        self.assertIn('card.classList.remove("favorite-filter-visible")', source)
        self.assertIn('!card.classList.contains("favorite-filter-visible")', source)

        clear_source = source[
            source.index("function clearContents()"):
            source.index("function setSessionName(name)")
        ]
        self.assertIn("setFavoritesFilter(false);", clear_source)

    def test_displays_modals_above_favorite_buttons(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "css" / "style.css"
        ).read_text(encoding="utf-8")
        modal_rule = re.search(r"\.modal-background\s*\{(.*?)\}", source, re.DOTALL)
        favorite_rule = re.search(r"\.favorite-button\s*\{(.*?)\}", source, re.DOTALL)

        self.assertIsNotNone(modal_rule)
        self.assertIsNotNone(favorite_rule)
        modal_z_index = int(re.search(r"z-index:\s*(\d+)", modal_rule.group(1)).group(1))
        favorite_z_index = int(
            re.search(r"z-index:\s*(\d+)", favorite_rule.group(1)).group(1)
        )
        self.assertGreater(modal_z_index, favorite_z_index)

    def test_supports_naming_generated_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="rename-image"', source)
        self.assertIn('id="rename-image"><i class="fa-regular fa-file"', source)
        self.assertIn('img.dataset.imageName = entry.image_name || ""', source)
        self.assertIn('imageName.className = "image-name"', source)
        self.assertIn("pywebview.api.api_set_image_name(entryId, imageName)", source)
        self.assertIn("updateImageName(entryId, result.image_name)", source)

    def test_supports_exporting_session_images(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="export-session-button"', source)
        self.assertIn('id="export-target-all"', source)
        self.assertIn('id="export-target-favorites"', source)
        self.assertIn("function openSessionExportDialog()", source)
        self.assertIn("pywebview.api.api_export_session_images(target)", source)
        self.assertIn("result.skipped_count > 0", source)

    def test_uses_generated_image_as_edit_reference(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="edit-from-image"', source)
        self.assertIn("prepareImageEdit(parseInt(target.dataset.entryId))", source)
        self.assertIn("pywebview.api.api_prepare_image_edit(entryId)", source)
        self.assertIn("pendingInputImages = [result]", source)
        self.assertIn('document.getElementById("prompt")', source)
        self.assertIn("prompt.focus()", source)

    def test_supports_brush_mask_editing(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="masked-edit-from-image"', source)
        self.assertIn('id="image-mask-canvas"', source)
        self.assertIn('id="image-mask-brush-size"', source)
        self.assertIn("handleImageMaskPointerDown", source)
        self.assertIn('event.button !== 0 && event.button !== 2', source)
        self.assertIn('erasing ? "destination-out" : "source-over"', source)
        self.assertIn("imageMaskCanvasHasSelection", source)
        self.assertIn('cursor.classList.toggle("erasing"', source)
        self.assertIn("右ドラッグ: 範囲を消去", source)
        self.assertIn('viewport.addEventListener("wheel"', source)
        self.assertIn('event.code === "Space"', source)
        self.assertIn("clearImageMaskSelection", source)
        self.assertIn("pywebview.api.api_set_input_image_mask", source)
        self.assertIn("pywebview.api.api_get_pending_input_image_mask_base64", source)
        self.assertIn("restoreImageMaskSelection", source)
        self.assertIn("openImageMaskEditor(image, true)", source)
        self.assertIn("image.source_entry_id === entryId", source)

    def test_opens_mask_editor_for_first_pending_input_image(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")
        stylesheet = (
            Path(__file__).parents[1] / "src" / "html" / "css" / "style.css"
        ).read_text(encoding="utf-8")

        self.assertIn('if (index === 0) {', source)
        self.assertIn('maskButton.className = "input-image-mask-button"', source)
        self.assertIn('await openImageMaskEditor(image, true)', source)
        self.assertIn("編集範囲は1枚目の画像に指定できます", source)
        self.assertIn(".input-image-preview-item .input-image-mask-button", stylesheet)

    def test_displays_token_usage_and_estimated_cost(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn('id="image-info-input-tokens"', source)
        self.assertIn('id="image-info-output-tokens"', source)
        self.assertIn('id="image-info-total-tokens"', source)
        self.assertIn('id="image-info-estimated-cost"', source)
        self.assertIn("info.token_usage || {}", source)
        self.assertIn("info.cost_estimate", source)

    def test_displays_session_cost_estimate(self):
        source = (
            Path(__file__).parents[1] / "src" / "html" / "index.html"
        ).read_text(encoding="utf-8")

        self.assertIn("const sessionCostEntries = new Map()", source)
        self.assertIn("function updateSessionCostEntry(entry)", source)
        self.assertIn("function renderSessionCostEstimate()", source)
        self.assertIn("updateSessionCostEntry(entry)", source)
        self.assertIn("function setSessionUsageHistory(usageHistory)", source)
        self.assertNotIn("removeSessionCostEntry(cardId)", source)
        self.assertIn("resetSessionCostEstimate()", source)
        self.assertIn("API料金概算: ${formatSessionCost(currency, amount, 3)}", source)
        self.assertIn('details.push(`料金集計: ${estimatedCount}件`)', source)
        self.assertIn('details.push(`削除済み画像: ${deletedImageCount}件`)', source)
        self.assertIn('details.push(`算出不可: ${unavailableCount}件`)', source)
        self.assertIn("renderSessionCostEstimate();", source)


if __name__ == "__main__":
    unittest.main()
