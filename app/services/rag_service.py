import os
import math
import uuid
import logging
from typing import List, Dict, Any

import chromadb
from chromadb.utils import embedding_functions
from chromadb.config import Settings as ChromaSettings
from google import genai
from google.genai import types
import numpy as np
from dotenv import load_dotenv
from ..config import settings

load_dotenv()
logger = logging.getLogger(__name__)

CHROMA_DIR = os.environ.get("CHROMA_DIR", "./data/chroma")
CHROMA_COLLECTION = os.environ.get("CHROMA_COLLECTION", "system_docs")
EMBEDDING_MODEL = os.environ.get("GENAI_EMBEDDING_MODEL", "text-embedding-004")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")

genai_client = genai.Client(api_key=GOOGLE_API_KEY)
chroma_client = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))

embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")

try:
    collection = chroma_client.get_or_create_collection(
        name=settings.CHROMA_COLLECTION,
        metadata={"description": "System reference documents"},
        embedding_function=embedding_fn
    )
except ValueError as e:
    if "embedding function conflict" in str(e):
        print("Embedding function conflict detected. Deleting old collection...")
        chroma_client.delete_collection(name=settings.CHROMA_COLLECTION)
        collection = chroma_client.create_collection(
            name=settings.CHROMA_COLLECTION,
            metadata={"description": "System reference documents"},
            embedding_function=embedding_fn
        )
    else:
        raise


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> List[str]:
    if not text:
        return []
    chunks = []
    i = 0
    length = len(text)
    while i < length:
        end = i + chunk_size
        chunk = text[i:end]
        chunks.append(chunk)
        i = end - overlap
    return chunks


def embed_texts(texts: List[str]) -> List[List[float]]:
    embeddings = []
    for t in texts:
        try:
            response = genai_client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=t
            )
            # In the new API, embeddings are under response.embeddings[0].values
            emb = response.embeddings[0].values
            embeddings.append(emb)
        except Exception as e:
            logger.warning(f"Falling back to local embedding for text: {e}")
            emb = embedding_fn(t)
            embeddings.append(emb if isinstance(emb[0], float) else emb[0])
    return embeddings


def ingest_document(doc_id: str, text: str, metadata: Dict[str, Any] | None = None):
    chunks = chunk_text(text)
    if not chunks:
        print(f"Skipping empty document: {doc_id}")
        return

    ids = [f"{doc_id}_{i}_{uuid.uuid4().hex[:6]}" for i in range(len(chunks))]
    metadatas = [{"doc_id": doc_id, "chunk_index": i, **(metadata or {})} for i in range(len(chunks))]
    embeddings = embed_texts(chunks)

    collection.add(
        ids=ids,
        documents=chunks,
        metadatas=metadatas,
        embeddings=embeddings
    )
    logger.info(f"Document {doc_id} ingested successfully with {len(chunks)} chunks.")


def retrieve(query: str, top_k: int = 6) -> List[Dict[str, Any]]:
    if not query:
        return []

    try:
        q_emb_resp = genai_client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=query
        )
        q_emb = q_emb_resp.embeddings[0].values
    except Exception as e:
        logger.warning(f"Falling back to local embedding for query: {e}")
        q_emb = embedding_fn(query)
        q_emb = q_emb if isinstance(q_emb[0], float) else q_emb[0]

    results = collection.query(
        query_embeddings=[q_emb],
        n_results=top_k,
        include=["documents", "metadatas", "distances"]
    )

    docs = []
    if results and "documents" in results:
        docs_list = results["documents"][0]
        metas_list = results.get("metadatas", [None])[0]
        dists_list = results.get("distances", [None])[0]

        for i, doc in enumerate(docs_list):
            docs.append({
                "id": metas_list[i].get("doc_id", "") + f"__{metas_list[i].get('chunk_index', '')}",
                "text": doc,
                "metadata": metas_list[i],
                "distance": dists_list[i] if dists_list else None
            })
    return docs
