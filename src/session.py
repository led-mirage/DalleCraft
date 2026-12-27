# DalleCraft
#
# Copyright (c) 2025-2026 led-mirage
# このソースコードは MITライセンス の下でライセンスされています。
# ライセンスの詳細については、このプロジェクトのLICENSEファイルを参照してください。

import json
import os
import tempfile
from datetime import datetime

LOG_DIR = "logs"


class SessionEntry:
    def __init__(self, prompt, revised_prompt, api_type, model_name, image_size, image_quality, success, elapsed_time, image_filename, thumbnail_filename, error_info=None, timestamp=None, input_images=None, token_usage=None, cost_estimate=None, favorite=False, image_name="", image_complexity="", output_format="png", frame_count=None, frame_duration_ms=None):
        self.id = 0
        self.timestamp = datetime.now() if timestamp is None else timestamp
        self.prompt = prompt
        self.revised_prompt = revised_prompt
        self.api_type = api_type
        self.model_name = model_name
        self.image_size = image_size
        self.image_quality = image_quality
        self.image_complexity = image_complexity
        self.success = success
        self.elapsed_time = elapsed_time
        self.image_filename = image_filename
        self.thumbnail_filename = thumbnail_filename
        self.error_info = error_info
        self.input_images = [] if input_images is None else input_images
        self.token_usage = {} if token_usage is None else token_usage
        self.cost_estimate = cost_estimate
        self.favorite = bool(favorite)
        self.image_name = image_name
        self.output_format = "gif" if output_format == "gif" else "png"
        self.frame_count = frame_count if self.output_format == "gif" else None
        self.frame_duration_ms = (
            frame_duration_ms if self.output_format == "gif" else None
        )

    def get_export_filename(self) -> str:
        if not self.image_name:
            return self.image_filename
        extension = os.path.splitext(self.image_filename)[1] or ".png"
        return f"{self.image_name}{extension}"

    def to_dict(self):
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "prompt": self.prompt,
            "revised_prompt": self.revised_prompt,
            "api_type": self.api_type,
            "model_name": self.model_name,
            "image_size": self.image_size,
            "image_quality": self.image_quality,
            "image_complexity": self.image_complexity,
            "output_format": self.output_format,
            "mime_type": "image/gif" if self.output_format == "gif" else "image/png",
            "frame_count": self.frame_count,
            "frame_duration_ms": self.frame_duration_ms,
            "success": self.success,
            "elapsed_time": self.elapsed_time,
            "image_filename": self.image_filename,
            "thumbnail_filename": self.thumbnail_filename,
            "input_images": [dict(image) for image in self.input_images],
            "token_usage": dict(self.token_usage),
            "cost_estimate": (
                None if self.cost_estimate is None else dict(self.cost_estimate)
            ),
            "favorite": self.favorite,
            "image_name": self.image_name,
            "error_info": self.error_info
        }

    @classmethod
    def from_dict(cls, data):
        entry = cls(
            prompt=data["prompt"],
            revised_prompt=data["revised_prompt"],
            api_type=data.get("api_type", ""),
            model_name=data.get("model_name", ""),
            image_size=data.get("image_size", ""),
            image_quality=data.get("image_quality", ""),
            image_complexity=data.get("image_complexity", ""),
            success=data["success"],
            elapsed_time=data.get("elapsed_time", 0.0),
            image_filename=data.get("image_filename", ""),
            thumbnail_filename=data.get("thumbnail_filename", ""),
            error_info=data["error_info"],
            input_images=data.get("input_images", []),
            token_usage=data.get("token_usage", {}),
            cost_estimate=data.get("cost_estimate"),
            favorite=data.get("favorite", False),
            image_name=data.get("image_name", ""),
            output_format=data.get("output_format", "png"),
            frame_count=data.get("frame_count"),
            frame_duration_ms=data.get("frame_duration_ms"),
        )
        entry.id = data.get("id", 0)
        entry.timestamp = datetime.fromisoformat(data["timestamp"])
        return entry


