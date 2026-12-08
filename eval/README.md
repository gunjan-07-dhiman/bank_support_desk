# Evaluation: BERT vs LLM

**Owner:** Gunjan

1. **Check the test set by hand.** Open `data/test_set_154.csv` (Excel or Google Sheets is fine). For each row,
   read the message and its label. Put `yes` in `checked`. If the label is wrong, write the right one in
   `correct_label` and say why in `notes`. Banking77 has look-alike types (for example `pending_transfer` vs
   `transfer_timing`), so expect to find a few. Those findings are good material for the presentation.
   Row 45 is also in the training data; consider swapping it for another message of the same type.
2. **Run BERT locally** once Prayas has the model (no AWS needed):
   ```bash
   source backend/.venv/bin/activate
   pip install -r backend/requirements-onnx.txt
   python -m eval.evaluate --bert onnx --llm none
   ```
3. **Run both on AWS** (AWS step 8 in `infra/aws-runbook.md`):
   ```bash
   python -m eval.evaluate --bert sagemaker --llm bedrock
   ```
4. Read `results.md`, then write the one-sentence production verdict at its end.

Rules the script follows: both models see the same 154 messages and the same 77 labels; an LLM answer
that is not one of the 77 labels counts as wrong (it is listed as `INVALID` in `data/predictions.csv`);
time per message is the median, and for SageMaker and Bedrock it includes the network round trip.

Tests: `python -m pytest eval/tests`
