#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

if [[ ${EGO_ACCEPT_TERMS:-} != true ]]; then
    echo 'Read https://extensions.gnome.org/upload/ and explicitly accept the developer terms before submitting.' >&2
    exit 1
fi
: "${EGO_USERNAME:?Set the EGO_USERNAME GitHub secret}"
: "${EGO_PASSWORD:?Set the EGO_PASSWORD GitHub secret}"
bundle=${1:?Usage: publish-ego.sh EXTENSION_ZIP}
[[ -f "$bundle" ]] || { echo "Bundle not found: $bundle" >&2; exit 1; }

token=$(curl --silent --show-error --fail --connect-timeout 15 --max-time 60 \
    --data-urlencode "login=$EGO_USERNAME" --data-urlencode "password=$EGO_PASSWORD" \
    https://extensions.gnome.org/api/v1/accounts/login/ | jq -er '.token.token | select(type == "string" and length > 0)')
if [[ ${GITHUB_ACTIONS:-} == true ]]; then
    printf '::add-mask::%s\n' "$token"
fi

response=$(mktemp)
trap 'rm -f "$response"' EXIT
status=$(curl --silent --show-error --connect-timeout 15 --max-time 60 \
    --header "Authorization: Token $token" \
    --form "source=@$bundle;type=application/zip" \
    --form shell_license_compliant=true --form tos_compliant=true \
    --output "$response" --write-out '%{http_code}' \
    https://extensions.gnome.org/api/v1/extensions)
if [[ "$status" != 201 ]]; then
    echo "GNOME submission failed (HTTP $status)." >&2
    jq -r '.detail // "See the GNOME Extensions upload page for account or review requirements."' "$response" >&2 || true
    exit 1
fi
echo 'Uploaded to GNOME Extensions. Publication remains subject to GNOME review.'
