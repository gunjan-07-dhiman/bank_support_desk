#!/usr/bin/env bash
# Builds model.tar.gz for SageMaker from the notebook's output.
#
# 1. In Colab, the notebook downloads onnx-int8.zip.
# 2. Unzip it into model/artifacts/onnx-int8/ (model.onnx, tokenizer.json, labels.json).
# 3. Run:  bash model/package_model.sh
set -euo pipefail
cd "$(dirname "$0")"
export COPYFILE_DISABLE=1   # macOS: keep hidden "._" metadata files out of the archive

SRC=artifacts/onnx-int8
for f in model.onnx tokenizer.json labels.json; do
  [ -f "$SRC/$f" ] || { echo "Missing $SRC/$f. Unzip onnx-int8.zip into $SRC first."; exit 1; }
done

python3 -c "import json,sys; n=len(json.load(open('$SRC/labels.json'))); sys.exit(0 if n==77 else f'labels.json has {n} labels, expected 77')"

BUILD=artifacts/package
rm -rf "$BUILD" && mkdir -p "$BUILD/code"
cp "$SRC"/model.onnx "$SRC"/tokenizer.json "$SRC"/labels.json "$BUILD/"
cp sagemaker/code/inference.py sagemaker/code/requirements.txt "$BUILD/code/"
tar -czf artifacts/model.tar.gz -C "$BUILD" .
echo "Built model/artifacts/model.tar.gz:"
tar -tzf artifacts/model.tar.gz
ls -lh artifacts/model.tar.gz
