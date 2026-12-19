# PyInstaller recipe for the desktop app's backend (DL-181): `python -m app.desktop` frozen into one folder,
# `dist/morgana-backend/`, which the Tauri shell starts as its sidecar.
#
#   cd backend && uv sync --frozen --group desktop [--extra reader]
#   uv run --frozen pyinstaller ../desktop/sidecar/morgana-backend.spec --noconfirm \
#       --distpath ../desktop/sidecar/dist --workpath ../desktop/sidecar/build
#
# Environment read here (all optional):
#   MORGANA_WEB_DIR     the built web app (frontend/dist), bundled as web/
#   MORGANA_MODELS_DIR  docingest models (provisioned), bundled as models/; unset = document reading off
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

SIDECAR = Path(SPECPATH)
BACKEND = SIDECAR.parent.parent / "backend"

datas = [(str(BACKEND / "app"), "app")]          # every module as source too: sandbox_bootstrap.py runs as a file
# Every module of the app, found from its files: uvicorn imports `app.main` by name, so analysis can't see it.
app_modules = [".".join(path.relative_to(BACKEND).with_suffix("").parts) for path in (BACKEND / "app").rglob("*.py")
               if path.name != "__main__.py"]
hiddenimports = [name.removesuffix(".__init__") for name in app_modules] + collect_submodules("uvicorn")
binaries = []

web = os.environ.get("MORGANA_WEB_DIR")
if web:
    datas.append((web, "web"))
models = os.environ.get("MORGANA_MODELS_DIR")
# Provisioned but never read by the reader's settings (docingest's DoclingLoader, docling 2.104 defaults), left out
# to keep the installer small: TableFormer runs in ACCURATE mode, picture classification is off, and RapidOCR runs
# its ONNX models (the PyTorch copies are the same models). ~240 MB. The Docker image removes the same (backend/Dockerfile).
UNUSED_MODELS = ("docling/docling-project--docling-models/model_artifacts/tableformer/fast/",
                 "docling/docling-project--DocumentFigureClassifier-v2.5/",
                 "docling/RapidOcr/torch/")

if models:
    for file in sorted(Path(models).rglob("*")):
        relative = file.relative_to(models).as_posix()
        if file.is_file() and not relative.startswith(UNUSED_MODELS):
            datas.append((str(file), str(Path("models", relative).parent)))
    # collected whole: these load modules and native libraries by name at run time (liteparse lazily, PEP 562)
    for package in ("docingest", "docling", "docling_core", "docling_parse", "liteparse", "rapidocr", "onnxruntime",
                    "torch", "torchvision"):
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden

analysis = Analysis(
    [str(BACKEND / "app" / "desktop" / "__main__.py")],
    pathex=[str(BACKEND)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["pytest", "mypy", "ruff", "tkinter"],
    noarchive=False,
)
# torch's own C++ test programs and headers (for building extensions), added by its hook: never loaded by the app.
# ~180 MB. Filtered from what was collected, by the path each file gets in the bundle.
UNUSED_TORCH = ("torch/test/", "torch/include/")
analysis.binaries = [entry for entry in analysis.binaries if not entry[0].replace("\\", "/").startswith(UNUSED_TORCH)]
analysis.datas = [entry for entry in analysis.datas if not entry[0].replace("\\", "/").startswith(UNUSED_TORCH)]

pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, [], exclude_binaries=True, name="morgana-backend",
          console=True, upx=False)
COLLECT(exe, analysis.binaries, analysis.datas, name="morgana-backend", upx=False)
