# Evaluation: BERT vs LLM

**Owner:** Gunjan

1. **Check the test set by hand.** Open `data/test_set_154.csv` (Excel or Google Sheets is fine). For each row,
   read the message and its label. Put `yes` in `checked`. If the label is wrong, write the right one in
   `correct_label` and say why in `notes`. Banking77 has look-alike types (for example `pending_transfer` vs
   `transfer_timing`), so expect to find a few. Those findings are good material for the presentation.
   Row 45 is also in the training data; consider swapping it for another message of the same type.
2. **Run BERT** once Prayas has uploaded the model (no AWS needed). Put `MODEL_REPO=...` in `backend/.env`
   (the script then downloads the model), or unzip Prayas's `onnx-int8.zip` into `model/artifacts/onnx-int8/`:
   ```bash
   source backend/.venv/bin/activate
   python -m eval.evaluate --llm none
   ```
3. **Run BERT and the LLM.** This needs the two `BEDROCK_PROXY_*` lines in `backend/.env` (`infra/deploy.md`, step 4):
   ```bash
   python -m eval.evaluate --limit 6   # trial run: 6 paid calls, a fraction of a US cent
   python -m eval.evaluate             # all 154 messages
   ```
4. Read `results.md`, then write the one-sentence production verdict at its end.

Rules the script follows: both models see the same 154 messages and the same 77 labels; an LLM answer
that is not one of the 77 labels counts as wrong (it is listed as `INVALID` in `data/predictions.csv`);
time per message is the median; BERT runs on your computer, and the LLM time includes the round trip to AWS.

Tests: `python -m pytest eval/tests`
