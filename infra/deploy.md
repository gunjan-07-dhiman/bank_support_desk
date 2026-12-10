# Deploy: the minimal-AWS setup, in Mumbai

This is the plan we follow. Only one AWS service is used, **Amazon Bedrock in Mumbai (`ap-south-1`)**, for the
reply drafts. Everything else runs on free plans, with the backend in Vercel's Mumbai region (`bom1`).

| Part | Runs on | Cost |
|---|---|---|
| React screens (`frontend/`) | Vercel project `bank-desk` | Free (Hobby plan) |
| FastAPI backend, with the 8-bit DistilBERT running inside it (`backend/`) | Vercel project `bank-desk-api`, Mumbai (`bom1`, set in `backend/vercel.json`) | Free (Hobby plan) |
| Database: messages, replies, FAQ, LLM cache | Neon Postgres, added from Vercel's Storage tab: Mumbai if listed, else Singapore | Free |
| Model files: `model.onnx`, `tokenizer.json`, `labels.json` | Hugging Face Hub, public repo | Free |
| Reply drafts: Meta Llama 3 70B Instruct, `meta.llama3-70b-instruct-v1:0` | **Amazon Bedrock**, Mumbai `ap-south-1`, in-Region | Pay per use (US$3.18 / 4.20 per million input / output tokens): about ₹0.20 a draft, about US$0.35 for the whole evaluation |

```
Agent's browser
   │
   ▼
Vercel: React screens ──HTTPS──► Vercel: FastAPI + DistilBERT (ONNX)
                                   ├──► Neon Postgres
                                   ├──► Hugging Face Hub: model files, downloaded when the backend starts
                                   └──► Amazon Bedrock in Mumbai: Llama 3 70B writes the reply drafts
```

[aws-runbook.md](aws-runbook.md) describes the full-AWS alternative (Lambda, SageMaker, RDS). We are not using it.

Steps marked **AWS STEP** use the AWS account. Agree as a team before doing them.

---

## What to ask the faculty for

1. **Amazon Bedrock** in Asia Pacific (Mumbai), `ap-south-1`, with **Meta Llama 3 70B Instruct** available.
   - The app calls the model in-Region (`meta.llama3-70b-instruct-v1:0`), with no cross-region profile, so requests
     stay in Mumbai. Newer Llama versions aren't offered in Mumbai.
   - AWS marks this model "Legacy", so check its end-of-life date. Backup if it's retired: Mistral Large 3, also in Mumbai.
2. **One IAM user with a long-lived access key**, allowed only what [bedrock-user-policy.json](bedrock-user-policy.json)
   allows: `bedrock:InvokeModel` on that one model in Mumbai. Either the faculty creates the user and gives us the key,
   or they let us create it (step 3). We delete the key after the presentation.
3. Optional:
   - console sign-in for Rahul, to try the model in the Bedrock playground;
   - a budget alert of about US$5.

We need no other AWS service: no EC2, Lambda, API Gateway, SageMaker, RDS, S3, Secrets Manager or CloudWatch.

Ask these three questions at the same time:
- **Bedrock instead of Groq?** The course brief names Groq for the LLM feature. Is Bedrock accepted instead?
  This affects marks.
- **Learner Lab?** If the access is AWS Academy Learner Lab, its keys are temporary: they stop working when the lab
  session ends. Students usually can't create IAM users there either. Ask whether a normal IAM user key is possible.
- **Vercel or AWS?** Our backend runs on Vercel, not Lambda. Is that acceptable, or must the whole app run on AWS?

---

## Step 0. Merge and set up your laptop (everyone)

- [ ] Gunjan merges the open pull request on GitHub with **Create a merge commit**. The Vercel note in step 5
      explains why it must be a merge commit.
- [ ] Everyone:
  ```bash
  cd ~/bank_support_desk
  git switch main && git pull
  cd backend
  python3.11 -m venv .venv          # first time only
  source .venv/bin/activate
  pip install -r requirements-dev.txt
  pytest                            # all tests pass
  ```

