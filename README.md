# AI Contract Analysis Assistant

Portfolio project built step by step. It provides a React PDF upload page connected to FastAPI, PyMuPDF text extraction and page-aware chunks, Groq summaries, key-field extraction, source-cited Q&A, and preliminary clause risk signals. Q&A embeds each page-aware chunk with `sentence-transformers/all-MiniLM-L6-v2` and retrieves the nearest passages from a Chroma cosine-distance vector database. A deterministic evidence check flags missing/unretrieved page citations, changed numbers, likely negation conflicts, and low lexical support. Uploaded PDFs and their ephemeral vector collection are processed in memory and are not saved by this demo; the embedding model is cached in the API process after its first load.

## Run locally on Windows

For first-time setup, use Command Prompt from the project folder. Copy the example env file once, only if your env file does not exist yet. Do not overwrite it after saving your API key.

```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
notepad .env
python -m uvicorn backend.main:app --reload
```

Start the React frontend in a second terminal. With PowerShell and fnm, initialize fnm for that window, then use `npm.cmd`:

```powershell
fnm env --use-on-cd --shell powershell | Out-String | Invoke-Expression
cd "frontend"
npm.cmd install
npm.cmd run dev
```

In the local `.env` file, add your Groq API key from [Groq Console](https://console.groq.com/keys). Never paste the key into chat or commit `.env`; it is ignored by Git. The project calls Groq's HTTP API with Python's standard library, so the Groq SDK and dotenv package are not required. The model is configurable through `GROQ_MODEL`. Current Groq documentation lists the earlier Llama 3.1/3.3 IDs as deprecated for developer-tier access, so the default uses Groq's documented replacement `openai/gpt-oss-20b`; set a Llama model ID only if your account still has access. See [Groq model availability](https://console.groq.com/docs/models) and [deprecation details](https://console.groq.com/docs/deprecations).

## RAG evaluation

Run the reproducible offline evaluation from the repository root:

```bat
python scripts/evaluate_rag.py
```

The report measures page-level Recall@1, Recall@3, and mean reciprocal rank on six hand-written questions over the fictional three-page sample contract. It also checks five expected outcomes for citation/grounding review. By default it evaluates sentence embeddings + Chroma and reports the actual method used; use `--tfidf` to evaluate the lexical baseline. Use `--json` for machine-readable output.

The evidence check is a transparent heuristic, not semantic entailment or a reliable hallucination detector. It can miss paraphrases, misunderstand negation in context, or mark valid wording for review. Use the cited page in the original contract to verify every important answer.

### Embeddings and vector database

Semantic retrieval is included in the standard requirements. Install the Python dependencies from the repository root:

```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload
```

On first use, Sentence Transformers downloads `sentence-transformers/all-MiniLM-L6-v2`, so internet access is required. For each question, the API embeds the uploaded document's chunks, stores their vectors and page metadata in a temporary Chroma collection, and runs cosine semantic search. The collection is discarded after the request because uploaded contracts are not persisted. The UI shows which retrieval method answered each question; TF-IDF is used only when vector dependencies are unavailable. The selected excerpts are sent to Groq, and the generated answer cites their original page numbers. A separate heuristic reviews claims against those cited excerpts, and the evaluation command checks retrieval ranking plus expected grounding labels.

## Deploy a public demo

Deploy the FastAPI backend as a Render Web Service and the React app as a Vercel project, both connected to this GitHub repository.

### Backend on Render

Use the repository root as the service root directory, `pip install -r requirements.txt` as the build command, and `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` as the start command. Add `GROQ_API_KEY` and `GROQ_MODEL` in the Render service environment. After deploying the frontend, set `CORS_ORIGINS` in Render to its full `https://...vercel.app` origin and redeploy.

### Frontend on Vercel

Import the repository, set the root directory to `frontend`, and add the environment variable `VITE_API_URL` with the Render backend URL (for example, `https://your-service.onrender.com`). Deploy, then copy the Vercel URL to share the demo. Keep the Groq key only in Render; never add it to a `VITE_` variable or commit it.

Render's free web services can sleep after inactivity and may take about a minute to wake up. They have an ephemeral filesystem; this demo processes uploaded PDFs in memory and does not save them. This is a public demo without sign-in, so anyone with the link can make requests to the backend and use its configured Groq API key.

Open the local URL printed by Vite (normally `http://localhost:5173`). The API docs are available at `http://localhost:8000/docs`. The ingestion functions are in `src/contract_assistant/ingest.py`; retrieval is in `src/contract_assistant/retrieval.py`; upload, summary, and question endpoints are in `backend/main.py`. This stage handles text-based PDFs. Image-only scanned documents need OCR, which can be added later. Summaries and questions send extracted contract text or retrieved excerpts to Groq. Do not use confidential documents with the hosted API.

For a safe demo document, run `python scripts/create_sample_contract.py` from the project root. It creates `data/sample_contract.pdf`, a three-page agreement with fictional names and terms used by the RAG evaluation.
