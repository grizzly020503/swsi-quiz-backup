#!/usr/bin/env bash
set -euo pipefail
set +x
umask 077

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 64
}

if [[ -n "${CI:-}" || "${GITHUB_ACTIONS:-}" == "true" ]]; then
  fail "this private-data backup verifier refuses to decrypt backups in CI"
fi

[[ $# -eq 1 ]] || fail "usage: bash scripts/verify_supabase_private_backup_local.sh /path/to/swsi-supabase-private-....tar.age"

bundle="$1"
[[ -f "$bundle" && -s "$bundle" ]] || fail "encrypted bundle not found: $bundle"

: "${SWSI_BACKUP_AGE_IDENTITY_FILE:?Set SWSI_BACKUP_AGE_IDENTITY_FILE to a protected local age identity file outside the repository.}"
[[ -f "$SWSI_BACKUP_AGE_IDENTITY_FILE" && -r "$SWSI_BACKUP_AGE_IDENTITY_FILE" ]] || fail "local age identity file is missing or unreadable"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 - "$repo_root" "$SWSI_BACKUP_AGE_IDENTITY_FILE" <<'PY' || fail "age identity must be outside the Git worktree"
import os, sys
repo, identity = map(os.path.realpath, sys.argv[1:])
raise SystemExit(1 if os.path.commonpath([repo, identity]) == repo else 0)
PY

# A bundle without the matching .sha256 must NEVER be counted as verified.
# Check ciphertext in bounded chunks before invoking the private age decryptor.
python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/private_backup_sidecar_guard.py" "$bundle" || fail "encrypted bundle SHA-256 sidecar verification failed"

for cmd in age python3 tar; do
  command -v "$cmd" >/dev/null 2>&1 || fail "required command not found: $cmd"
done

work_dir="$(mktemp -d "${TMPDIR:-/tmp}/swsi-backup-verify.XXXXXX")"
cleanup() {
  rm -rf "$work_dir"
}
trap cleanup EXIT HUP INT TERM

age -d -i "$SWSI_BACKUP_AGE_IDENTITY_FILE" "$bundle" | python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/private_backup_safe_extract.py" "$work_dir"

for required in roles.sql schema.sql data.sql source-counts.json metadata.json; do
  [[ -s "$work_dir/$required" ]] || fail "decrypted component is missing or empty: $required"
done

python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/private_backup_counts_guard.py" "$work_dir/source-counts.json"

python3 - "$work_dir" <<'PY'
import hashlib
import json
import pathlib
import sys

work = pathlib.Path(sys.argv[1])
metadata = json.loads((work / "metadata.json").read_text(encoding="utf-8"))
counts = json.loads((work / "source-counts.json").read_text(encoding="utf-8"))

if metadata.get("format") != "swsi-supabase-private-backup-v1":
    raise SystemExit("unexpected backup format")
if metadata.get("ci_allowed") is not False:
    raise SystemExit("backup metadata does not preserve local-only policy")
if metadata.get("restore_validation_required") is not True:
    raise SystemExit("backup metadata does not require isolated restore validation")

for name in ("roles.sql", "schema.sql", "data.sql", "source-counts.json"):
    raw = (work / name).read_bytes()
    recorded = metadata["files"][name]
    if len(raw) != int(recorded["bytes"]):
        raise SystemExit(f"{name}: byte-length mismatch")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != recorded["sha256"]:
        raise SystemExit(f"{name}: SHA-256 mismatch")

visible_counts = {
    key: counts.get(key)
    for key in (
        "captured_at_utc",
        "auth_users",
        "feedback_reports",
        "usage_daily_rows",
        "ai_telemetry_client_daily_rows",
        "ai_telemetry_5m_rows",
        "storage_buckets",
        "storage_objects",
    )
}
print("PRIVATE BACKUP BUNDLE STRUCTURE OK")
print("source_git_commit=" + str(metadata.get("source_git_commit")))
print("source_count_baseline=" + json.dumps(visible_counts, ensure_ascii=False, sort_keys=True))
print("NOTE: bundle integrity is not the same as restore proof; perform the isolated restore drill in the runbook.")
PY
