# Third-party notices

Morgana is built on the open-source software listed here. Each package keeps its own license; Morgana's license
(LICENSE.md at the repository root) does not change them. The full license texts ship inside each package.

Not in this repository, and under their own licenses:

- **Satoshi font** (Indian Type Foundry, ITF Free Font License): each instance adds its own copy (DL-172).
- **Document-reading models** (OCR and layout models): downloaded into the models folder by whoever runs the instance.
  The desktop installers bundle them (DL-181); their licenses are to be confirmed before the first public release.
- **docingest**: by geralm, with its own notice in `backend/libs/docingest/LICENSE.md`.

## Backend (Python, including the document reader)

| Package | Version | License |
|---|---|---|
| accelerate | 1.16.0 | Apache; Apache Software License |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anthropic | 2.17.0 | Apache Software License; Apache-2.0 |
| anyio | 4.16.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| attrs | 26.1.0 | MIT |
| beautifulsoup4 | 4.15.0 | MIT License |
| certifi | 2026.11.20 | MPL-2.0; Mozilla Public License 2.0 (MPL 2.0) |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorlog | 6.12.0 | MIT License |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| defusedxml | 0.7.1 | PSFL; Python Software Foundation License |
| dill | 0.4.1 | BSD License; BSD-3-Clause |
| distro | 1.9.0 | Apache License, Version 2.0; Apache Software License |
| doclang | 0.10.1 | Apache-2.0 |
| docling | 2.104.0 | MIT |
| docling-core | 2.109.0 | MIT |
| docling-ibm-models | 3.15.0 | MIT |
| docling-parse | 6.2.0 | MIT |
| docling-slim | 2.104.0 | MIT |
| docstring_parser | 0.18.0 | MIT; MIT License |
| et_xmlfile | 2.0.0 | MIT; MIT License |
| Faker | 40.69.0 | MIT License |
| fastapi | 0.165.1 | MIT |
| filelock | 4.3.3 | MIT |
| filetype | 1.2.0 | MIT; MIT License |
| flatbuffers | 25.12.19 | Apache 2.0; Apache Software License |
| fsspec | 2026.9.0 | BSD-3-Clause |
| h11 | 0.16.0 | MIT; MIT License |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpcore2 | 2.18.0 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx2 | 2.18.0 | BSD-3-Clause |
| huggingface_hub | 1.33.0 | Apache Software License; Apache-2.0 |
| idna | 3.21 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD License |
| jiter | 0.19.0 | MIT |
| jsonlines | 4.0.0 | BSD; BSD License |
| jsonpatch | 1.48 | BSD-3-Clause |
| jsonpointer | 3.12 | BSD-3-Clause |
| jsonref | 1.1.0 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| langchain-anthropic | 1.8.0 | MIT; MIT License |
| langchain-core | 1.9.0 | MIT; MIT License |
| langchain-openai | 1.8.6 | MIT; MIT License |
| langchain-protocol | 0.0.22 | MIT; MIT License |
| langgraph | 1.2.25 | MIT |
| langgraph-checkpoint | 4.3.2 | MIT |
| langgraph-prebuilt | 1.1.3 | MIT |
| langgraph-sdk | 0.4.14 | MIT |
| langsmith | 0.16.8 | MIT |
| latex2mathml | 3.81.1 | MIT |
| liteparse | 2.19.0 | Apache-2.0 |
| lxml | 6.2.1 | BSD-3-Clause |
| mail-parser | 4.14.0 | Apache-2.0 |
| markdown-it-py | 4.3.0 | MIT License |
| marko | 2.2.5 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT License |
| mpire | 2.10.2 | MIT; MIT License |
| mpmath | 1.3.0 | BSD; BSD License |
| multiprocess | 0.70.19 | BSD License; BSD-3-Clause |
| networkx | 3.6.1 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| omegaconf | 2.4.0 | BSD License |
| onnxruntime | 1.32.0 | MIT License |
| openai | 3.63.0 | Apache-2.0 |
| opencv-python-headless | 5.1.0.95 | Apache 2.0; Apache Software License |
| openpyxl | 3.1.5 | MIT; MIT License |
| opentelemetry-api | 1.45.3 | Apache-2.0 |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) |
| ormsgpack | 1.13.1 | Apache-2.0 OR MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.2 | BSD-3-Clause |
| pillow | 12.3.0 | MIT-CMU |
| pluggy | 1.7.0 | MIT; MIT License |
| polyfactory | 3.5.0 | MIT; MIT License |
| protobuf | 7.36.2 | 3-Clause BSD License |
| psutil | 7.2.2 | BSD-3-Clause |
| pyclipper | 1.4.0 | MIT; MIT License |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pylatexenc | 2.11 | MIT; MIT License |
| pypdfium2 | 5.15.2 | BSD-3-Clause, Apache-2.0, dependency licenses |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT; MIT License |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| python-pptx | 1.0.2 | MIT; MIT License |
| PyYAML | 6.0.4 | MIT; MIT License |
| rapidocr | 3.10.0 | Apache-2.0 |
| referencing | 0.37.0 | MIT |
| regex | 2026.12.2 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache Software License; Apache-2.0 |
| requests-toolbelt | 1.0.0 | Apache 2.0; Apache Software License |
| rich | 15.0.0 | MIT; MIT License |
| rpds-py | 2026.9.1 | MIT |
| rtree | 1.4.1 | MIT |
| safetensors | 0.8.0 | Apache Software License |
| scipy | 1.17.1 | BSD License; Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers. |
| semchunk | 3.2.5 | MIT; MIT License |
| setuptools | 84.2.1 | MIT |
| shapely | 2.2.0 | BSD-3-Clause |
| shellingham | 1.5.4 | ISC License; ISC License (ISCL) |
| six | 1.17.0 | MIT; MIT License |
| sniffio | 1.3.1 | Apache Software License; MIT License; MIT OR Apache-2.0 |
| soupsieve | 4.1.4 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| sympy | 1.14.0 | BSD; BSD License |
| tabulate | 0.10.0 | MIT |
| tenacity | 9.2.1 | Apache-2.0 |
| tiktoken | 0.14.0 | MIT License |
| tokenizers | 0.23.3 | Apache Software License |
| torch | 2.15.0+cpu | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause … |
| torchvision | 0.29.2+cpu | BSD |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| transformers | 5.24.1 | Apache 2.0 License |
| tree-sitter | 0.26.1 | MIT License |
| tree-sitter-c | 0.24.2 | MIT; MIT License |
| tree-sitter-javascript | 0.25.0 | MIT |
| tree-sitter-python | 0.25.0 | MIT |
| tree-sitter-typescript | 0.23.2 | MIT; MIT License |
| truststore | 0.10.5 | MIT |
| typer | 0.26.8 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| uuid_utils | 0.20.0 | BSD-3-Clause |
| uvicorn | 0.55.0 | BSD-3-Clause |
| uvloop | 0.23.0 | Apache Software License; MIT License |
| watchfiles | 1.3.0 | MIT; MIT License |
| websockets | 16.1.1 | BSD-3-Clause |
| xlsxwriter | 3.3.5 | BSD-2-Clause |
| xxhash | 4.1.0 | BSD-2-Clause |
| zstandard | 0.25.0 | BSD-3-Clause |

## Frontend (shipped in the browser)

| Package | Version | License |
|---|---|---|
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |

## Desktop app (DL-181, inside the .dmg and .exe)

Besides the backend and frontend packages above:

- **Python 3.11** (Python Software Foundation License): the interpreter, frozen with the backend.
- **PyInstaller bootloader** (GPL-2.0 with the bootloader exception): the exception allows shipping the frozen app
  under any license. PyInstaller itself is a build tool and is not shipped.
- **Tauri and 440 Rust crates** of the shell (`desktop/src-tauri/Cargo.lock`): MIT, Apache-2.0, BSD-3-Clause,
  Zlib, ISC, Unicode-3.0, Unlicense or CC0, mostly dual MIT OR Apache-2.0. Five are MPL-2.0 and used unchanged:
  cssparser, cssparser-macros, dtoa-short, option-ext, selectors. r-efi is taken under MIT. webpki-root-certs
  (the root certificates the updater trusts, from Mozilla) is CDLA-Permissive-2.0.
  List them: `cargo metadata --format-version 1 --locked` in `desktop/src-tauri` (each package's `license`).

Regenerate after changing dependencies: see AGENTS.md › Commands, "Third-party notices".
