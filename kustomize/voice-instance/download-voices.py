"""Install the pinned GLaDOS Piper voice without vendoring model binaries."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import urllib.request

# DavesArmoury/GLaDOS_TTS, published as CC BY 4.0. See README.md for attribution.
BASE_URL = (
    "https://huggingface.co/DavesArmoury/GLaDOS_TTS/resolve/"
    "b64622ad52f15804249f7f08a4c268b5e82c6969/"
)
FILES = (
    (
        "glados_piper_medium.onnx",
        "glados.onnx",
        63511038,
        "b35a07fa6fc788ec4ad637ec98b74d66f06e664bbb4366b4035d1deaac3308d3",
    ),
    (
        "glados_piper_medium.onnx.json",
        "glados.source.json",
        7089,
        "77a103377c971e87bfac6a839beb0de95433f38acf1fb92c201dcdc72862f422",
    ),
)


def matches(path, size, checksum):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == checksum


def install(data_dir):
    data_dir.mkdir(parents=True, exist_ok=True)
    for source_name, name, size, checksum in FILES:
        target = data_dir / name
        if matches(target, size, checksum):
            print(f"Verified cached {name}", flush=True)
            continue
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=data_dir, delete=False) as output:
                temporary = Path(output.name)
                with urllib.request.urlopen(BASE_URL + source_name, timeout=120) as source:
                    total = 0
                    while chunk := source.read(1024 * 1024):
                        total += len(chunk)
                        if total > size:
                            raise ValueError(f"Unexpected download size for {name}")
                        output.write(chunk)
            if not matches(temporary, size, checksum):
                raise ValueError(f"Size/checksum verification failed for {name}")
            temporary.replace(target)
            print(f"Installed and verified {name}", flush=True)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def normalize_config(data_dir):
    # HA groups voices by the exact language string. Match the Piper catalog's
    # en_US, not the upstream model's en-us. Keep the verified source untouched
    # so cache checks never redownload it merely because local metadata changed.
    config = json.loads((data_dir / "glados.source.json").read_bytes())
    config["language"]["code"] = "en_US"
    config["dataset"] = "GLaDOS"
    config["audio"]["quality"] = "medium"
    content = (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode()
    target = data_dir / "glados.onnx.json"
    if matches(target, len(content), hashlib.sha256(content).hexdigest()):
        print("Verified cached normalized glados.onnx.json", flush=True)
        return
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=data_dir, delete=False) as output:
            temporary = Path(output.name)
            output.write(content)
        temporary.replace(target)
        print("Installed glados.onnx.json: GLaDOS (medium), language en_US", flush=True)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    data_dir = Path(os.environ.get("VOICE_DATA_DIR", "/data"))
    install(data_dir)
    normalize_config(data_dir)
