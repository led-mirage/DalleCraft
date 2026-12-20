import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from session import Session, SessionEntry


class SessionEntryTest(unittest.TestCase):
    def create_entry_data(self):
        return {
            "id": 1,
            "timestamp": datetime.now().isoformat(),
            "prompt": "test",
            "revised_prompt": "",
            "api_type": "openai",
            "model_name": "gpt-image-2.5-flare",
            "image_size": "1024x1024",
            "image_quality": "high",
            "success": True,
            "elapsed_time": 1.0,
            "image_filename": "generated.png",
            "thumbnail_filename": "generated_thumbnail.png",
            "error_info": None,
        }

    def test_loads_legacy_entry_without_input_images(self):
        entry = SessionEntry.from_dict(self.create_entry_data())

        self.assertEqual([], entry.input_images)
        self.assertEqual({}, entry.token_usage)
        self.assertIsNone(entry.cost_estimate)
        self.assertFalse(entry.favorite)
        self.assertEqual("", entry.image_name)
        self.assertEqual("", entry.image_complexity)
        self.assertEqual("png", entry.output_format)
        self.assertEqual("image/png", entry.to_dict()["mime_type"])

    def test_round_trips_image_complexity(self):
        data = self.create_entry_data()
        data["image_complexity"] = "medium"

        entry = SessionEntry.from_dict(data)

        self.assertEqual("medium", entry.image_complexity)
        self.assertEqual("medium", entry.to_dict()["image_complexity"])

    def test_round_trips_favorite(self):
        data = self.create_entry_data()
        data["favorite"] = True

        entry = SessionEntry.from_dict(data)

        self.assertTrue(entry.favorite)
        self.assertTrue(entry.to_dict()["favorite"])

    def test_round_trips_animated_gif_settings(self):
        data = self.create_entry_data()
        data.update({
            "image_filename": "generated.gif",
            "output_format": "gif",
            "frame_count": 9,
            "frame_duration_ms": 200,
        })

        entry = SessionEntry.from_dict(data)
        serialized = entry.to_dict()

        self.assertEqual("gif", entry.output_format)
        self.assertEqual("image/gif", serialized["mime_type"])
        self.assertEqual(9, serialized["frame_count"])
        self.assertEqual(200, serialized["frame_duration_ms"])

    def test_round_trips_image_name_and_builds_export_filename(self):
        data = self.create_entry_data()
        data["image_name"] = "夕焼けの海"

        entry = SessionEntry.from_dict(data)

        self.assertEqual("夕焼けの海", entry.image_name)
        self.assertEqual("夕焼けの海", entry.to_dict()["image_name"])
        self.assertEqual("夕焼けの海.png", entry.get_export_filename())

    def test_uses_internal_filename_when_image_name_is_empty(self):
        entry = SessionEntry.from_dict(self.create_entry_data())

        self.assertEqual("generated.png", entry.get_export_filename())

    def test_round_trips_input_image_metadata(self):
        data = self.create_entry_data()
        data["input_images"] = [{
            "filename": "input.png",
            "thumbnail_filename": "input_thumbnail.png",
            "original_name": "pasted-image.png",
            "source": "clipboard",
            "mime_type": "image/png",
            "original_width": 3000,
            "original_height": 300,
            "width": 2048,
            "height": 205,
            "original_size_bytes": 25000000,
            "size_bytes": 1200000,
            "resized": True,
        }]

        entry = SessionEntry.from_dict(data)
        serialized = entry.to_dict()

        self.assertEqual(data["input_images"], serialized["input_images"])

    def test_round_trips_token_usage_and_cost_estimate(self):
        data = self.create_entry_data()
        data["token_usage"] = {
            "input_tokens": 10,
            "output_tokens": 1000,
            "total_tokens": 1010,
            "input_tokens_details": {
                "text_tokens": 10,
                "image_tokens": 0,
            },
        }
        data["cost_estimate"] = {
            "currency": "USD",
            "amount": 0.03005,
            "tokens_per_price_unit": 1000000,
            "rates": {
                "text_input": 5.0,
                "image_input": 8.0,
                "image_output": 30.0,
            },
        }

        serialized = SessionEntry.from_dict(data).to_dict()

        self.assertEqual(data["token_usage"], serialized["token_usage"])
        self.assertEqual(data["cost_estimate"], serialized["cost_estimate"])


class SessionTest(unittest.TestCase):
    def create_entry(self):
        return SessionEntry(
            prompt="test",
            revised_prompt="",
            api_type="openai",
            model_name="gpt-image-2.5-flare",
            image_size="1024x1024",
            image_quality="high",
            success=True,
            elapsed_time=1.0,
            image_filename="generated.png",
            thumbnail_filename="generated_thumbnail.png",
            token_usage={"total_tokens": 1010},
            cost_estimate={"currency": "USD", "amount": 0.03},
        )

    def test_usage_history_survives_entry_removal_and_reload(self):
        session = Session()
        entry = self.create_entry()
        session.add_entry(entry)
        session.remove_entry(entry.id)

        self.assertEqual([], session.entries)
        self.assertEqual(1010, session.usage_history[0]["token_usage"]["total_tokens"])
        self.assertEqual(0.03, session.usage_history[0]["cost_estimate"]["amount"])

        with tempfile.TemporaryDirectory() as log_dir:
            with patch("session.LOG_DIR", log_dir):
                self.assertTrue(session.save_to_file())
                loaded = Session.load_from_file(session.logfile_name)

        self.assertEqual([], loaded.entries)
        self.assertEqual(session.usage_history, loaded.usage_history)

    def test_loads_legacy_session_usage_history_from_entries(self):
        entry = self.create_entry()
        entry.id = 1
        now = datetime.now().isoformat()
        data = {
            "version": Session.FILE_VERSION,
            "session_name": "legacy",
            "created_at": now,
            "saved_at": now,
            "next_entry_id": 2,
            "entries": [entry.to_dict()],
        }

        with tempfile.TemporaryDirectory() as log_dir:
            filename = "Session_legacy.json"
            Path(log_dir, filename).write_text(
                json.dumps(data),
                encoding="utf-8",
            )
            with patch("session.LOG_DIR", log_dir):
                loaded = Session.load_from_file(filename)

        self.assertEqual(
            [Session.create_usage_record(loaded.entries[0])],
            loaded.usage_history,
        )


if __name__ == "__main__":
    unittest.main()
