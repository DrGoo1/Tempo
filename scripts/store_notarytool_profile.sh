#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
  cat <<'EOF' >&2
Usage: ./scripts/store_notarytool_profile.sh <profile-name> <apple-id-email> <team-id>
Example:
  ./scripts/store_notarytool_profile.sh TrackScribeProfile you@example.com TEAMID1234

This wraps `xcrun notarytool store-credentials` and securely prompts for
an app-specific password (generated at appleid.apple.com).
EOF
  exit 1
fi

PROFILE_NAME="$1"
APPLE_ID="$2"
TEAM_ID="$3"

read -s -p "Paste the app-specific password for ${APPLE_ID}: " APP_PASSWORD
echo

if [[ -z "${APP_PASSWORD}" ]]; then
  echo "[store_notarytool_profile] Password cannot be empty." >&2
  exit 1
fi

xcrun notarytool store-credentials "${PROFILE_NAME}" \
  --apple-id "${APPLE_ID}" \
  --team-id "${TEAM_ID}" \
  --password "${APP_PASSWORD}" >/dev/null

echo "[store_notarytool_profile] Stored credentials under profile '${PROFILE_NAME}'."
echo "Add 'export APPLE_NOTARYTOOL_PROFILE=${PROFILE_NAME}' to your shell before npm run build."
