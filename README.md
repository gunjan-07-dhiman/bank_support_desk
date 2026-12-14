# Bank Support Desk


An AI support desk for a bank. Each customer message is sorted into one of the 77
Banking77 query types by a fine-tuned DistilBERT model, and an LLM on Amazon Bedrock
drafts a reply from the bank's FAQ. A support agent edits and approves every reply.


All messages in this project are made up. Never paste real customer data.


## Live demo


| | Address |
|---|---|
| App (React) | https://bank-desk.vercel.app |
| API (FastAPI) | https://bank-desk-api.vercel.app (check: `/api/health`) |


The first message after a quiet period can take 10–30 seconds while the backend loads the model.
The live site has its own database (Neon), separate from anyone's laptop.


## Architecture (minimal AWS)


```
Agent's browser
 │
 ▼
Vercel ── React (Vite) screens frontend/ project "bank-desk"
 │ HTTPS
 ▼
Vercel ── FastAPI backend + DistilBERT (ONNX, 8-bit) backend/ project "bank-desk-api" (Mumbai, bom1)
 ├──► Neon Postgres: messages, replies, FAQ, LLM cache
 ├──► Hugging Face Hub: the model files model/
 └──► AWS Lambda in Mumbai: the way to Bedrock infra/bedrock_proxy/
 └──► Amazon Bedrock in Mumbai: reply drafts (gpt-oss-120b)
```


Everything except Bedrock and that one small function runs on free plans. The full-AWS design (the whole
backend on Lambda, SageMaker, RDS) is kept in infra/aws-runbook.md for reference;
we don't deploy it.


The course brief names Groq for the LLM. The faculty approved Amazon Bedrock instead.


## Folders


| Folder | What is in it | Owner |
|---|---|---|
| `backend/` | FastAPI app, database tables, the ONNX classifier, the Bedrock client, tests | Rahul (Bedrock part: Gunjan) |
| `frontend/` | React screens: inbox, message view with reply editor, daily stats | Rahul |
| `model/` | Colab notebook: fine-tune DistilBERT, export 8-bit ONNX, upload to Hugging Face | Prayas |
| `eval/` | The 154-message hand-checked test set and the BERT vs LLM evaluation | Gunjan |
| `infra/` | `deploy.md`: the deploy steps we follow; the Lambda function that calls Bedrock, and its IAM policy | Rahul |
| `docs/` | The five process files (grilling, PRD, review), plus `CONTEXT.md` at the repo root | Gunjan |


## The model


Fine-tuned in `model/notebooks/train_banking77.ipynb` (Colab, T4 GPU) on Banking77,
then exported to ONNX and shrunk to 8 bit so it fits inside the Vercel backend.
The files are public on Hugging Face: `Lucky00700/bank-desk-distilbert-int8`.


| Model | Accuracy | Macro F1 |
|---|---|---|
| Full DistilBERT (Banking77 test split) | 92.31% | 92.33% |
| 8-bit ONNX (what the app runs) | 92.01% | 92.03% |


The 8-bit model costs 0.3 points of accuracy and takes about 13.6 ms per message on a CPU.


Messages whose top confidence is below `CONFIDENCE_THRESHOLD` (0.5) are flagged **Needs review**.


## How reply drafts work


- The draft uses only the FAQ entries for the message's query type. If the FAQ doesn't answer the question,
 the reply says a colleague will follow up. It never states a policy the FAQ doesn't contain.
- If a message is flagged **Needs review**, the draft doesn't answer from the guessed type. It politely asks the
 customer for more detail. When the agent corrects the type, **Draft reply** uses that type's FAQ as usual.
- Drafts are plain text, because the reply box is plain text. Any Markdown is removed before the draft is shown.
- The agent always edits and approves. Nothing is sent without that click.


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


Every new terminal window needs `source .venv/bin/activate` again. The prompt should show `(.venv)`.


Frontend (Terminal 2):


```bash
cd frontend
npm install
npm run dev
```


Open http://localhost:5173. The frontend calls http://localhost:8000 by default.


To use the real model or LLM, copy `backend/.env.example` to `backend/.env` and set:


```
CLASSIFIER=onnx
MODEL_REPO=Lucky00700/bank-desk-distilbert-int8
DRAFTER=bedrock
BEDROCK_PROXY_URL=...
BEDROCK_PROXY_SECRET=...
```


The first message downloads the model (about 67 MB, once). Ask the team for the two `BEDROCK_PROXY_*` values.
They are secret: they go only in `backend/.env` (which is git-ignored) and in Vercel, never in the repo.
Without `DATABASE_URL`, the backend saves messages in `backend/local.db`.


See infra/deploy.md, steps 2 and 4, for every setting.


## Tests


```bash
cd backend && source .venv/bin/activate
pytest # backend: API, FAQ, settings, ONNX model loading, Bedrock client
cd .. && python -m pytest eval/tests # evaluation: scoring and test-set handling
cd frontend && npm run build # frontend compiles
```


GitHub runs all three on every pull request (`.github/workflows/ci.yml`).


If the model can't be loaded, a new message is still saved: it is marked "unclassified"
and flagged for a person to choose the type.


## Deploying


Follow infra/deploy.md step by step. It starts with what to ask the faculty for, and each
step says who does it and what "done" looks like.


What is deployed now:


1. **Backend:** Vercel project `bank-desk-api`, root folder `backend`, region Mumbai (`bom1`).
 Settings: `CLASSIFIER`, `MODEL_REPO`, `DRAFTER`, `BEDROCK_PROXY_URL`, `BEDROCK_PROXY_SECRET`,
 `CONFIDENCE_THRESHOLD` and `CORS_ORIGINS` (the frontend's address). `DATABASE_URL` comes from Neon.
2. **Database:** Neon Postgres, added from the Storage tab of the backend project.
3. **Frontend:** Vercel project `bank-desk`, root folder `frontend`, with `VITE_API_URL` set to the backend's address.
4. **Bedrock:** the Lambda function in Mumbai, called with a shared secret.


Vercel deploys from Prayas's fork (`Prayas00700/bank_support_desk`). After code changes are merged here,
use **Sync fork** on the fork's GitHub page and Vercel redeploys.


After the presentation, delete the Lambda function, its secret, and the Hugging Face write token used for training.


## How we will know it works


1. Inbox → classify → draft → edit → send → status "replied" works on the live link. **Done and checked.**
2. BERT matches or beats the LLM on accuracy and macro F1 over the 154 checked messages
 (`eval/`). **Not run yet.**
3. The five process files are in the repo (`docs/README.md`).