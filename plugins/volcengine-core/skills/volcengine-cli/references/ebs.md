# EBS Service Notes

## Existing Volumes Are Often ECS System Disks

`ve storageebs DescribeVolumes` returned an existing system volume attached to an ECS instance. Treat every existing volume as a user resource; never detach or delete it during smoke tests.

## CLI Query and Field Pitfalls

`DescribeSnapshots` defaults to small pages (`PageSize=10`). Use `MaxResults=100` with `NextToken`, or `DescribeSnapshotsUsage` for account-wide counts and storage totals; do not extrapolate the first page.

Inspect one unfiltered JSON item from `DescribeSnapshots` before writing `--query`. Snapshot retention is returned in `RetentionDays` and `CreationTime`; do not project an absent or `null` `ExpirationTime` field and infer permanent retention.

Use `ve storage_ebs DescribePlacementGroups` and `CreatePlacementGroup` for EBS placement groups rather than ECS `DescribeDeploymentSets`.

## Billing and Behavior Gotchas

Verify EBS pricing, spec thresholds, and lifecycle preconditions in official documentation (`volcengine-knowledge-search`) before computing costs or asserting constraints:

- **`TSSD_TL0` extra throughput unit**: Extra throughput is billed in `MBps` (`1 MB/s = 8 MBps`) rather than raw `MB/s`; verify current unit pricing in EBS extra-performance docs before comparing against base-capacity expansion.
- **`DeleteProtection` semantics**: `DeleteProtection=true` triggers automatic protection-snapshot creation on `DeleteVolume` rather than hard-blocking deletion; verify delete-time behavior in official docs before advising on volume protection.

## Lifecycle Risk

`CreateVolume` is billable. If lifecycle testing is approved, use a small postpaid data disk, never attach it to a non-test instance, delete it immediately, and verify the test volume disappears from `DescribeVolumes`. When required write parameters are missing or candidate volumes are ambiguous, stop and confirm instead of guessing or probing limits with invalid live writes.
