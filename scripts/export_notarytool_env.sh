#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${REPO_ROOT}/scripts/.notarytool.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  cat <<'EOF' >&2
[export_notarytool_env] Missing scripts/.notarytool.env
Copy scripts/notarytool.env.example to scripts/.notarytool.env and fill in:
  APPLE_API_KEY_ID
  APPLE_API_KEY_ISSUER
  APPLE_API_KEY_PATH (absolute path to AuthKey_<KEYID>.p8)
EOF
  exit 1
fi

set -a
source "${ENV_FILE}"
set +a

if [[ -z "${APPLE_API_KEY_ID:-}" || -z "${APPLE_API_KEY_ISSUER:-}" || -z "${APPLE_API_KEY_PATH:-}" ]]; then
  echo "[export_notarytool_env] One or more required variables are empty." >&2
  exit 1
fi

if [[ ! -f "${APPLE_API_KEY_PATH}" ]]; then
  echo "[export_notarytool_env] APPLE_API_KEY_PATH does not point to a file: ${APPLE_API_KEY_PATH}" >&2
  exit 1
fi

echo "[export_notarytool_env] Ready. Environment exports:"
echo "  APPLE_API_KEY_ID=${APPLE_API_KEY_ID}"
echo "  APPLE_API_KEY_ISSUER=${APPLE_API_KEY_ISSUER}"
echo "  APPLE_API_KEY_PATH=${APPLE_API_KEY_PATH}"
echo "
Reminder: run 'source scripts/export_notarytool_env.sh' in each shell before npm run build."
