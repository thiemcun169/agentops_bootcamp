#!/bin/bash
# Startup script of the VM "agent-pg-vm" (Compute Engine → Create instance → Advanced → Automation).
# It runs as root at every boot. It installs PostgreSQL once and lets only the VPC subnet of us-central1
# (10.128.0.0/20, where Cloud Run sends its traffic with Direct VPC egress) connect with a password.
# The database user and its password are created by you over SSH (README, Part 3), not here:
# a startup script is readable by anyone who can view the VM.
set -euo pipefail

if ! command -v psql >/dev/null; then
  apt-get update
  apt-get install -y postgresql
fi

CONF_DIR=$(ls -d /etc/postgresql/*/main)
# listen on the VM's internal IP too (default: localhost only)
grep -q "^listen_addresses = '\*'" "$CONF_DIR/postgresql.conf" \
  || echo "listen_addresses = '*'" >> "$CONF_DIR/postgresql.conf"
# database "agent", user "agent", only from the us-central1 subnet, only over TLS (hostssl), password checked with SCRAM.
# Debian's PostgreSQL has TLS on by default (ssl = on, a self-signed certificate made at install).
grep -q "10.128.0.0/20" "$CONF_DIR/pg_hba.conf" \
  || echo "hostssl agent agent 10.128.0.0/20 scram-sha-256" >> "$CONF_DIR/pg_hba.conf"

systemctl restart postgresql
