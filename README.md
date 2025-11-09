<h1 align="center">🧠 AI-CV-Evaluator — FastAPI + Celery + Google Gemini + Chroma</h1>

<p align="center">
<b>AI-CV-Evaluator</b> is an intelligent evaluation system that automates CV and project report assessments using LLMs and Retrieval-Augmented Generation (RAG).  
It is built with <b>FastAPI</b>, <b>Celery</b>, <b>Redis</b>, and <b>Google Gemini 2.5 Flash</b> for text generation and embeddings.  
This project is part of the <b>Rakamin x Evermos</b> Backend Engineer Case Study, focusing on structured evaluation workflows and asynchronous task processing.
</p>

---

## 🚀 Key Features

### 🧾 **Document Evaluation Workflow**

- Upload two documents (CV & Project Report) for automated evaluation.
- Asynchronous background processing powered by **Celery + Redis**.
- Automatic extraction of text from PDFs using an internal parser.
- Context retrieval via **RAG (Retrieval-Augmented Generation)** using **ChromaDB**.
- Structured JSON output validated against predefined schemas.

### 🧩 **RAG + LLM Integration**

- Pre-ingest system references (job descriptions, rubrics, case study briefs) as contextual embeddings.
- Retrieve the most relevant document chunks to ground LLM reasoning.
- Use **Google Gemini 2.5 Flash** for evaluation and synthesis.
- Local fallback embedding via **SentenceTransformer (MiniLM)** if external API fails.

### 🧠 **Structured Evaluation Output**

- **CV Evaluation:** technical skills, experience, achievements, cultural fit.
- **Project Evaluation:** correctness, code quality, resilience, documentation, creativity.
- **Synthesis:** multi-sentence summary with recommendation (_Hire_, _Consider_, or _Reject_).

### 🛡️ **Resilience & Fallback Logic**

- Automatic retries with exponential backoff for transient API failures.
- JSON schema validation + repair loop (up to 3 attempts).
- Heuristic fallback scoring for robustness when the LLM or embeddings fail.

### 📊 **Auditability & Observability**

- All raw model outputs, prompts, and context are persisted for audit.
- Detailed logs for each evaluation step (parse, retrieve, generate, validate).
- Traceable records stored in the database for transparency.

---

## ⚙️ **Technology Stack**

| Component                    | Technology                                         |
| ---------------------------- | -------------------------------------------------- |
| **Backend Framework**        | [FastAPI](https://fastapi.tiangolo.com)            |
| **Task Queue**               | Celery                                             |
| **Message Broker / Backend** | Redis                                              |
| **Database**                 | SQLAlchemy + AsyncSession (SQLite/MySQL supported) |
| **Vector Database**          | [ChromaDB](https://www.trychroma.com)              |
| **LLM Provider**             | Google Gemini 2.5 Flash                            |
| **Embeddings**               | `text-embedding-004`                               |
| **Fallback Embedding**       | SentenceTransformer (`all-MiniLM-L6-v2`)           |
| **Testing**                  | Pytest + FastAPI TestClient                        |
| **Environment**              | dotenv                                             |

---

## 🧩 **Folder Structure**

```bash
├── app/
│   ├── main.py               # FastAPI entrypoint
│   ├── tasks.py              # Celery task orchestration
│   ├── models.py             # SQLAlchemy models
│   ├── db.py                 # Async database session
│   ├── config.py             # Settings and environment variables
│   ├── services/
│   │   ├── llm_adapter.py    # LLM client (Google Gemini API)
│   │   ├── rag_service.py    # RAG retrieval and embedding logic
│   │   └── pdf_parser.py     # PDF text extraction
│   └── routes/
│       ├── evaluate.py       # Endpoint for evaluate and trigger asynchronous
│       ├── result.py         # Endpoint for get result by job id
│       └── upload.py         # Endpoint for upload CV and Project report
│
├── scripts/
│   └── ingest_documents.py   # Script to pre-ingest system documents into Chroma
│
├── data/
│   ├── chroma/               # RAG or Vector DB
│   ├── uploads/              # Uploaded documents by candidate
│   └── system_docs/          # Rubrics, Job Description, Case Study Brief
│
├── tests/
│   └── test_api.py           # API tests using pytest and TestClient
│
├── celery_worker.py          # Celery worker entrypoint
├── requirements.txt
├── .env                      # Environment variables
└── README.md
```

---

## ⚙️ **Environment Configuration**

Create a `.env` file in the root of your project based on the following template:

```env
GOOGLE_API_KEY=gemini_api_key
GENAI_EMBEDDING_MODEL=text-embedding-004
GENAI_LLM_MODEL=gemini-2.5-flash
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=db_password
MYSQL_DB=cvevaluator
REDIS_BROKER_URL=redis://localhost:6379/0
REDIS_BACKEND_URL=redis://localhost:6379/1
UPLOAD_DIR=./data/uploads
MAX_UPLOAD_SIZE=10485760
CHROMA_DIR=./data/chroma
CHROMA_COLLECTION=system_docs

```

---

## 💻 How to Run the Project

### 1️⃣ Clone Repository

```bash
git clone https://github.com/mhenryaditya/ai-cv-evaluator.git
cd ai-cv-evaluator
```

### 2️⃣ Install dependencies

```bash
pip install -r requirements.txt
```

### 3️⃣ Ingest system documents

```bash
python -m scripts.ingest_documents
```

### 4️⃣ RRun Redis server

```bash
redis-server
```

### 5️⃣ Run Celery worker

```bash
celery -A celery_worker.celery worker --loglevel=info -P solo -Q default
```

### 6️⃣ Run FastAPI server

```bash
uvicorn app.main:app --reload
```

The server will run at:
📍 http://localhost:8000/

---

## 📡 API Endpoints

Use the Postman collection to test each of the following endpoints from AI-CV-Evaluator.postman_collection.json.

### 1️⃣ Upload Files

| Method | Endpoint  | Description                          |
| :----- | :-------- | :----------------------------------- |
| `POST` | `/upload` | Upload CV and project report (PDFs). |

### 2️⃣ Evaluate Candidate

| Method | Endpoint    | Description                                |
| :----- | :---------- | :----------------------------------------- |
| `POST` | `/evaluate` | Enqueue a job for CV + project evaluation. |

### 3️⃣ Check Job Result

| Method | Endpoint           | Description                                 |
| :----- | :----------------- | :------------------------------------------ |
| `GET`  | `/result/{job_id}` | Retrieve job result and evaluation summary. |

---

## 🧪 Testing

### ✅ Unit & Integration Tests

The project includes automated testing using pytest and FastAPI’s TestClient. Run tests:

```bash
pytest -v tests/test_api.py
```

### 🧩 Manual Testing

Postman can also be used for manual end-to-end verification:

- Upload PDFs via /upload
- Trigger evaluation with /evaluate
- Retrieve job results with /result/{job_id}

---

## 👨‍💻 Developed by

**👤 Muhammad Henry Aditya**  
\*\*💼 [MHAPortfolio](https://mha-portfolio.vercel.app/)
