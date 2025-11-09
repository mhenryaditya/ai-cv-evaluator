import os
from app.services.pdf_parser import extract_text_from_pdf
from app.services.rag_service import ingest_document

DOCS_DIR = "./data/system_docs"

def main():
    docs = [
        ("job_description", os.path.join(DOCS_DIR, "job_description.pdf")),
        ("job_description2", os.path.join(DOCS_DIR, "job_description2.pdf")),
        ("cv_scoring_rubric", os.path.join(DOCS_DIR, "cv_scoring_rubric.pdf")),
        ("case_study_brief", os.path.join(DOCS_DIR, "case_study_brief.pdf")),
        ("project_scoring_rubric", os.path.join(DOCS_DIR, "project_scoring_rubric.pdf")),
    ]

    for doc_id, path in docs:
        if not os.path.exists(path):
            print(f"Missing file: {path}")
            continue

        text = extract_text_from_pdf(path)
        if not text.strip():
            print(f"No text extracted from {path}")
            continue

        print(f"Ingesting {doc_id} ({len(text)} chars)...")
        ingest_document(doc_id, text, metadata={"source": "system_docs"})

    print("All available documents ingested into Chroma.")


if __name__ == "__main__":
    main()
