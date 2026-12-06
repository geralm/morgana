"""Model provisioning and the startup environment check.

Run once at build time (Docker build / CI cache step):

    python -m docingest.infrastructure.provisioning <models_dir> --lang spa,eng

Then pass IngestConfig(models_dir=<models_dir>): nothing is downloaded at runtime.
"""
import argparse
import importlib.util
import os
import urllib.request
from pathlib import Path

from docingest.domain.models.config import IngestConfig

TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/{lang}.traineddata"
PACKAGES = {"docling": "docling", "liteparse": "liteparse"}


def download(models_dir: Path | str, languages: list[str]) -> None:
    config = IngestConfig(models_dir=models_dir)
    config.tessdata_dir.mkdir(parents=True, exist_ok=True)
    for lang in languages:
        target = config.tessdata_dir / f"{lang}.traineddata"
        if not target.exists():
            print(f"tessdata: {lang}")
            urllib.request.urlretrieve(TESSDATA_URL.format(lang=lang), target)

    from docling.utils.model_downloader import download_models
    print("docling models")
    download_models(output_dir=config.docling_dir, progress=True,
                    with_code_formula=False, with_rapidocr=True)


def check_environment(config: IngestConfig) -> None:
    """Fail at startup, not on the first document. Raises RuntimeError."""
    problems = []
    for name in config.extractors:
        if name not in PACKAGES:
            problems.append(f"unknown extractor '{name}' (expected one of {list(PACKAGES)})")
        elif importlib.util.find_spec(PACKAGES[name]) is None:
            problems.append(f"extractor '{name}' configured but package not installed")
    if config.models_dir:
        tessdata = config.tessdata_dir / f"{config.ocr_language}.traineddata"
        if "liteparse" in config.extractors and not tessdata.exists():
            problems.append(f"missing {tessdata}")
        if "docling" in config.extractors and not any(config.docling_dir.glob("*")):
            problems.append(f"missing Docling models in {config.docling_dir}")
    if not config.extractors:
        problems.append("no extractors configured")
    if problems:
        raise RuntimeError("docingest environment check failed:\n- " + "\n- ".join(problems))


def enable_offline_mode() -> None:
    """Block Hugging Face downloads. Call before Docling is imported."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Download docingest models for offline use.")
    cli.add_argument("models_dir")
    cli.add_argument("--lang", default="eng", help="comma-separated Tesseract codes")
    args = cli.parse_args()
    download(args.models_dir, args.lang.split(","))
