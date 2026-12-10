# vePFS Service Notes

## Sensitive Field Masking

`ve vepfs DescribeMountServices` natively includes `Nodes[].DefaultPassword` in raw JSON responses. Always use native `--query` field projection so `DefaultPassword` is excluded before anything is printed to stdout. Never call `DescribeMountServices` without `--query` (including paginated or filtered queries) and never dump raw `Node` objects via Python/`jq` or pipe raw output through `head` / temporary files, as unfiltered output or parser errors can expose plaintext passwords:

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME="<agent-id>" VE_SKILL_NAME="volcengine-cli" \
  ve vepfs DescribeMountServices --region cn-beijing --PageNumber 1 --PageSize 100 --output json \
  --query 'Result.MountServices[*].{MountServiceId:MountServiceId,MountServiceName:MountServiceName,ZoneId:ZoneId,Status:Status,MountMode:MountMode,VpcId:VpcId,SubnetId:SubnetId,Project:Project,VersionNumber:VersionNumber,CreateTime:CreateTime,AttachFileSystems:AttachFileSystems,NodeIds:Nodes[*].NodeId}'
```

## CLI and API Contract Pitfalls

`TagResources`, `UntagResources`, and `ListTagsForResources` expect lowercase `ResourceType=filesystem`. Report only parameter values actually executed when describing failed attempts.

`DescribeAudits` returns a skeleton object (`FileSystemId`, `FileSystemName`, `StoreType`, `ZoneId`) without `AuditId` or `Status` when no audit policy exists on the filesystem. Treat the absence of `AuditId` and `Status` as audit not configured rather than an active policy.

`DescribeDataFlowBandwidth` reports `Bandwidth` alongside `BandwidthMax` (the instance's allowed DataFlow ceiling in `500 MB/s` steps capped by `WriteBandwidth`). When `Bandwidth` equals `BandwidthMax`, the instance is already at its maximum permitted DataFlow tier—do not diagnose the remainder below `WriteBandwidth` as manual throttling, and do not confuse filesystem `ReadBandwidth`/`WriteBandwidth` with DataFlow bandwidth.

`DescribeLensTasks` and other list APIs default to small pages (`PageSize=10`). Check `TotalCount` or paginate all pages before reporting account-wide totals.

Count bound filesystems for each mount service directly from its `AttachFileSystems` array. Use binary `1024` for `GiB` to `TiB` conversions.

Verify per-task-type DataFlow constraints (such as whether `Inventory` tasks support TLS log analysis, or feature invite/whitelist requirements) and distinguish whole-filesystem default file-count ceilings from per-fileset `MaxInodeNum` limits in official documentation (`volcengine-knowledge-search`) rather than inferring from generic API schemas.

## Cross-Product TOS Integration

When inspecting DataFlow-linked TOS buckets, initialize `ve tosutil` using shell variable references per `volcengine-tosutil` without printing credentials, and inspect raw tagging responses before reporting tags as empty. If a required TOS prefix or target fileset cannot be verified, stop without creating live DataFlow tasks.
