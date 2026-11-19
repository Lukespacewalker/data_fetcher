from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile


@dataclass(frozen=True)
class ConnectionSettings:
    mysqlAddress: str = ""
    port: str = "3306"
    username: str = ""
    password: str = ""
    database: str = ""

    def validation_error(self) -> str:
        if not all((self.mysqlAddress, self.username, self.database)):
            return "กรอกที่อยู่เซิร์ฟเวอร์ ชื่อฐานข้อมูล และชื่อผู้ใช้ให้ครบ"
        if not self.port.isascii() or not self.port.isdecimal() or len(self.port) > 5:
            return "กรอกหมายเลขพอร์ตระหว่าง 1 ถึง 65535"
        if not 1 <= int(self.port) <= 65535:
            return "กรอกหมายเลขพอร์ตระหว่าง 1 ถึง 65535"
        return ""

    @classmethod
    def load(cls, path: Path) -> ConnectionSettings:
        try:
            with path.open(encoding="utf-8-sig") as source:
                data = json.load(source)
        except FileNotFoundError:
            return cls()
        if not isinstance(data, dict):
            raise ValueError("Connection settings must be a JSON object")
        defaults = asdict(cls())
        for key, default in defaults.items():
            value = data.get(key, default)
            if key == "port" and type(value) is int:
                value = str(value)
            if not isinstance(value, str):
                raise ValueError("Invalid connection settings value")
            defaults[key] = value
        return cls(**defaults)

    def save(self, path: Path) -> None:
        payload = (json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        target = QSaveFile(str(path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        if target.write(payload) != len(payload):
            target.cancelWriting()
            raise OSError(target.errorString())
        if not target.commit():
            raise OSError(target.errorString())
