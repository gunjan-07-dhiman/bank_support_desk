# AWS runbook: every AWS step, in order

> **Not used.** We deploy with the minimal-AWS setup in [deploy.md](deploy.md): Vercel, Neon, Hugging Face,
> and from AWS only Bedrock, reached through one small Lambda function. This file is the full-AWS alternative
> (the whole backend on Lambda, SageMaker, RDS), kept for reference.

Everything outside this file runs on a laptop with no AWS at all (`CLASSIFIER=fake`, `DRAFTER=fake`).
The steps below are the only ones that touch AWS. **Each one creates resources in the teacher's
account, and some bill by the hour. Before running a step, the team agrees it is time to run it.**
Tick each step when done and write down the IDs it gives you in the table at the end.

Region for everything: **Asia Pacific (Mumbai) `ap-south-1`**, unless step 1 says Bedrock needs another one.

| Step | What | Who | Bills by the hour? |
|---|---|---|---|
| 0 | Access, CLI, budget alert | Each person / Rahul | No |
| 1 | Check Bedrock models | Gunjan | No (pay per call) |
| 2 | S3 bucket for the model | Prayas | No (tiny storage) |
| 3 | IAM roles | Rahul | No |
| 4 | SageMaker endpoint | Prayas | **Yes** (unless serverless) |
| 5 | RDS PostgreSQL | Rahul | **Yes** |
| 6 | Network: security groups and endpoints / NAT | Rahul | **Yes** |
| 7 | Lambda from the container image | Rahul | No (pay per call) |
| 8 | API Gateway | Rahul | No (pay per call) |
| 9 | Vercel frontend | Rahul | No |
| 10 | Evaluation run | Gunjan | No (pay per call) |
| 11 | **Shut down after the presentation** | All | Stops billing |

---

## 0. Access, CLI and budget alert  `[ ]`

- [ ] The teacher has confirmed: Bedrock is accepted in place of Groq; Mumbai is fine; the budget limit is: ______
- [ ] Each person: sign in to the console, switch to Mumbai, turn on MFA, create an access key (CLI).
- [ ] Each person: `brew install awscli`, then `aws configure` (region `ap-south-1`, output `json`).
- [ ] Each person: `aws sts get-caller-identity` prints the account number.
- [ ] Rahul: Billing → Budgets → create a monthly cost budget with email alerts to all three.

## 1. Bedrock: which model can we use?  `[ ]`  (Gunjan)

```bash
aws bedrock list-foundation-models --region ap-south-1 --by-provider meta \
  --query "modelSummaries[].modelId"
aws bedrock list-inference-profiles --region ap-south-1 --query "inferenceProfileSummaries[].inferenceProfileId"
```

Pick the Llama 3.3 70B ID if it is listed. Otherwise take the closest model shown, or an
inference profile (an ID starting with `apac.` or `us.`). Test it:

```bash
aws bedrock-runtime converse --region ap-south-1 --model-id MODEL_ID \
  --messages '[{"role":"user","content":[{"text":"Say hello in five words."}]}]'
```

If you get "access denied" or "model not enabled", open Bedrock → Model access in the console and
request it. Write the working model ID and region below; they become `BEDROCK_MODEL_ID` and `BEDROCK_REGION`.

## 2. S3 bucket for the model  `[ ]`  (Prayas)

```bash
aws s3 mb s3://sagemaker-bank-desk-YOURNAME --region ap-south-1
```

Bucket names are global, so add something unique. Keep the word `sagemaker` in the name: the standard
SageMaker role may only read buckets with that word in their name. Keep "Block all public access" on (the default).

## 3. IAM roles  `[ ]`  (Rahul)

**SageMaker role** (console → IAM → Roles → Create role → AWS service → SageMaker):
- Name `bank-desk-sagemaker-role`. Attach `AmazonSageMakerFullAccess`. It can read our bucket because the
  bucket name contains "sagemaker" (step 2).

**Lambda role** (Create role → AWS service → Lambda):
- Name `bank-desk-lambda-role`. Attach `AWSLambdaVPCAccessExecutionRole` (logs to CloudWatch + VPC access).
- Add an inline policy from `infra/lambda-policy.json`. Replace `ACCOUNT_ID`, and `RDS_SECRET_ARN` after step 5.

## 4. SageMaker endpoint for BERT  `[ ]`  (Prayas) — bills by the hour

Needs `model/artifacts/model.tar.gz` (see `model/notebooks/train_banking77.ipynb` and `model/package_model.sh`).

Decide first: **serverless** (cheap for a demo: scales to zero, first call after a quiet spell takes a few seconds)
or **always-on instance** (what the proposal describes; bills every hour).

```bash
source backend/.venv/bin/activate
pip install -r model/requirements-deploy.txt
python model/deploy_endpoint.py --bucket sagemaker-bank-desk-YOURNAME \
  --role-arn arn:aws:iam::ACCOUNT_ID:role/bank-desk-sagemaker-role --serverless
python model/test_endpoint.py
```

Takes 5–10 minutes. `test_endpoint.py` should print sensible query types for five sample messages.

**Before the demo (serverless only):** run `python model/test_endpoint.py` a minute or two before you present.
A serverless endpoint that has been idle takes several seconds to wake up. If it is still waking when a message
arrives, the app keeps the message, marks it "unclassified" and asks the agent to choose the type.

## 5. RDS PostgreSQL  `[ ]`  (Rahul) — bills by the hour

