"""
RAG Knowledge Base Builder
Loads LinkedIn evaluation markdown files into ChromaDB.

Embedding strategy:
  - Default: chromadb's built-in "default" embedding (no extra deps)
  - Optional: sentence-transformers (better quality, needs ~700MB install)
  Set USE_SENTENCE_TRANSFORMERS=true in .env to enable.
"""
import os
from pathlib import Path
from dotenv import load_dotenv
import chromadb

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

KB_DIR      = BASE_DIR / "knowledge_base"
CHROMA_DIR  = BASE_DIR / "data" / "chroma_db"
COLLECTION  = "linkedin_evaluation_kb"
USE_ST      = os.getenv("USE_SENTENCE_TRANSFORMERS", "false").lower() == "true"


def _get_embedding_function():
    if USE_ST:
        try:
            from chromadb.utils import embedding_functions
            print("[KB] Using sentence-transformers embeddings (all-MiniLM-L6-v2)")
            return embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )
        except Exception as e:
            print(f"[KB] sentence-transformers unavailable ({e}), falling back to default")
    # ChromaDB built-in: fast, no extra deps, good enough for RAG
    print("[KB] Using ChromaDB default embeddings")
    return chromadb.utils.embedding_functions.DefaultEmbeddingFunction()


def build_knowledge_base(force_rebuild: bool = False) -> chromadb.Collection:
    """Load KB markdown files into ChromaDB. Returns the collection."""
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    ef     = _get_embedding_function()
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))

    existing = [c.name for c in client.list_collections()]
    if COLLECTION in existing and not force_rebuild:
        print(f"[KB] Collection '{COLLECTION}' already built. Use --force to rebuild.")
        return client.get_collection(COLLECTION, embedding_function=ef)

    if COLLECTION in existing:
        client.delete_collection(COLLECTION)

    collection = client.create_collection(
        name=COLLECTION,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )

    docs, ids, metas = [], [], []
    for md_file in sorted(KB_DIR.glob("*.md")):
        print(f"[KB] Loading {md_file.name}")
        chunks = _chunk_markdown(md_file.read_text(encoding="utf-8"), md_file.name)
        for i, chunk in enumerate(chunks):
            docs.append(chunk["text"])
            ids.append(f"{md_file.stem}_{i}")
            metas.append({"source": md_file.name, "section": chunk["section"]})

    collection.add(documents=docs, ids=ids, metadatas=metas)
    print(f"[KB] Done — {len(docs)} chunks indexed from {KB_DIR}")
    return collection


def _chunk_markdown(text: str, filename: str) -> list[dict]:
    chunks, current_section, buffer = [], filename, []
    for line in text.splitlines():
        if line.startswith("## ") or line.startswith("# "):
            if buffer:
                body = "\n".join(buffer).strip()
                if len(body) > 50:
                    chunks.append({
                        "text": f"[{filename} | {current_section}]\n\n{body}",
                        "section": current_section,
                    })
                buffer = []
            current_section = line.lstrip("#").strip()
        else:
            buffer.append(line)
    if buffer:
        body = "\n".join(buffer).strip()
        if len(body) > 50:
            chunks.append({
                "text": f"[{filename} | {current_section}]\n\n{body}",
                "section": current_section,
            })
    return chunks


def get_collection() -> chromadb.Collection:
    """Get existing collection (silent — no rebuild prints)."""
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    ef     = _get_embedding_function()
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    existing = [c.name for c in client.list_collections()]
    if COLLECTION not in existing:
        # Auto-build if missing
        return build_knowledge_base(force_rebuild=False)
    return client.get_collection(COLLECTION, embedding_function=ef)


if __name__ == "__main__":
    import sys
    force = "--force" in sys.argv or "-f" in sys.argv
    col = build_knowledge_base(force_rebuild=force)
    print(f"✅ Collection ready: {col.count()} chunks")
