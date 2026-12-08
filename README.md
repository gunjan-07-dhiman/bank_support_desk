# Bank Support Desk

An AI support desk for a bank. Each customer message is sorted into one of the 77
Banking77 query types by a fine-tuned DistilBERT model, and an LLM on Amazon Bedrock
drafts a reply from the bank's FAQ. A support agent edits and approves every reply.

All messages in this project are made up. Never paste real customer data.

## Architecture (option C)

```
Agent's browser
   │
   ▼
Vercel ── React (Vite) screens            frontend/
   │  HTTPS
   ▼
API Gateway (HTTP API)
   │
   ▼
AWS Lambda ── FastAPI backend             backend/
   ├──► SageMaker endpoint: DistilBERT (ONNX, 8-bit)    model/
   ├──► Amazon Bedrock: reply drafts (Llama)
   └──► Amazon RDS PostgreSQL: messages, replies, FAQ, LLM cache
IAM roles · Secrets Manager (DB password) · CloudWatch logs · S3 (model file)
```

## Folders

| Folder | What is in it | Owner |
|---|---|---|
| `backend/` | FastAPI app, database tables, SageMaker and Bedrock clients, tests, Lambda Dockerfile | Rahul (Bedrock part: Gunjan) |
| `frontend/` | React screens: inbox, message view with reply editor, daily stats | Rahul |
| `model/` | Colab notebook to fine-tune DistilBERT and export 8-bit ONNX; SageMaker inference code and deploy script | Prayas |
| `eval/` | The 154-message hand-checked test set and the BERT vs LLM evaluation | Gunjan |
| `infra/` | AWS runbook (every AWS step, in order), IAM policy, deploy script | Rahul |
| `docs/` | The five process files (grilling, PRD, review), plus `CONTEXT.md` at the repo root | Gunjan |

## Run it on your laptop (no AWS needed)

The backend runs locally with SQLite and stand-in ("fake") model and LLM, so you can
build and test the screens before anything is on AWS.

Backend (Terminal 1):

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --reload --port 8000
```

Frontend (Terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The frontend calls http://localhost:8000 by default.

To use the real model or LLM, set the variables in `backend/.env.example`
(`CLASSIFIER=sagemaker`, `DRAFTER=bedrock`, and so on).

## Tests

```bash
cd backend && source .venv/bin/activate
pytest                                  # backend: API, FAQ, settings, SageMaker and Bedrock clients
cd .. && python -m pytest eval/tests    # evaluation: scoring and test-set handling
cd frontend && npm run build            # frontend compiles
```

GitHub runs all three on every pull request (`.github/workflows/ci.yml`).

If the model endpoint cannot be reached, a new message is still saved: it is marked "unclassified"
and flagged for a person to choose the type.

## Going to AWS

Follow [infra/aws-runbook.md](infra/aws-runbook.md) step by step. Each AWS step says
who does it and what "done" looks like.

## How we will know it works

1. Inbox → classify → draft → edit → send → status "replied" works on the live link.
2. BERT matches or beats the LLM on accuracy and macro F1 over the 154 checked messages
   (`eval/`).
3. The five process files are in the repo (`docs/README.md`).