Console → RDS → Create database:
- Standard create · PostgreSQL (latest 16.x or 17.x) · Template: **Free tier** or **Dev/Test**
- DB instance identifier `bank-desk-db` · Master username `bankdesk_admin`
- Credentials management: **Managed in AWS Secrets Manager** (no password in code, ever)
- Instance `db.t4g.micro` · Storage 20 GB · **Single-AZ** for the demo (the proposal's two zones is the
  production setup: say so in the Q&A rather than paying for it now)
- Connectivity: default VPC · Public access **No** · new security group `bank-desk-rds-sg`
- Additional configuration → Initial database name **`bankdesk`**

Write down the endpoint host and the secret ARN (Secrets Manager → the `rds!db-…` secret).
The backend creates its tables on first start; there is no migration step.

## 6. Network  `[ ]`  (Rahul) — bills by the hour

The Lambda must sit in the same VPC as the database, and from there it must still reach SageMaker,
Bedrock and Secrets Manager.

1. Create security group `bank-desk-lambda-sg` (no inbound rules).
2. Edit `bank-desk-rds-sg`: inbound PostgreSQL 5432 from `bank-desk-lambda-sg`.
3. Choose **one**:
   - **A. VPC endpoints** (cheaper; works if the model ID from step 1 answered with `--region ap-south-1`,
     whether it is a Mumbai model or an `apac.` inference profile): VPC → Endpoints →
     create *Interface* endpoints for `com.amazonaws.ap-south-1.sagemaker.runtime`,
     `com.amazonaws.ap-south-1.bedrock-runtime` and `com.amazonaws.ap-south-1.secretsmanager`, in the default VPC
     subnets, with a security group allowing HTTPS 443 from `bank-desk-lambda-sg`. Private DNS on.
   - **B. NAT gateway** (the proposal's design; needed only if Bedrock must be called in a region other than
     Mumbai, i.e. `BEDROCK_REGION` is not `ap-south-1`): needs private subnets with
     a route to a NAT gateway in a public subnet. Ask for help before doing this one; it is the fiddliest step.

## 7. Lambda  `[ ]`  (Rahul)

Needs Docker Desktop running.

```bash
bash infra/deploy_backend.sh
```

Then console → Lambda → Create function → **Container image** → pick `bank-desk-api:latest`:
- Name `bank-desk-api` · Architecture **x86_64** (not arm64: the image is built for x86_64) · Execution role `bank-desk-lambda-role`
- Configuration → General: memory **1024 MB**, timeout **30 s** (Bedrock drafts can take several seconds)
- Configuration → VPC: default VPC, its subnets, security group `bank-desk-lambda-sg`
- Configuration → Environment variables:

| Key | Value |
|---|---|
| `CLASSIFIER` | `sagemaker` |
| `SAGEMAKER_ENDPOINT` | `bank-desk-bert` |
| `DRAFTER` | `bedrock` |
| `BEDROCK_MODEL_ID` | from step 1 |
| `BEDROCK_REGION` | from step 1 |
| `DB_SECRET_ARN` | from step 5 |
| `DB_HOST` | from step 5 |
| `DB_NAME` | `bankdesk` |
| `CONFIDENCE_THRESHOLD` | `0.5` (Prayas/Gunjan may change it after the evaluation) |
| `CORS_ORIGINS` | the Vercel URL from step 9 (add it then) |

Later code changes: `bash infra/deploy_backend.sh --update`.

## 8. API Gateway  `[ ]`  (Rahul)

Console → API Gateway → Create API → **HTTP API** → Integration: Lambda `bank-desk-api` → Route: `ANY /{proxy+}` →
stage `$default` with auto-deploy. Copy the Invoke URL and check:

```bash
curl https://XXXX.execute-api.ap-south-1.amazonaws.com/api/health
```

It should say `"classifier":"sagemaker"` and show the Bedrock model ID.

**Protect the budget.** The API has no login, so anyone with the URL could trigger paid Bedrock calls.
In the API's page: Protect → Throttling → set the default route to **rate 5** requests per second and **burst 10**.
Share the URL only with the team and the instructor.

## 9. Vercel  `[ ]`  (Rahul)

vercel.com → Add New Project → import the repo → **Root directory `frontend`** → Framework Vite →
Environment variable `VITE_API_URL` = the API Gateway URL from step 8 → Deploy.
Then add the Vercel URL to the Lambda's `CORS_ORIGINS` (step 7) and run the whole flow on the live link.

## 10. Evaluation on AWS  `[ ]`  (Gunjan)

After the test set is hand-checked (`eval/README.md`):

```bash
python -m eval.evaluate --bert sagemaker --llm bedrock --llm-model MODEL_ID --llm-region REGION
```

## 11. Shut down after the presentation  `[ ]`  (All)

```bash
python model/deploy_endpoint.py --delete
```

Then in the console: delete the RDS database (skip the final snapshot unless the teacher wants one),
the NAT gateway and its Elastic IP **or** the three VPC endpoints, and empty and delete the S3 bucket.
Lambda, API Gateway and ECR cost nothing when idle but can be deleted too. Check Billing the next day.

---

## IDs we created

| Thing | Value |
|---|---|
| Account ID | |
| Bedrock model ID / region | |
| S3 bucket | |
| SageMaker role ARN | |
| Lambda role ARN | |
| RDS endpoint host | |
| RDS secret ARN | |
| API Gateway URL | |
| Vercel URL | |
