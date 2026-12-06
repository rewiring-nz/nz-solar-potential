"""Transfer a bounded, advisory VM source catalogue with an approved build log."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import zlib
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline_webui.common import web_dir, write_json_atomic

CHUNK = "SOURCE_CATALOG_CHUNK="
END = "SOURCE_CATALOG_END="
MAX_COMPRESSED = 2 * 1024 * 1024
MAX_JSON = 20 * 1024 * 1024


def snapshot(catalog: dict) -> dict:
    if not isinstance(catalog, dict) or catalog.get("version") != 1 or not isinstance(catalog.get("layers"), list):
        raise ValueError("Invalid source catalogue")
    layers = []
    for layer in catalog["layers"]:
        if not isinstance(layer, dict) or layer.get("group") != "source":
            continue
        if layer.get("representation") not in {"metadata", "footprint"}:
            continue
        if any(key in layer for key in ("url", "urls", "tiles")):
            continue
        layers.append(layer)
    result = {
        "version": 1, "layers": layers,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "availability": {"source": "developer", "local_cache": False},
        "warnings": [],
    }
    result["warnings"].append(
        f"Developer source footprints captured at {result['captured_at']} are a snapshot, "
        "not a live VM inventory or proof of valid-pixel coverage.")
    if catalog.get("warnings"):
        result["warnings"].append("The VM catalogue reported scan warnings; some source footprints may be missing.")
    validate(result)
    return result


def validate(value: object) -> dict:
    if (not isinstance(value, dict) or value.get("version") != 1
            or not isinstance(value.get("captured_at"), str)
            or value.get("availability") != {"source": "developer", "local_cache": False}
            or not isinstance(value.get("warnings"), list)
            or any(not isinstance(item, str) for item in value["warnings"])
            or not isinstance(value.get("layers"), list)):
        raise ValueError("Invalid Developer source catalogue")
    ids = set()
    for layer in value["layers"]:
        if (not isinstance(layer, dict) or layer.get("group") != "source"
                or not isinstance(layer.get("id"), str) or not layer["id"]
                or layer["id"] in ids or not isinstance(layer.get("label"), str)
                or any(key in layer for key in ("url", "urls", "tiles"))
                or layer.get("representation") not in {"metadata", "footprint"}):
            raise ValueError("Invalid Developer source layer")
        ids.add(layer["id"])
        if layer["representation"] == "metadata":
            if "data" in layer:
                raise ValueError("Invalid Developer metadata layer")
        else:
            data = layer.get("data")
            if (not isinstance(data, dict) or data.get("type") != "FeatureCollection"
                    or not isinstance(data.get("features"), list)):
                raise ValueError("Invalid Developer footprint layer")
    return value


def lines(catalog: dict) -> list[str]:
    return encode(snapshot(catalog), CHUNK, END)


def encode(value: dict, chunk_marker: str, end_marker: str) -> list[str]:
    raw = json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > MAX_JSON:
        raise ValueError("Developer source catalogue is too large")
    compressed = zlib.compress(raw)
    if len(compressed) > MAX_COMPRESSED:
        raise ValueError("Developer source catalogue is too large to transfer")
    encoded = base64.b64encode(compressed).decode("ascii")
    return [chunk_marker + encoded[i:i + 128] for i in range(0, len(encoded), 128)] + [
        end_marker + hashlib.sha256(raw).hexdigest()]


class Collector:
    def __init__(self, chunk_marker: str = CHUNK, end_marker: str = END, validator=validate) -> None:
        self.chunk_marker = chunk_marker
        self.end_marker = end_marker
        self.validator = validator
        self.chunks: list[str] = []
        self.length = 0
        self.digest: str | None = None
        self.error: str | None = None

    def accept(self, line: str) -> None:
        text = re.sub(r"^\[QS-\d+\] ", "", line.strip())
        if text.startswith(self.chunk_marker):
            chunk = text[len(self.chunk_marker):]
            if (self.digest is not None or not re.fullmatch(r"[A-Za-z0-9+/=]{1,128}", chunk)
                    or self.length + len(chunk) > 4 * ((MAX_COMPRESSED + 2) // 3)):
                self.error = "invalid or oversized Developer source catalogue"
                return
            self.chunks.append(chunk)
            self.length += len(chunk)
        elif text.startswith(self.end_marker):
            digest = text[len(self.end_marker):]
            if self.digest is not None or not re.fullmatch(r"[a-f0-9]{64}", digest):
                self.error = "invalid Developer source catalogue digest"
            else:
                self.digest = digest

    def result(self) -> dict | None:
        if self.error:
            raise ValueError(self.error)
        if not self.chunks and self.digest is None:
            return None
        if not self.chunks or self.digest is None:
            raise ValueError("incomplete Developer source catalogue")
        try:
            compressed = base64.b64decode("".join(self.chunks), validate=True)
            if len(compressed) > MAX_COMPRESSED:
                raise ValueError("Developer source catalogue is too large")
            stream = zlib.decompressobj()
            raw = stream.decompress(compressed, MAX_JSON + 1)
            if len(raw) > MAX_JSON or not stream.eof or stream.unused_data or stream.unconsumed_tail:
                raise ValueError("invalid or oversized Developer source catalogue")
            if hashlib.sha256(raw).hexdigest() != self.digest:
                raise ValueError("Developer source catalogue checksum differs")
            return self.validator(json.loads(raw))
        except (ValueError, zlib.error, UnicodeError) as exc:
            raise ValueError(f"Cannot decode Developer source catalogue: {exc}") from exc


def path(data: Path) -> Path:
    return web_dir(data) / "cache" / "developer-source-catalog.json"


def save(data: Path, catalog: dict) -> None:
    write_json_atomic(path(data), validate(catalog))


def load(data: Path) -> dict | None:
    file = path(data)
    if not file.exists():
        return None
    try:
        return validate(json.loads(file.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"Cannot read saved Developer source catalogue: {exc}") from exc
