#!/bin/sh
# Run in the private runtime folder. No model code is fetched or executed.
set -eu
umask 077
url=https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K/resolve/b10cd28e58d6d8460c11b8b69b56f1a9ed2195d2
for f in classes.json THIRD_PARTY_NOTICES.txt README.md model.onnx; do
    curl -fsSL --retry 2 --max-time 300 "$url/$f" -o "$f.part"
done
echo "0f2c02591ac1e85146b8964d33a174f29ecfb52334bf42e3e3bcf91743a46e31  model.onnx.part" | sha256sum -c -
echo "db040636f828b4d676d2cd7754ca02a56784f58fa4108309fa039dde46394daa  classes.json.part" | sha256sum -c -
mv README.md.part BirdTrace.md
mv THIRD_PARTY_NOTICES.txt.part BirdTrace-notices.txt
mv classes.json.part classes.json
mv model.onnx.part model.onnx
