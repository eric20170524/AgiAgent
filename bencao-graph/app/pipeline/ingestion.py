import os
import hashlib
import math
from datetime import datetime
from typing import List, Dict, Any
from loguru import logger

try:
    from unstructured.partition.auto import partition
    from unstructured.chunking.title import chunk_by_title
except Exception:
    partition = None
    chunk_by_title = None

from app.nlu.entity_extractor import extractor as entity_extractor
from app.retrieval.graph_retriever import retriever as graph_retriever
from app.core.config import settings
from app.db.schema import init_kuzu_schema
from app.utils.ocr_processor import ocr_processor

class DocumentIngestionPipeline:
    def __init__(self, model_name: str = settings.embedding_model):
        self.model_name = model_name
        self.encoder = None
        self.embedding_dim = 512
        self.kuzu_conn = graph_retriever.conn
        try:
            init_kuzu_schema(self.kuzu_conn)
        except Exception as e:
            logger.warning(f"Kùzu schema initialization skipped or partially failed: {e}")

    def _generate_chunk_id(self, file_hash: str, index: int, import_token: str = "") -> str:
        safe_hash = file_hash or "unhashed"
        if import_token:
            return f"chunk_{safe_hash}_{import_token}_{index}"
        return f"chunk_{safe_hash}_{index}"

    def _load_encoder(self):
        if self.encoder is not None:
            return self.encoder
        try:
            from sentence_transformers import SentenceTransformer
            logger.info(f"Loading local embedding model {self.model_name} for document ingestion...")
            self.encoder = SentenceTransformer(self.model_name, local_files_only=True)
            return self.encoder
        except Exception as e:
            logger.warning(f"Local embedding model unavailable; using deterministic fallback embeddings: {e}")
            self.encoder = False
            return None

    def _fallback_embedding(self, text: str) -> List[float]:
        values = [0.0] * self.embedding_dim
        encoded = text.encode("utf-8", errors="ignore")
        for offset in range(0, max(len(encoded), 1), 32):
            digest = hashlib.sha256(encoded[offset:offset + 32] or b"empty").digest()
            for i, byte in enumerate(digest):
                values[(offset + i) % self.embedding_dim] += (byte / 255.0) - 0.5
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]

    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        encoder = self._load_encoder()
        if encoder:
            embeddings = encoder.encode(texts, normalize_embeddings=True)
            return [embedding.tolist() for embedding in embeddings]
        return [self._fallback_embedding(text) for text in texts]

    def _chunks_from_text(self, file_path: str, text: str) -> List[Dict[str, Any]]:
        if not ocr_processor.is_readable(text):
            quality = ocr_processor.quality_score(text)
            raise RuntimeError(f"文档文本质量过低，疑似乱码或空内容 (quality={quality:.3f})")

        chunks = []
        max_chars = 1000
        overlap = 200
        step = max_chars - overlap
        for i, start in enumerate(range(0, len(text), step)):
            content = text[start:start + max_chars].strip()
            if content:
                chunks.append({"index": i, "content": content, "source_file": os.path.abspath(file_path)})
        return chunks

    def _simple_text_chunks(self, file_path: str) -> List[Dict[str, Any]]:
        text = ocr_processor.extract_text(file_path)
        return self._chunks_from_text(file_path, text)

    def parse_and_chunk(self, file_path: str) -> List[Dict[str, Any]]:
        """Parses a document using unstructured and chunks it semantically."""
        logger.info(f"Parsing document: {file_path}")
        ext = os.path.splitext(file_path)[1].lower()
        if ext in {".pdf", ".txt", ".md", ".markdown", ".csv", ".json"}:
            return self._simple_text_chunks(file_path)

        try:
            if partition is None or chunk_by_title is None:
                raise RuntimeError("unstructured is unavailable")
            elements = partition(filename=file_path)
            chunks = chunk_by_title(elements, max_characters=1000, new_after_n_chars=1000, overlap=200)
            
            chunk_data = []
            for i, chunk in enumerate(chunks):
                content = chunk.text.strip()
                if not content:
                    continue
                if not ocr_processor.is_readable(content, min_score=0.02):
                    continue
                    
                chunk_data.append({
                    "index": i,
                    "content": content,
                    "source_file": os.path.abspath(file_path),
                })
                
            logger.info(f"Generated {len(chunk_data)} chunks from {file_path}")
            if chunk_data:
                return chunk_data
            raise RuntimeError("unstructured produced no readable chunks")
        except Exception as e:
            logger.warning(f"unstructured parsing failed for {file_path}, falling back to simple parser: {e}")
            return self._simple_text_chunks(file_path)

    def _delete_existing_doc_chunks(self, source_file: str):
        for rel_type in ["MENTIONS_DISEASE", "MENTIONS_DRUG", "REFERENCES"]:
            try:
                self.kuzu_conn.execute(
                    f"MATCH (c:DocChunk)-[r:{rel_type}]->() WHERE c.source_file = $source DELETE r",
                    parameters={"source": source_file},
                )
            except Exception as e:
                logger.debug(f"Skipping old {rel_type} cleanup for {source_file}: {e}")
        try:
            self.kuzu_conn.execute(
                "MATCH (c:DocChunk) WHERE c.source_file = $source DELETE c",
                parameters={"source": source_file},
            )
        except Exception as e:
            logger.debug(f"Skipping old DocChunk cleanup for {source_file}: {e}")

    def _list_existing_doc_chunk_ids(self, source_file: str) -> List[str]:
        try:
            res = self.kuzu_conn.execute(
                "MATCH (c:DocChunk) WHERE c.source_file = $source RETURN c.id",
                parameters={"source": source_file},
            )
            ids = []
            while res.has_next():
                row = res.get_next()
                if row and row[0]:
                    ids.append(str(row[0]))
            return ids
        except Exception as e:
            logger.debug(f"Skipping old DocChunk id snapshot for {source_file}: {e}")
            return []

    def _delete_doc_chunks_by_ids(self, chunk_ids: List[str]):
        for chunk_id in chunk_ids:
            for rel_type in ["MENTIONS_DISEASE", "MENTIONS_DRUG", "REFERENCES"]:
                try:
                    self.kuzu_conn.execute(
                        f"MATCH (c:DocChunk)-[r:{rel_type}]->() WHERE c.id = $chunk_id DELETE r",
                        parameters={"chunk_id": chunk_id},
                    )
                except Exception as e:
                    logger.debug(f"Skipping {rel_type} cleanup for chunk {chunk_id}: {e}")
            try:
                self.kuzu_conn.execute(
                    "MATCH (c:DocChunk) WHERE c.id = $chunk_id DELETE c",
                    parameters={"chunk_id": chunk_id},
                )
            except Exception as e:
                logger.debug(f"Skipping DocChunk cleanup for chunk {chunk_id}: {e}")

    def process_file(self, file_path: str, file_hash: str, progress_callback=None) -> int:
        """Runs the full ingestion pipeline for a single file."""
        def report(progress: int, stage: str):
            if progress_callback:
                progress_callback(progress, stage)

        abs_path = os.path.abspath(file_path)
        report(10, "解析文档")
        chunks = self.parse_and_chunk(file_path)
        if not chunks:
            return 0

        # Extract texts for batch embedding
        texts = [c["content"] for c in chunks]
        
        logger.info(f"Generating embeddings for {len(texts)} chunks...")
        report(35, f"向量化 {len(texts)} 个切片")
        embeddings = self._embed_texts(texts)
        
        import_token = datetime.now().strftime("%Y%m%d%H%M%S%f")
        old_chunk_ids = self._list_existing_doc_chunk_ids(abs_path)
        new_chunk_ids = []
        processed_count = 0
        try:
            for i, chunk_info in enumerate(chunks):
                content = chunk_info["content"]
                source_file = chunk_info["source_file"]
                chunk_id = self._generate_chunk_id(file_hash, i, import_token=import_token)
                embedding = embeddings[i]
                
                # 1. Insert DocChunk Node
                # Need to cast embedding to FLOAT[] explicitly in Cypher params or format
                self.kuzu_conn.execute(
                    "CREATE (c:DocChunk {id: $id, content: $content, source_file: $source, embedding: $emb})",
                    parameters={
                        "id": chunk_id,
                        "content": content,
                        "source": source_file,
                        "emb": embedding
                    }
                )
                new_chunk_ids.append(chunk_id)
                processed_count += 1

                # 2. Entity Linking (NER -> Graph)
                entities = entity_extractor.extract(content, threshold=85.0)
                linked_entity_ids = set() # prevent duplicate links from same chunk to same entity
                
                for entity in entities:
                    ent_type = entity["type"]
                    ent_id = entity["id"]
                    
                    if ent_id in linked_entity_ids:
                        continue
                        
                    rel_type = ""
                    if ent_type == "Disease":
                        rel_type = "MENTIONS_DISEASE"
                    elif ent_type == "Drug":
                        rel_type = "MENTIONS_DRUG"
                    else:
                        # We only defined MENTIONS for Disease and Drug in schema for MVP
                        continue
                        
                    try:
                        # Create Relationship
                        self.kuzu_conn.execute(
                            f"MATCH (c:DocChunk {{id: $chunk_id}}), (e:{ent_type} {{id: $ent_id}}) "
                            f"MERGE (c)-[:{rel_type}]->(e)",
                            parameters={
                                "chunk_id": chunk_id,
                                "ent_id": ent_id
                            }
                        )
                        linked_entity_ids.add(ent_id)
                    except Exception as e:
                         logger.error(f"Failed to create {rel_type} link: {e}")
                         
                logger.debug(f"Chunk {chunk_id} processed. Linked to {len(linked_entity_ids)} entities.")
                report(40 + int(((i + 1) / len(chunks)) * 55), f"写入图数据库 {i + 1}/{len(chunks)}")
        except Exception:
            self._delete_doc_chunks_by_ids(new_chunk_ids)
            raise

        if processed_count != len(chunks):
            self._delete_doc_chunks_by_ids(new_chunk_ids)
            raise RuntimeError(f"只成功写入 {processed_count}/{len(chunks)} 个切片，已保留上一版索引")

        if old_chunk_ids:
            self._delete_doc_chunks_by_ids(old_chunk_ids)
        report(100, "索引切换完成")
        return processed_count

document_ingestion_pipeline = DocumentIngestionPipeline()
