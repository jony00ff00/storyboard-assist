#!/bin/sh
# Rebuilds webapp/static/vendor/anthropic-sdk.js: the official Anthropic
# TypeScript SDK bundled for plain browser JS (no build step in the app).
# The app loads it only when a writer turns on the Claude pass.
set -e
VER=${1:-latest}
DIR=$(mktemp -d)
cd "$DIR"
npm init -y >/dev/null
npm install "@anthropic-ai/sdk@$VER" esbuild >/dev/null
printf 'import Anthropic from "@anthropic-ai/sdk";\nwindow.Anthropic = Anthropic;\n' > entry.js
npx esbuild entry.js --bundle --minify --format=iife --platform=browser --target=es2020 --outfile=bundle.js
V=$(node -p 'require("@anthropic-ai/sdk/package.json").version')
OUT="$OLDPWD/webapp/static/vendor"
mkdir -p "$OUT"
{ echo "/*! @anthropic-ai/sdk $V (Apache-2.0, https://github.com/anthropics/anthropic-sdk-typescript). Browser bundle made by scripts/build_sdk_bundle.sh; sets window.Anthropic. */"; cat bundle.js; } > "$OUT/anthropic-sdk.js"
cp node_modules/@anthropic-ai/sdk/LICENSE "$OUT/anthropic-sdk.LICENSE"
echo "built @anthropic-ai/sdk $V"
