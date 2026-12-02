#!/bin/sh
# Create .env from .env.example and fill every empty secret with a random value. Never overwrites .env.
set -eu
cd "$(dirname "$0")"

if [ -f .env ]; then
  echo ".env already exists; leaving it alone."
  exit 0
fi

hex() { openssl rand -hex "$1"; }

sed \
  -e "s/^OPENID_CLIENT_SECRET=$/OPENID_CLIENT_SECRET=$(hex 24)/" \
  -e "s/^OPENID_SESSION_SECRET=$/OPENID_SESSION_SECRET=$(hex 32)/" \
  -e "s/^KEYCLOAK_ADMIN_PASSWORD=$/KEYCLOAK_ADMIN_PASSWORD=$(hex 12)/" \
  -e "s/^TEST_USER_PASSWORD=$/TEST_USER_PASSWORD=$(hex 8)/" \
  -e "s/^CREDS_KEY=$/CREDS_KEY=$(hex 32)/" \
  -e "s/^CREDS_IV=$/CREDS_IV=$(hex 16)/" \
  -e "s/^JWT_SECRET=$/JWT_SECRET=$(hex 32)/" \
  -e "s/^JWT_REFRESH_SECRET=$/JWT_REFRESH_SECRET=$(hex 32)/" \
  -e "s/^MEILI_MASTER_KEY=$/MEILI_MASTER_KEY=$(hex 32)/" \
  -e "s/^MONGO_ROOT_PASSWORD=$/MONGO_ROOT_PASSWORD=$(hex 24)/" \
  .env.example > .env
chmod 600 .env

echo "Wrote .env. Set LUMEN_BASE_URL, LUMEN_DEFAULT_MODEL and LUMEN_API_KEY in it before starting."
echo "Local Keycloak logins (alice has mcp-user, bob doesn't) use TEST_USER_PASSWORD from .env."