## Step 1. Train the model and upload it (Prayas, about 30 minutes)

- [ ] Download `model/notebooks/train_banking77.ipynb` from GitHub. In Colab: **File → Upload notebook**.
- [ ] **Runtime → Change runtime type → T4 GPU**, then run the cells in order.
- [ ] Notebook step 8 asks for a Hugging Face **write** token. It uploads the model and prints a line like
      `MODEL_REPO=prayas/bank-desk-distilbert-int8`. Send that line to Rahul and Gunjan.
- [ ] Do the "Back on your Mac" commands at the end of the notebook.

**Done when:** the notebook printed test accuracy for the full and the 8-bit model (they should be within about a
point of each other), and the Hugging Face repo shows the three model files.

## Step 2. Run the app on a laptop with the real model (anyone, no AWS)

- [ ] Create `backend/.env`. It is git-ignored: never commit it. Keep comments on their own lines, because text
      after a value becomes part of the value.
  ```
  CLASSIFIER=onnx
  MODEL_REPO=prayas/bank-desk-distilbert-int8
  DRAFTER=fake
  ```
- [ ] Terminal 1:
  ```bash
  cd backend && source .venv/bin/activate
  uvicorn index:app --reload --port 8000
  ```
- [ ] Terminal 2:
  ```bash
  cd frontend && npm install && npm run dev
  ```
- [ ] Open http://localhost:5173 and add a few made-up messages, such as "I lost my card on the bus".
      The first message takes a few seconds while the model downloads (about 67 MB, once).

**Done when:** the inbox shows sensible query types and confidence for your test messages.

## Step 3. AWS access (Rahul, with the faculty) · AWS STEP

