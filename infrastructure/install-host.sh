#!/usr/bin/env bash
# Invoked by the stack on its new Ubuntu 24.04 host.
set -euo pipefail
cd /opt/payproof
: "${PAYPROOF_VOLUME:?CloudFormation data volume ID required}"
[[ "$PAYPROOF_VOLUME" =~ ^vol-[[:xdigit:]]+$ ]]
disk="/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_${PAYPROOF_VOLUME/-/}"
for attempt in {1..120}; do
  [[ -b "$disk" ]] && break
  sleep 2
done
[[ -b "$disk" ]] || { echo "Expected data volume unavailable"; exit 1; }
if ! blkid "$disk" >/dev/null; then
  # Refuse any partition, mounted device, or recognizable signature.
  [[ "$(lsblk --noheadings --output NAME "$disk" | wc -l)" -eq 1 ]]
  [[ -z "$(lsblk --noheadings --output MOUNTPOINTS "$disk" | tr -d ' ')" ]]
  [[ -z "$(wipefs --noheadings --output TYPE "$disk")" ]]
  mkfs.ext4 -L payproof-data "$disk"
fi
[[ "$(blkid -o value -s TYPE "$disk")" == ext4 ]]
uuid="$(blkid -o value -s UUID "$disk")"
install -d /var/lib/payproof
if ! grep -Fq "UUID=$uuid /var/lib/payproof " /etc/fstab; then
  echo "UUID=$uuid /var/lib/payproof ext4 defaults,nodev,nosuid,noexec 0 2" >> /etc/fstab
fi
mountpoint -q /var/lib/payproof || mount /var/lib/payproof
[[ "$(findmnt -n -o UUID /var/lib/payproof)" == "$uuid" ]]
id payproof >/dev/null 2>&1 || useradd --system --home-dir /var/lib/payproof --shell /usr/sbin/nologin payproof
chown payproof:payproof /var/lib/payproof
chmod 0700 /var/lib/payproof
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt -r infrastructure/requirements-cloud.txt
install -m 0640 -o root -g payproof /dev/null /etc/payproof.env
cat >/etc/payproof.env <<EOF
PAYPROOF_DEMO=0
PAYPROOF_DATA_DIR=/var/lib/payproof
PAYPROOF_KMS_KEY_ID=$PAYPROOF_KMS_KEY_ID
PAYPROOF_OCR_PROVIDER=$PAYPROOF_OCR_PROVIDER
PAYPROOF_BEDROCK_MODEL_ID=$PAYPROOF_BEDROCK_MODEL_ID
AWS_DEFAULT_REGION=$AWS_DEFAULT_REGION
EOF
cat >/usr/local/bin/payproof-manage <<'SH'
#!/bin/sh
set -eu
set -a
. /etc/payproof.env
cd /opt/payproof
exec .venv/bin/python -m backend.manage "$@"
SH
chmod 0755 /usr/local/bin/payproof-manage
sudo -u payproof /usr/local/bin/payproof-manage init
install -m 0644 infrastructure/payproof.service /etc/systemd/system/payproof.service
systemctl daemon-reload
systemctl enable --now payproof.service
for attempt in {1..40}; do
  if curl -fsS --max-time 3 http://127.0.0.1:8000/ -o /dev/null; then
    echo "PayProof serves the local frontend"
    exit 0
  fi
  sleep 2
done
echo "PayProof startup failed. Inspect journalctl -u payproof."
exit 1
