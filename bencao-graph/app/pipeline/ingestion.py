import os
from typing import List, Dict, Any
from loguru import logger

from unstructured.partition.auto import partition
from unstructured.chunking.title import chunk_by_title

from app.nlu.entity_extractor import extractor as entity_extractor
from sentence_transformers import SentenceTransformer
from app.retrieval.graph_retriever import retriever as graph_retriever

class DocumentIngestionPipeline:
    def __init__(self, model_name: str = "BAAI/bge-small-zh-v1.5"):
        # We reuse the same model as intent_classifier for memory efficiency,
        # though BGE-M3 is recommended for production.
        logger.info(f"Loading embedding model {model_name} for Document Ingestion...")
        self.encoder = SentenceTransformer(model_name)
        self.kuzu_conn = graph_retriever.conn

    def _generate_chunk_id(self, file_hash: str, index: int) -> str:
        return f"chunk_{file_hash}_{index}"

    def parse_and_chunk(self, file_path: str) -> List[Dict[str, Any]]:
        """Parses a document using unstructured and chunks it semantically."""
        logger.info(f"Parsing document: {file_path}")
        try:
            elements = partition(filename=file_path)
            chunks = chunk_by_title(
                elements,
                max_characters=1000,
                new_after_n_chars=1000,
                overlap=200
            )
            
            chunk_data = []
            for i, chunk in enumerate(chunks):
                content = chunk.text.strip()
                if not content:
                    continue
                    
                chunk_data.append({
                    "index": i,
                    "content": content,
                    "source_file": os.path.basename(file_path),
                })
                
            logger.info(f"Generated {len(chunk_data)} chunks from {file_path}")
            return chunk_data
        except Exception as e:
            logger.error(f"Error parsing document {file_path}: {e}")
            return []

    def process_file(self, file_path: str, file_hash: str) -> int:
        """Runs the full ingestion pipeline for a single file."""
        chunks = self.parse_and_chunk(file_path)
        if not chunks:
            return 0

        # Extract texts for batch embedding
        texts = [c["content"] for c in chunks]
        
        logger.info(f"Generating embeddings for {len(texts)} chunks...")
        embeddings = self.encoder.encode(texts, normalize_embeddings=True)
        
        processed_count = 0
        for i, chunk_info in enumerate(chunks):
            content = chunk_info["content"]
            source_file = chunk_info["source_file"]
            chunk_id = self._generate_chunk_id(file_hash, i)
            embedding = embeddings[i].tolist()
            
            # 1. Insert DocChunk Node
            try:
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
                processed_count += 1
            except Exception as e:
                 if "already exists" in str(e):
                      logger.debug(f"DocChunk {chunk_id} already exists.")
                 else:
                      logger.error(f"Failed to insert DocChunk {chunk_id}: {e}")
                      continue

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
            
        return processed_count
