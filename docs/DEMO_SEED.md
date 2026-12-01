# Initial dev dataset import (Phase 10C)

Only the frozen synthetic dataset from December 1, 2026 is accepted: seed 2026, 11,763 items, 5,000 sales, SHA-256 `c882dfa60303f640b5c0f6d2831f39fe53c9009b6c0ddc69b6c3630dbdfb695e`. The complete manifest and export are independently regenerated and compared. See DEMO_DATA.md for schema and synthetic data limitations.

## Offline validation

`python scripts/seed_demo_data.py` uses `_audit/data/retail-demo` (override with `--dataset`). No AWS session is created by default. If the export is absent, generate it with `python scripts/generate_demo_data.py --end-date 2026-12-01 --seed 2026`. Do not regenerate over existing files.

## Deployment-only operation (requires separate approval)

After the new dev stack is deployed, before granting memberships, enabling event consumers, publishing the live application or allowing any other writers, obtain the approved 12-digit account and exact CloudFormation stack ARN. Keep the environment quiescent throughout. The loader fixes profile `novamind`, region `us-east-1`, stack `novamind-retail-dev` and table `novamind-retail-dev-data`.

The operator must explicitly pass `--apply --expected-account ACCOUNT --stack-id STACK_ARN --confirm SEED-NOVAMIND-DEV`. Never use production. The loader verifies STS identity, stack identity/status/tags, table output and resource ownership, table ARN and key schema, disabled event mappings and disabled reconciliation rule. It scans the entire table with strong reads and refuses unexpected or modified records, including memberships and commands. It inserts only missing records with conditional transactional puts, up to 25 items at a time, then verifies all records exactly. No batch overwrite, deletes, or fabricated commands. An interrupted import can be resumed by the same approved operation while the environment remains quiescent; an exact complete import is a no-op. The entire import is not one transaction; do not grant access during an incomplete seed. A consistent scan is not a snapshot or a concurrency lock. No concurrent writers are permitted. Any mismatch requires operator review, never auto-repair or automatic cleanup.

Real Cognito subjects and roles are provisioned separately after data verification, with explicit authorization. No user/membership records are imported here. Cloud API calls, DynamoDB transactional writes and reads may incur charges; local tests use simulated clients only. Do not rerun the initial seed after live operations begin.
