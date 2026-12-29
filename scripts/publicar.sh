#!/usr/bin/env bash
# Publica o bot na AWS. Uso: scripts/publicar.sh SEU_ID_DO_TELEGRAM
# Mostra as mudanças e pede confirmação antes de aplicar.
set -euo pipefail
cd "$(dirname "$0")/.."
dono="${1:?Informe o seu ID do Telegram}"

# Só o código do bot vai no pacote: nada de rotina.db, .env ou testes.
rm -rf build
mkdir -p build/rotina
cp rotina/*.py build/rotina/

sam deploy \
  --template-file template.yaml \
  --stack-name bot-rotina \
  --region us-east-2 \
  --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --confirm-changeset \
  --no-fail-on-empty-changeset \
  --parameter-overrides "DonoId=$dono"
