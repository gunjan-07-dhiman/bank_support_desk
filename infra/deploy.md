# Deploy: the minimal-AWS setup, in Mumbai

This is the plan we follow. AWS is used only for the reply drafts: **Amazon Bedrock in Mumbai (`ap-south-1`)**,
reached through one small **Lambda function** there, because the course account gives students no access keys.
Everything else runs on free plans, with the backend in Vercel's Mumbai region (`bom1`).

| Part | Runs on | Cost |
|---|---|---|
| React screens (`frontend/`) | Vercel project `bank-desk` | Free (Hobby plan) |
| FastAPI backend, with the 8-bit DistilBERT running inside it (`backend/`) | Vercel project `bank-desk-api`, Mumbai (`bom1`, set in `backend/vercel.json`) | Free (Hobby plan) |
| Database: messages, replies, FAQ, LLM cache | Neon Postgres, added from Vercel's Storage tab: Mumbai if listed, else Singapore | Free |
| Model files: `model.onnx`, `tokenizer.json`, `labels.json` | Hugging Face Hub, public repo | Free |
| The backend's way to Bedrock: one small function, [bedrock_proxy/lambda_function.py](bedrock_proxy/lambda_function.py) | **AWS Lambda** `bank-desk-bedrock-proxy`, Mumbai | A few cents at most |
| Reply drafts: OpenAI gpt-oss-120b, `openai.gpt-oss-120b-1:0` | **Amazon Bedrock**, Mumbai `ap-south-1`, in-Region | Pay per use: a fraction of a rupee per draft, well under US$1 for the whole evaluation |

```
Agent's browser
   │
   ▼
Vercel: React screens ──HTTPS──► Vercel: FastAPI + DistilBERT (ONNX)
                                   ├──► Neon Postgres
                                   ├──► Hugging Face Hub: model files, downloaded when the backend starts
                                   └──► AWS Lambda in Mumbai: bank-desk-bedrock-proxy (checks our secret)
                                          └──► Amazon Bedrock in Mumbai: gpt-oss-120b writes the reply drafts
```

[aws-runbook.md](aws-runbook.md) describes the full-AWS alternative (the whole backend on Lambda, SageMaker, RDS).
We are not using it.

Steps marked **AWS STEP** use the AWS account. Agree as a team before doing them.

---

## The course AWS account (checked 10 Dec 2026)

We sign in to the institute's account as IAM users in the group `Students`. The group's policies set the rules:

- **Mumbai only** (`tapmi-guardrails`). Everything outside ap-south-1 is blocked, except models reached through a
  cross-region profile started from Mumbai.
- **Only these models can be called:** gpt-oss-20b, gpt-oss-120b, Amazon Nova Micro and Lite, Claude Haiku 4.5 and 5.5.
  - **We use gpt-oss-120b** (`openai.gpt-oss-120b-1:0`): it runs inside Mumbai, it's Active and it's cheap. It
    answered every test from CloudShell.
  - Backup: Claude Haiku 4.5 through the India profile, `in.anthropic.claude-haiku-4-5-20251001-v1:0`. Switching
    means changing the function's `MODEL_ID`, its role's policy and `BEDROCK_MODEL_ID` together.
  - Claude Haiku 5.5 answered once, then failed with an AWS Marketplace error. Don't rely on it.
- **No access keys.** Students can't create IAM users, access keys or Bedrock API keys. And `tapmi-base` blocks
  everything but your own password and MFA settings when a request has no MFA, which is always the case for an
  access key.
- **Lambda functions (in Mumbai) and roles are allowed** (`tapmi-access`). Every new role must carry the faculty's
  permissions boundary `tapmi/tapmi-boundary` (`tapmi-role-guard`). The Lambda console's "Create a new role" option
  doesn't add it and is refused, so step 3 creates the role from CloudShell, with the boundary. The boundary lets a
  role use the course services in Mumbai (Bedrock with the same model list, Lambda, logs, S3 and so on), and no IAM.
- Small sizes only (`tapmi-limits`), and the faculty's own resources are protected (`tapmi-protect`).

So the backend reaches Bedrock through **one small Lambda function in Mumbai**,
[bedrock_proxy/lambda_function.py](bedrock_proxy/lambda_function.py). Its role may call gpt-oss-120b and nothing else
([bedrock-invoke-policy.json](bedrock-invoke-policy.json)), and the function answers only requests that carry our
secret. No AWS key exists anywhere, and the faculty doesn't need to create anything.