class Session:
    FILE_VERSION = "1.0"

    def __init__(self):
        self.session_name: str = ""
        self.entries: list[SessionEntry] = []
        self.usage_history: list[dict] = []
        self.created_at: datetime = datetime.now()
        self.saved_at: datetime = None
        self.logfile_name: str = f"Session_{self.created_at.strftime('%Y%m%d_%H%M%S')}.json"
        self.next_entry_id: int = 1

    def find_entry(self, entry_id: int) -> SessionEntry | None:
        for entry in self.entries:
            if entry.id == entry_id:
                return entry
        return None

    def add_entry(self, entry: SessionEntry):
        entry.id = self.next_entry_id
        self.next_entry_id += 1
        self.entries.append(entry)
        self.usage_history.append(self.create_usage_record(entry))

    @staticmethod
    def create_usage_record(entry: SessionEntry) -> dict:
        return {
            "id": entry.id,
            "success": entry.success,
            "token_usage": dict(entry.token_usage),
            "cost_estimate": (
                None if entry.cost_estimate is None else dict(entry.cost_estimate)
            ),
        }

    def get_usage_history(self) -> list[dict]:
        return [
            {
                "id": record["id"],
                "success": bool(record.get("success", True)),
                "token_usage": dict(record.get("token_usage") or {}),
                "cost_estimate": (
                    None
                    if record.get("cost_estimate") is None
                    else dict(record["cost_estimate"])
                ),
            }
            for record in self.usage_history
        ]

    def remove_entry(self, entry_id: int):
        entry = self.find_entry(entry_id)
        if entry is not None:
            self.entries.remove(entry)

    def save_to_file(self) -> bool:
        self.saved_at = datetime.now()
        data = {
            "version": self.FILE_VERSION,
            "session_name": self.session_name,
            "created_at": self.created_at.isoformat(),
            "saved_at": self.saved_at.isoformat(),
            "next_entry_id": self.next_entry_id,
            "entries": [entry.to_dict() for entry in self.entries],
            "usage_history": self.get_usage_history(),
        }

        try:
            if not os.path.isdir(LOG_DIR):
                os.mkdir(LOG_DIR)

            path = os.path.join(LOG_DIR, self.logfile_name)
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"ファイル保存エラー: {str(e)}")
            return False

    @staticmethod
    def read_log(filename: str) -> dict:
        path = os.path.join(LOG_DIR, filename)
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)

    @classmethod
    def load_from_file(cls, filename: str) -> "Session | None":
        try:
            data = cls.read_log(filename)

            # バージョンチェック
            file_version = data.get("version", "unknown")
            if file_version != cls.FILE_VERSION:
                print(f"警告: ファイルバージョンが異なります (ファイル: {file_version}, 現行: {cls.FILE_VERSION})")
                # ここに必要に応じてバージョン互換性のための変換処理を追加

            session = cls()
            session.logfile_name = filename
            session.session_name = data["session_name"]
            session.created_at = datetime.fromisoformat(data["created_at"])
            session.saved_at = datetime.fromisoformat(data["saved_at"])
            session.next_entry_id = data["next_entry_id"]

            # エントリの読み込み
            for entry_data in data["entries"]:
                entry = SessionEntry.from_dict(entry_data)
                session.entries.append(entry)

            usage_history = data.get("usage_history")
            if isinstance(usage_history, list):
                session.usage_history = [
                    {
                        "id": record["id"],
                        "success": bool(record.get("success", True)),
                        "token_usage": dict(record.get("token_usage") or {}),
                        "cost_estimate": (
                            None
                            if record.get("cost_estimate") is None
                            else dict(record["cost_estimate"])
                        ),
                    }
                    for record in usage_history
                    if isinstance(record, dict) and "id" in record
                ]
            else:
                # 旧形式のセッションは、現在残っているエントリーから利用履歴を補完する。
                session.usage_history = [
                    session.create_usage_record(entry)
                    for entry in session.entries
                ]

            return session

        except json.JSONDecodeError:
            print("JSONデコードエラー: ファイル形式が正しくありません")
            return None
        except Exception as e:
            print(f"ファイル読み込みエラー: {str(e)}")
            return None


class SessionManager:
    def __init__(self):
        self.current_session: Session = None

    def create_new_session(self) -> Session:
        self.current_session = Session()
        return self.current_session

    def get_current_session(self) -> Session:
        return self.current_session

    @staticmethod
    def is_session_filename(filename: str) -> bool:
        return (
            isinstance(filename, str)
            and filename.startswith("Session_")
            and filename.endswith(".json")
            and os.path.basename(filename) == filename
            and ":" not in filename
        )

    def load_session(self, filename: str) -> Session | None:
        if not self.is_session_filename(filename):
            return None
        return Session.load_from_file(filename)

    def rename_saved_session(self, filename: str, name: str) -> datetime | None:
        if not self.is_session_filename(filename):
            return None
        try:
            data = Session.read_log(filename)
            if not isinstance(data, dict) or "session_name" not in data:
                return None
            saved_at = datetime.now()
            data["session_name"] = name
            data["saved_at"] = saved_at.isoformat()
            with tempfile.TemporaryDirectory(dir=LOG_DIR, ignore_cleanup_errors=True) as temp_dir:
                temp_path = os.path.join(temp_dir, filename)
                with open(temp_path, "w", encoding="utf-8") as file:
                    json.dump(data, file, ensure_ascii=False, indent=2)
                os.replace(temp_path, os.path.join(LOG_DIR, filename))
        except (OSError, ValueError):
            return None

        current = self.current_session
        if current is not None and current.logfile_name == filename:
            current.session_name = name
            current.saved_at = saved_at
        return saved_at

    def open_session(self, filename: str) -> Session | None:
        session = self.load_session(filename)
        if session is not None:
            self.current_session = session
        return session

    def next_session(self) -> Session | None:
        logfiles = self.get_logfiles()
        if self.current_session.logfile_name in logfiles:
            index = logfiles.index(self.current_session.logfile_name)
            if index < len(logfiles) - 1:
                return self.open_session(logfiles[index + 1])
            else:
                return None
        else:
            return None

    def previous_session(self) -> Session | None:
        logfiles = self.get_logfiles()
        if self.current_session.logfile_name in logfiles:
            index = logfiles.index(self.current_session.logfile_name)
            if index > 0:
                return self.open_session(logfiles[index - 1])
            else:
                return None
        else:
            if len(logfiles) > 0:
                return self.open_session(logfiles[-1])
            else:
                return None

    def delete_current_session(self) -> Session:
        if self.current_session is not None:
            log_path = os.path.join(LOG_DIR, self.current_session.logfile_name)
            if os.path.exists(log_path):
                os.remove(log_path)
            self.current_session = self.create_new_session()
        return self.current_session

    def get_logfiles(self) -> list[str]:
        if not os.path.isdir(LOG_DIR):
            return []
        files = os.listdir(LOG_DIR)
        files = [f for f in files if f.startswith("Session_") and f.endswith(".json")]
        files_sorted = sorted(files, key=lambda x: os.path.getmtime(os.path.join(LOG_DIR, x)), reverse=False)
        return files_sorted
