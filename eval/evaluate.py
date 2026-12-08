"""BERT vs LLM on the same 154 hand-checked messages.

Both models get exactly the same messages and the same 77 labels:
  BERT  the fine-tuned DistilBERT (SageMaker endpoint, or the ONNX file locally)
  LLM   zero-shot on Bedrock: the prompt lists all 77 labels and asks for one

Writes:
  eval/results.md           the table for the slides
  eval/data/predictions.csv  every message with both predictions

Usage (from the repo root, with backend/.venv active):
  python -m eval.evaluate --bert onnx --model-dir model/artifacts/onnx-int8 --llm none   # no AWS
  python -m eval.evaluate --bert sagemaker --llm bedrock --limit 6                       # AWS STEP: trial run
  python -m eval.evaluate --bert sagemaker --llm bedrock                                 # AWS STEP: all 154

AWS STEP: --bert sagemaker and --llm bedrock call billable AWS services (154 calls each).
"""

import argparse
import csv
import statistics
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]  # so `eval` and the backend's `app` both import

from app.labels import LABELS, pretty  # noqa: E402

from eval.scoring import normalize_llm_label, score  # noqa: E402

TEST_SET = ROOT / "eval" / "data" / "test_set_154.csv"
PREDICTIONS = ROOT / "eval" / "data" / "predictions.csv"
RESULTS = ROOT / "eval" / "results.md"

ZERO_SHOT_SYSTEM = (
    "You sort bank customer messages into exactly one query type. "
    "Answer with the query type name only, copied exactly from the list. No explanation."
)


def zero_shot_prompt(text: str) -> str:
    return "Query types:\n" + "\n".join(LABELS) + f"\n\nMessage: {text}\n\nQuery type:"


def load_test_set(path: Path = TEST_SET) -> list[dict]:
    # utf-8-sig copes with the byte-order mark Excel adds when it saves a CSV.
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    unchecked = sum(not (r.get("checked") or "").strip() for r in rows)
    if unchecked:
        print(f"WARNING: {unchecked} of {len(rows)} rows are not hand-checked yet (column 'checked').")
    for r in rows:
        corrected = (r.get("correct_label") or "").strip()
        # A hand-typed correction may differ in case or spacing; match it to a real label.
        r["gold"] = normalize_llm_label(corrected, LABELS) if corrected else r["label"].strip()
        if r["gold"] not in LABELS:
            raise SystemExit(f"Row {r['id']}: '{corrected or r['label']}' is not one of the 77 labels")
    return rows


def timed(fn, text):
    start = time.perf_counter()
    result = fn(text)
    return result, (time.perf_counter() - start) * 1000


def run_bert(rows, kind: str, model_dir: str, endpoint: str):
    from app.classifier import OnnxClassifier, SageMakerClassifier

    clf = OnnxClassifier(model_dir) if kind == "onnx" else SageMakerClassifier(endpoint)
    preds, times = [], []
    for r in rows:
        pred, ms = timed(clf.predict, r["text"])
        preds.append(pred.label)
        times.append(ms)
    return preds, times


def run_llm(rows, model_id: str, region: str, delay: float):
    from app.drafter import BedrockDrafter

    llm = BedrockDrafter(model_id=model_id, region=region)
    preds, raw, times = [], [], []
    for i, r in enumerate(rows, 1):
        for attempt in range(3):
            try:
                answer, ms = timed(lambda t: llm.complete(ZERO_SHOT_SYSTEM, zero_shot_prompt(t)), r["text"])
                break
            except Exception as exc:  # throttling: wait and retry
                if attempt == 2:
                    raise
                print(f"  retrying message {i}: {exc}")
                time.sleep(5 * (attempt + 1))
        raw.append(answer)
        preds.append(normalize_llm_label(answer, LABELS))
        times.append(ms)
        if i % 20 == 0:
            print(f"  LLM: {i}/{len(rows)}")
        time.sleep(delay)
    return preds, raw, times


def row(name, metrics, times):
    return (f"| {name} | {metrics['accuracy']:.1%} | {metrics['macro_f1']:.3f} | "
            f"{statistics.median(times):.0f} ms | {metrics['invalid']} |")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bert", choices=["onnx", "sagemaker"], default="onnx")
    parser.add_argument("--model-dir", default=str(ROOT / "model" / "artifacts" / "onnx-int8"))
    parser.add_argument("--endpoint", default="bank-desk-bert")
    parser.add_argument("--llm", choices=["bedrock", "none"], default="bedrock")
    parser.add_argument("--llm-model", default="meta.llama3-3-70b-instruct-v1:0")
    parser.add_argument("--llm-region", default="ap-south-1")
    parser.add_argument("--delay", type=float, default=0.5, help="seconds between LLM calls")
    parser.add_argument("--limit", type=int, help="only the first N messages: a cheap trial run before all 154")
    args = parser.parse_args()

    rows = load_test_set()[: args.limit]
    gold = [r["gold"] for r in rows]

    print(f"BERT ({args.bert}) on {len(rows)} messages…")
    bert_pred, bert_ms = run_bert(rows, args.bert, args.model_dir, args.endpoint)
    bert = score(gold, bert_pred, LABELS)

    lines = [
        f"# BERT vs LLM on {len(rows)} hand-checked messages",
        "",
        f"Run on {date.today().isoformat()}. Same messages and same 77 query types for both.",
        "",
        "| Model | Accuracy | Macro F1 | Time per message (median) | Answers not on the list |",
        "|---|---|---|---|---|",
        row(f"DistilBERT, fine-tuned, 8-bit ONNX ({args.bert})", bert, bert_ms),
    ]

    llm_shown = llm_raw = [""] * len(rows)  # stays empty when --llm none
    if args.llm == "bedrock":
        print(f"LLM ({args.llm_model}) zero-shot on {len(rows)} messages…")
        llm_pred, llm_raw, llm_ms = run_llm(rows, args.llm_model, args.llm_region, args.delay)
        llm = score(gold, llm_pred, LABELS)
        lines.append(row(f"{args.llm_model}, zero-shot (Bedrock)", llm, llm_ms))
        llm_shown = [p or "INVALID" for p in llm_pred]

    lines += [
        "",
        "Time for BERT on SageMaker and for the LLM includes the network round trip.",
        "Macro F1 averages the F1 of all 77 types equally; with 2 messages per type it is noisy.",
        "",
        "**What goes in production:** _write one sentence here after reading the table._",
    ]

    wrong = [(r, b) for r, b in zip(rows, bert_pred) if b != r["gold"]]
    if wrong:
        lines += ["", "## BERT's mistakes", "", "| Message | Correct | BERT said |", "|---|---|---|"]
        lines += [f"| {r['text']} | {pretty(r['gold'])} | {pretty(b)} |" for r, b in wrong]

    RESULTS.write_text("\n".join(lines) + "\n")
    with PREDICTIONS.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "text", "gold", "bert", "llm", "llm_raw_answer"])
        for r, b, shown, raw in zip(rows, bert_pred, llm_shown, llm_raw):
            writer.writerow([r["id"], r["text"], r["gold"], b, shown, raw])

    print("\n".join(lines[:9]))
    print(f"\nWrote {RESULTS.relative_to(ROOT)} and {PREDICTIONS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