What to ask the faculty:

1. **Bedrock instead of Groq?** The course brief names Groq for the LLM feature. Is Bedrock accepted instead?
   This affects marks. gpt-oss-120b is also one of the models Groq offers.
2. Optional: a budget alert of about US$5 on the account; students can't create budgets.

When you write, also tell them we run one Lambda function, `bank-desk-bedrock-proxy`, in Mumbai, and that we delete
it after the presentation.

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

## Step 3. Create the Bedrock function in Mumbai (Rahul or Prayas, in CloudShell, about 10 minutes) · AWS STEP

- [ ] Send the faculty the questions in [The course AWS account](#the-course-aws-account-checked-10-dec-2026).

Sign in to the AWS console, switch the region (top right) to **Asia Pacific (Mumbai)** and open **CloudShell**
(the `>_` icon in the top bar). The account is shared with other students: change nothing you didn't create.
Paste one whole block at a time. Each block sets the names it needs, so it still works after CloudShell restarts.
If a block prints an error, stop and check [If something goes wrong](#if-something-goes-wrong) before going on.

- [x] **3a. Try the model.** Done on 10 Dec: gpt-oss-120b answered from CloudShell in Mumbai.
- [x] **3b. The function's role.** Done on 10 Dec. It may call gpt-oss-120b in Mumbai and write its logs, nothing else; its inline
      policy is [bedrock-invoke-policy.json](bedrock-invoke-policy.json). The block creates the role only if it
      doesn't exist yet. Then it prints the role's boundary and policies, and the faculty's boundary, which limits
      what any role may do.
  ```bash
  export AWS_PAGER=""; set +H; cd ~
  ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
  BOUNDARY=arn:aws:iam::$ACCOUNT:policy/tapmi/tapmi-boundary
  ROLE=bank-desk-bedrock-proxy-role
  aws iam get-role --role-name $ROLE --query Role.Arn --output text 2>/dev/null ||
    aws iam create-role --role-name $ROLE --permissions-boundary $BOUNDARY \
      --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
      --query Role.Arn --output text
  aws iam attach-role-policy --role-name $ROLE \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  aws iam put-role-policy --role-name $ROLE --policy-name invoke-gpt-oss-120b \
    --policy-document '{"Version":"2012-10-17","Statement":[{"Sid":"InvokeGptOss120bOnlyInMumbai","Effect":"Allow","Action":"bedrock:InvokeModel","Resource":"arn:aws:bedrock:ap-south-1::foundation-model/openai.gpt-oss-120b-1:0"}]}'
  echo "== the role's boundary and policies"
  aws iam get-role --role-name $ROLE --query Role.PermissionsBoundary.PermissionsBoundaryArn --output text
  aws iam list-attached-role-policies --role-name $ROLE --query 'AttachedPolicies[].PolicyName' --output text
  aws iam list-role-policies --role-name $ROLE --query PolicyNames --output text
  echo "== the faculty's boundary"
  aws iam get-policy-version --policy-arn $BOUNDARY \
    --version-id $(aws iam get-policy --policy-arn $BOUNDARY --query Policy.DefaultVersionId --output text) \
    --query PolicyVersion.Document --output json
  ```
- [x] **3c. Upload the code.** Done on 10 Dec. In CloudShell: **Actions → Upload file** → pick `infra/bedrock_proxy/lambda_function.py`
      from your copy of the repo. It lands in your CloudShell home folder.
- [x] **3d. The function, its web address, and a test.** Done on 10 Dec: the test returned a reply from
      gpt-oss-120b without its reasoning, and the call without the secret was refused. Anyone can reach the address, but the function answers
      only requests that carry the secret. At the end, the first answer should contain a reply about the lost card,
      and the second should be `{"error": "missing or wrong x-proxy-secret header"}`.
  ```bash
  export AWS_PAGER=""; set +H; cd ~
  ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
  ROLE=bank-desk-bedrock-proxy-role
  FN=bank-desk-bedrock-proxy
  sleep 10   # a new role takes a few seconds before Lambda can use it
  zip -j bedrock-proxy.zip lambda_function.py
  aws lambda create-function --region ap-south-1 --function-name $FN \
    --runtime python3.13 --architectures arm64 --handler lambda_function.lambda_handler \
    --role arn:aws:iam::$ACCOUNT:role/$ROLE --zip-file fileb://bedrock-proxy.zip \
    --timeout 45 --memory-size 256 \
    --environment "Variables={PROXY_SECRET=$(openssl rand -hex 32)}" \
    --query FunctionArn --output text
  aws lambda wait function-active-v2 --region ap-south-1 --function-name $FN
  aws lambda create-function-url-config --region ap-south-1 --function-name $FN --auth-type NONE \
    --query FunctionUrl --output text
  aws lambda add-permission --region ap-south-1 --function-name $FN --statement-id url-public \
    --action lambda:InvokeFunctionUrl --principal "*" --function-url-auth-type NONE --output text
  aws lambda add-permission --region ap-south-1 --function-name $FN --statement-id url-invoke \
    --action lambda:InvokeFunction --principal "*" --invoked-via-function-url --output text
  URL=$(aws lambda get-function-url-config --region ap-south-1 --function-name $FN --query FunctionUrl --output text)
  SECRET=$(aws lambda get-function-configuration --region ap-south-1 --function-name $FN \
    --query Environment.Variables.PROXY_SECRET --output text)
  curl -s "$URL" -H "content-type: application/json" -H "x-proxy-secret: $SECRET" \
    -d '{"system":[{"text":"You are a polite bank support agent. Reply in plain text, under 40 words."}],"messages":[{"role":"user","content":[{"text":"I lost my card on the bus."}]}]}'
  echo; curl -s "$URL" -d '{}'; echo
  ```
  If you run it a second time, the parts made the first time answer `ResourceConflictException` (they already
  exist). That's harmless: the test at the end still runs.
- [ ] **3e. The two values for the backend.** Share them privately, never in GitHub, a chat or a screenshot.
  ```bash
  FN=bank-desk-bedrock-proxy
  echo "BEDROCK_PROXY_URL=$(aws lambda get-function-url-config --region ap-south-1 --function-name $FN --query FunctionUrl --output text)"
  echo "BEDROCK_PROXY_SECRET=$(aws lambda get-function-configuration --region ap-south-1 --function-name $FN --query Environment.Variables.PROXY_SECRET --output text)"
  ```

**Done when:** the test in 3d shows a reply, and you have the two lines from 3e.

To change the function's code later, upload the new `lambda_function.py`, then:
```bash
cd ~ && zip -j bedrock-proxy.zip lambda_function.py
aws lambda update-function-code --region ap-south-1 --function-name bank-desk-bedrock-proxy --zip-file fileb://bedrock-proxy.zip
```

## Step 4. Test the function from a laptop (Rahul)

- [ ] In `backend/.env`, change `DRAFTER=fake` to `DRAFTER=bedrock` and add the two lines from step 3e:
  ```
  DRAFTER=bedrock
  BEDROCK_PROXY_URL=https://...lambda-url.ap-south-1.on.aws/
  BEDROCK_PROXY_SECRET=...
  ```
  `BEDROCK_MODEL_ID` already defaults to the function's model, `openai.gpt-oss-120b-1:0`.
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
- [ ] Add these Environment Variables before clicking Deploy. Mark `BEDROCK_PROXY_SECRET` **Sensitive**.

  | Name | Value |
  |---|---|
  | `CLASSIFIER` | `onnx` |
  | `MODEL_REPO` | from step 1, for example `prayas/bank-desk-distilbert-int8` |
  | `DRAFTER` | `bedrock` |
  | `BEDROCK_PROXY_URL` | from step 3e |
  | `BEDROCK_PROXY_SECRET` | from step 3e |
  | `CONFIDENCE_THRESHOLD` | `0.5` |

- [ ] **Deploy.** The build should pass. Until the database exists, the backend answers with error 500,
      and its Logs say `DATABASE_URL is not set`.
- [ ] **Add the database.** In the project: **Storage → Create Database → Neon**. Pick region **Mumbai** if it is
      listed, otherwise **Singapore (aws-ap-southeast-1)**, the closest, and the Free plan. Connect it to
      `bank-desk-api`. This adds `DATABASE_URL` for you.
- [ ] **Redeploy:** Deployments → the latest one → ⋯ → Redeploy. New variables only reach new deployments.
- [ ] Check **Settings → Functions → Function Region** says Mumbai (`bom1`). `backend/vercel.json` sets it.
- [ ] Open `https://<your-backend-domain>/api/health`. Copy the domain from the project page.

**Done when:** `/api/health` shows `{"status":"ok","classifier":"onnx","drafter":"openai.gpt-oss-120b-1:0"}`.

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
- [ ] With `MODEL_REPO` and the two `BEDROCK_PROXY_*` lines in `backend/.env`:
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

## Step 10. After the presentation (Rahul or Prayas) · AWS STEP

- [ ] In `bank-desk-api` on Vercel, set `DRAFTER=fake` and redeploy, so the site keeps working without AWS.
- [ ] In CloudShell, in Mumbai, delete the function (its web address goes with it), its logs and its role:
  ```bash
  aws lambda delete-function --region ap-south-1 --function-name bank-desk-bedrock-proxy
  aws logs delete-log-group --region ap-south-1 --log-group-name /aws/lambda/bank-desk-bedrock-proxy
  aws iam delete-role-policy --role-name bank-desk-bedrock-proxy-role --policy-name invoke-gpt-oss-120b
  aws iam detach-role-policy --role-name bank-desk-bedrock-proxy-role \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  aws iam delete-role --role-name bank-desk-bedrock-proxy-role
  ```

---

## If something goes wrong

On Vercel, the error details are in the project → **Logs**. On a laptop, look in the uvicorn terminal.

| You see | Likely cause | Fix |
|---|---|---|
| Error 500, and the Logs say `DATABASE_URL is not set` | The Neon database isn't connected yet | Step 5: Storage → Neon, then redeploy |
| New messages show **Unclassified** | The model couldn't load | Check `MODEL_REPO` matches the Hugging Face repo, and that the repo is public. The logs say which file failed |
| "The reply draft could not be written", and the Logs say `HTTP 403: {"error": "missing or wrong x-proxy-secret header"}` | `BEDROCK_PROXY_SECRET` doesn't match the function's secret | Copy it again from step 3e, with no spaces, then redeploy |
| ... `HTTP 403: {"Message":"Forbidden"}` | The function's web address lacks its two permissions | Run the two `add-permission` lines of step 3d again |
| ... `HTTP 502: AccessDeniedException` | The role may not call this model, or the faculty's boundary blocks it | Check step 3b ran without errors, and read the faculty's boundary it printed |
| ... `HTTP 400: this function only calls ...` | `BEDROCK_MODEL_ID` names another model than the function's | Delete `BEDROCK_MODEL_ID`, so it defaults to gpt-oss-120b |
| ... `HTTP 502: ThrottlingException`, `HTTP 504` or a timeout | Too many calls at once, or a slow answer | Wait a few seconds and click **Draft reply** again |
| Step 3b: `create-role` fails with "explicit deny in ... tapmi-role-guard" | The role was made without the faculty's boundary | Use the command exactly as written: it includes `--permissions-boundary` |
| Step 3d: "The role defined for the function cannot be assumed by Lambda" | The new role isn't usable yet | Wait 30 seconds and paste block 3d again |
| Step 3d: `argument --function-name: expected one argument` | The names at the top of the block weren't set (only part of it was pasted) | Paste the whole block again, from `export AWS_PAGER` |
| Step 3d: `Unknown options: --invoked-via-function-url` | CloudShell's AWS CLI is older than this option | `aws lambda delete-function-url-config --region ap-south-1 --function-name bank-desk-bedrock-proxy`, then in the console: Lambda → `bank-desk-bedrock-proxy` → Configuration → Function URL → Create function URL → Auth type **NONE** → Save. The console adds both permissions |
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
| `BEDROCK_PROXY_URL`, `BEDROCK_PROXY_SECRET` | Vercel (the secret Sensitive), `.env` | From step 3e |
| `BEDROCK_MODEL_ID` | Optional | Default `openai.gpt-oss-120b-1:0`, the function's model. Leave it unset |
| `BEDROCK_ACCESS_KEY_ID`, `BEDROCK_SECRET_ACCESS_KEY`, `BEDROCK_REGION` | Not used | Only if someone gives us an access key instead; then leave `BEDROCK_PROXY_URL` empty. Its IAM user must not be in `Students`, whose MFA rule blocks access keys |
| `PROXY_SECRET`, `MODEL_ID` | The Lambda function's own variables | Set in step 3d. `MODEL_ID` defaults to `openai.gpt-oss-120b-1:0` |
| `CONFIDENCE_THRESHOLD` | Optional | Default `0.5`. Below this, a message is flagged for a person to check |
| `DATABASE_URL` | Vercel, set by Neon | Leave it to Neon. Locally, no value means SQLite in `backend/local.db` |
| `CORS_ORIGINS` | Vercel | The frontend's address. Default `http://localhost:5173` |
| `VITE_API_URL` | Vercel, frontend project | The backend's address. Default `http://localhost:8000` |
