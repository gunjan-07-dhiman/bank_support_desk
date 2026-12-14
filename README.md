# Bank Support Desk

An AI support desk for a bank. Each customer message is sorted into one of the 77
Banking77 query types by a fine-tuned DistilBERT model, and an LLM on Amazon Bedrock
drafts a reply from the bank's FAQ. A support agent edits and approves every reply.

All messages in this project are made up. Never paste real customer data.

## Architecture (minimal AWS)

```
Agent's browser
   │
   ▼
Vercel ── React (Vite) screens                         frontend/
   │  HTTPS
   ▼
Vercel ── FastAPI backend + DistilBERT (ONNX, 8-bit)   backend/  (Mumbai, bom1)
   ├──► Neon Postgres: messages, replies, FAQ, LLM cache
   ├──► Hugging Face Hub: the model files              model/
   └──► AWS Lambda in Mumbai: the way to Bedrock       infra/bedrock_proxy/
          └──► Amazon Bedrock in Mumbai: reply drafts (gpt-oss-120b)
```

Everything except Bedrock and that one small function runs on free plans. The full-AWS design (the whole
backend on Lambda, SageMaker, RDS) is kept in [infra/aws-runbook.md](infra/aws-runbook.md) for reference;
we don't deploy it.

## Folders

| Folder | What is in it | Owner |
|---|---|---|
| `backend/` | FastAPI app, database tables, the ONNX classifier, the Bedrock client, tests | Rahul (Bedrock part: Gunjan) |
| `frontend/` | React screens: inbox, message view with reply editor, daily stats | Rahul |
| `model/` | Colab notebook: fine-tune DistilBERT, export 8-bit ONNX, upload to Hugging Face | Prayas |
| `eval/` | The 154-message hand-checked test set and the BERT vs LLM evaluation | Gunjan |
| `infra/` | `deploy.md`: the deploy steps we follow; the Lambda function that calls Bedrock, and its IAM policy | Rahul |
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
uvicorn index:app --reload --port 8000
```

Frontend (Terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The frontend calls http://localhost:8000 by default.

To use the real model or LLM, put the settings in `backend/.env` (`CLASSIFIER=onnx`, `DRAFTER=bedrock`, and so on):
see [infra/deploy.md](infra/deploy.md), steps 2 and 4.

## Tests

```bash
cd backend && source .venv/bin/activate
pytest                                  # backend: API, FAQ, settings, ONNX model loading, Bedrock client
cd .. && python -m pytest eval/tests    # evaluation: scoring and test-set handling
cd frontend && npm run build            # frontend compiles
```

GitHub runs all three on every pull request (`.github/workflows/ci.yml`).

If the model can't be loaded, a new message is still saved: it is marked "unclassified"
and flagged for a person to choose the type.

## Deploying

Follow [infra/deploy.md](infra/deploy.md) step by step. It starts with what to ask the faculty for, and each
step says who does it and what "done" looks like.

## How we will know it works

1. Inbox → classify → draft → edit → send → status "replied" works on the live link.
2. BERT matches or beats the LLM on accuracy and macro F1 over the 154 checked messages
   (`eval/`).
3. The five process files are in the repo (`docs/README.md`).
