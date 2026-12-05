"""Plain text through LlamaIndex: no layout, no tables, no images. Needs the `llamaindex` extra."""
import asyncio

from llama_index.core import SimpleDirectoryReader

from docingest.domain.models.artifacts import IngestedDocument, ReportArtifact, TextArtifact


class LlamaIndexReader:
    async def extract_all(self, file_path: str) -> IngestedDocument:
        reader = SimpleDirectoryReader(input_files=[file_path])
        documents = await asyncio.to_thread(reader.load_data)
        texts = [TextArtifact(page=None, text=d.text) for d in documents if d.text]
        report = ReportArtifact(page=None, file=file_path, status="ok", total_pages=0, pages=[])
        return IngestedDocument(texts=texts, tables=[], images=[], report=report, artifacts=texts)
