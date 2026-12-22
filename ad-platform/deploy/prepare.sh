#!/bin/sh
# Run from Linux with openssl and htpasswd installed; no Docker or root required.
set -eu
cd "$(dirname "$0")"
if [ "$#" -ne 1 ]; then
    echo "Usage: sh prepare.sh your-domain.example" >&2
    exit 2
fi
domain=$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')
if ! printf '%s\n' "$domain" | grep -Eq '^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'; then
    echo "Use a DNS hostname only (no scheme, port or path)." >&2
    exit 2
fi
if [ -e .env ] || [ -e runtime/auth/htpasswd ]; then
    echo "Existing configuration found; refusing to overwrite .env or htpasswd." >&2
    exit 2
fi
command -v openssl >/dev/null
command -v htpasswd >/dev/null
umask 077
mkdir -p runtime/acme runtime/certs runtime/auth runtime/certbot-work runtime/certbot-logs
# Nginx worker must read the challenge files and password hashes in the mounts.
chmod 755 runtime/acme runtime/auth
echo "Create a strong outer HTTPS demo password for the gateway user demo."
htpasswd -cB runtime/auth/htpasswd demo
chmod 644 runtime/auth/htpasswd
root_password=$(openssl rand -hex 32)
db_password=$(openssl rand -hex 32)
internal_key=$(openssl rand -hex 32)
sed -e "s/^SITE_DOMAIN=.*/SITE_DOMAIN=$domain/" \
    -e "s/^MYSQL_ROOT_PASSWORD=.*/MYSQL_ROOT_PASSWORD=$root_password/" \
    -e "s/^DB_PASSWORD=.*/DB_PASSWORD=$db_password/" \
    -e "s/^INTERNAL_KEY=.*/INTERNAL_KEY=$internal_key/" \
    .env.example > .env
chmod 600 .env
echo "Created .env and runtime/auth/htpasswd. Review the peer addresses before deployment."