- [ ] Send the faculty the request in [What to ask the faculty for](#what-to-ask-the-faculty-for).

When access arrives, sign in to the AWS console and switch the region (top right) to **Asia Pacific (Mumbai)**.
The account may be shared with other students: change nothing you didn't create.
If the faculty gives you a ready-made key instead, do only 3a and skip to step 4.

- [ ] **3a. Try the model.** Amazon Bedrock → **Models** → search `Llama 3 70B` → open **Llama 3 70B Instruct**.
      Check that Mumbai has a tick under **In-Region**, and note the end-of-life date. Then **Workbench** →
      choose Llama 3 70B Instruct → send a test message. If the console asks you to enable or request access, do so.
- [ ] **3b. Policy.** IAM → Policies → Create policy → JSON. Paste [bedrock-user-policy.json](bedrock-user-policy.json),
      then name it `bank-desk-bedrock-invoke`.
- [ ] **3c. User.** IAM → Users → Create user `bank-desk-bedrock`, with no console access. Choose
      **Attach policies directly** and tick `bank-desk-bedrock-invoke`.
- [ ] **3d. Key.** Open the user → Security credentials → Create access key → **Application running outside AWS**.
      Copy both values now: the secret is shown only once. Share them privately, never in GitHub or a chat
      screenshot.
- [ ] **3e. Budget.** Billing and Cost Management → Budgets → Create budget → monthly cost budget, US$5, with your
      email. If the faculty manages billing, ask them to set it.

**Done when:** the playground answers, and you have the access key ID (it starts with `AKIA`) and the secret.

## Step 4. Test the key on a laptop (Rahul)

- [ ] In `backend/.env`, change `DRAFTER=fake` to `DRAFTER=bedrock` and add the key:
  ```
  DRAFTER=bedrock
  BEDROCK_ACCESS_KEY_ID=AKIA...
  BEDROCK_SECRET_ACCESS_KEY=...
  ```
  `BEDROCK_REGION` (`ap-south-1`) and `BEDROCK_MODEL_ID` (`meta.llama3-70b-instruct-v1:0`) already default
  to the right values.
- [ ] Restart uvicorn, open a message and click **Draft reply**.

**Done when:** a draft based on the FAQ appears within a few seconds. If you see "The reply draft could not be
written", see [If something goes wrong](#if-something-goes-wrong).

## Step 5. Put the backend on Vercel (Gunjan)

Vercel's free plan only deploys a private repo for its owner, and only commits made by that owner.
So Gunjan, who owns the repo, creates both Vercel projects. She merges every pull request with
**Create a merge commit**, so the commit on `main` is hers.
If this gets in the way, make the GitHub repo public: it holds no secrets, and the rule then doesn't apply.
Until then, Vercel's preview of someone else's pull request will show as blocked; that's expected.

- [ ] vercel.com → sign up with GitHub → **Add New… → Project** → import `bank_support_desk`.
- [ ] Project name `bank-desk-api`. Set **Root Directory** to `backend`. The framework should show **FastAPI**.
- [ ] Add these Environment Variables before clicking Deploy. Mark the two `BEDROCK_*` keys **Sensitive**.

  | Name | Value |
  |---|---|
  | `CLASSIFIER` | `onnx` |
  | `MODEL_REPO` | from step 1, for example `prayas/bank-desk-distilbert-int8` |
  | `DRAFTER` | `bedrock` |
  | `BEDROCK_REGION` | `ap-south-1` |
  | `BEDROCK_MODEL_ID` | `meta.llama3-70b-instruct-v1:0` |
  | `BEDROCK_ACCESS_KEY_ID` | from step 3 |
  | `BEDROCK_SECRET_ACCESS_KEY` | from step 3 |
  | `CONFIDENCE_THRESHOLD` | `0.5` |

- [ ] **Deploy.** The build should pass. Until the database exists, the backend answers with error 500,
      and its Logs say `DATABASE_URL is not set`.
- [ ] **Add the database.** In the project: **Storage → Create Database → Neon**. Pick region **Mumbai** if it is
      listed, otherwise **Singapore (aws-ap-southeast-1)**, the closest, and the Free plan. Connect it to
      `bank-desk-api`. This adds `DATABASE_URL` for you.
- [ ] **Redeploy:** Deployments → the latest one → ⋯ → Redeploy. New variables only reach new deployments.
- [ ] Check **Settings → Functions → Function Region** says Mumbai (`bom1`). `backend/vercel.json` sets it.
- [ ] Open `https://<your-backend-domain>/api/health`. Copy the domain from the project page.

**Done when:** `/api/health` shows `{"status":"ok","classifier":"onnx","drafter":"meta.llama3-70b-instruct-v1:0"}`.

## Step 6. Put the frontend on Vercel (Gunjan)

- [ ] **Add New… → Project** → the same repo again. Project name `bank-desk`, **Root Directory** `frontend`.
      The framework should show **Vite**.
- [ ] Environment Variable `VITE_API_URL` = the backend address from step 5, such as
      `https://bank-desk-api.vercel.app`. It is built into the page, so after changing it you must redeploy.
- [ ] Deploy, then copy the site address, such as `https://bank-desk.vercel.app`.
- [ ] In `bank-desk-api`: **Settings → Environment Variables**. Add `CORS_ORIGINS` = that exact site address
      (with `https://`, without a `/` at the end), then redeploy the backend.

**Done when:** the live site opens the inbox with no error message.

## Step 7. Test the live link end to end (Rahul)

- [ ] Add five made-up messages. Check each type, then draft, edit and send a reply. The status should change to
      "replied", and the Stats page should count the messages.
- [ ] The first message after a quiet period can take 5–15 seconds while the backend starts and downloads the
      model. Later ones are fast.
- [ ] File anything wrong as a GitHub issue.

## Step 8. Evaluation: BERT vs LLM (Gunjan)

- [ ] Hand-check `eval/data/test_set_154.csv` ([eval/README.md](../eval/README.md), step 1).
- [ ] With `MODEL_REPO` and the Bedrock key in `backend/.env`:
  ```bash
  source backend/.venv/bin/activate
  python -m eval.evaluate --limit 6   # trial run: 6 paid calls
  python -m eval.evaluate             # all 154 messages, a few US cents
  ```
- [ ] Write the one-sentence verdict at the end of `eval/results.md`, then commit `eval/results.md` and
      `eval/data/predictions.csv` through a pull request.

## Step 9. Process files and rehearsal (everyone)

- [ ] The five process files listed in [docs/README.md](../docs/README.md) are in the repo.
- [ ] Rehearse the demo on the live link. Record a two-minute screen video as a backup in case the network fails.

## Step 10. After the presentation (Rahul) · AWS STEP

- [ ] IAM → Users → `bank-desk-bedrock` → Security credentials: deactivate, then delete the access key.
      Or delete the user.
- [ ] In `bank-desk-api` on Vercel, set `DRAFTER=fake` and redeploy, so the site keeps working without AWS.

---

## If something goes wrong

On Vercel, the error details are in the project → **Logs**. On a laptop, look in the uvicorn terminal.

| You see | Likely cause | Fix |
|---|---|---|
| Error 500, and the Logs say `DATABASE_URL is not set` | The Neon database isn't connected yet | Step 5: Storage → Neon, then redeploy |
| New messages show **Unclassified** | The model couldn't load | Check `MODEL_REPO` matches the Hugging Face repo, and that the repo is public. The logs say which file failed |
| "The reply draft could not be written" + `AccessDeniedException` | The policy or the model isn't allowed | Check the policy (step 3b) and that the model works in the playground (step 3a) |
| "The reply draft could not be written" + `UnrecognizedClientException` | The key is wrong | Paste the key again, with no spaces, then redeploy |
| "The reply draft could not be written" + `ValidationException` | Wrong model ID or region | `BEDROCK_REGION=ap-south-1`, `BEDROCK_MODEL_ID=meta.llama3-70b-instruct-v1:0` |
| "The reply draft could not be written" + `ThrottlingException` or a timeout | Too many calls at once, or a slow answer | Wait a few seconds and click **Draft reply** again |
| The site says "Failed to fetch" and the browser console mentions CORS | `CORS_ORIGINS` doesn't match the site address | Step 6: exact address, `https://`, no `/` at the end, then redeploy the backend |
| Vercel says a deployment was **blocked** | A commit on a private repo isn't Gunjan's | Merge with "Create a merge commit", or make the repo public |

## All the settings

| Variable | Where | Value |
|---|---|---|
| `CLASSIFIER` | Vercel, `.env` | `onnx` (`fake` = a stand-in model for building screens) |
| `MODEL_REPO` | Vercel, `.env` | `<hf-user>/bank-desk-distilbert-int8` |
| `ONNX_MODEL_DIR` | `.env` only, optional | A local model folder to use before downloading. Default `../model/artifacts/onnx-int8` |
| `HF_TOKEN` | Optional | Only if the Hugging Face repo is private (read token) |
| `DRAFTER` | Vercel, `.env` | `bedrock` (`fake` = a template reply, no AWS) |
| `BEDROCK_ACCESS_KEY_ID`, `BEDROCK_SECRET_ACCESS_KEY` | Vercel (Sensitive), `.env` | From step 3 |
| `BEDROCK_REGION` | Optional | Default `ap-south-1` (Mumbai) |
| `BEDROCK_MODEL_ID` | Optional | Default `meta.llama3-70b-instruct-v1:0` |
| `CONFIDENCE_THRESHOLD` | Optional | Default `0.5`. Below this, a message is flagged for a person to check |
| `DATABASE_URL` | Vercel, set by Neon | Leave it to Neon. Locally, no value means SQLite in `backend/local.db` |
| `CORS_ORIGINS` | Vercel | The frontend's address. Default `http://localhost:5173` |
| `VITE_API_URL` | Vercel, frontend project | The backend's address. Default `http://localhost:8000` |
