# TrueNAS NVMe/TCP CSI (additional StorageClass)

- Helm release / Argo Application: `democratic-csi-nvmeof`
- CSI provisioner: `org.democratic-csi.nvmeof`
- Non-default StorageClass / VolumeSnapshotClass: `freenas-nvmeof-csi`
- Filesystem: ext4; dynamically provisioned zvols; expansion enabled
- NAS transport: `tcp://192.168.208.110:4420`
- API credentials: External Secrets / Doppler `TRUENAS_API`, as with iSCSI

This does not change the default NFS StorageClass, existing iSCSI release, or
any application volumes. Choose `storageClassName: freenas-nvmeof-csi` in new
PVCs. Normal ext4 volumes are single-writer: never mount read-write on multiple
nodes. Deleting a PVC deletes its zvol (`reclaimPolicy: Delete`).

## NAS prerequisites (reproducible bootstrap)

The CSI driver creates child zvols, subsystems and namespaces, but does **not**
create parent datasets or NVMe listener ports. `bootstrap-nas.py` idempotently
creates/checks:

- `pool1/k8s/nvmeof` (filesystem dataset, inherited pool properties)
- `pool1/k8s/nvmeof/vols` (parent of dynamically created zvols)
- `pool1/k8s/nvmeof/snaps` (separate parent for detached snapshots/clones)
- NVMe/TCP port on the NAS's internal IP `192.168.208.110:4420`
- The `nvmet` service, running and enabled at boot

From the repository root, with Python `requests` and `PyYAML` installed:

```sh
python kustomize/democratic-csi-nvmeof/bootstrap-nas.py          # dry-run
python kustomize/democratic-csi-nvmeof/bootstrap-nas.py --apply  # create/start
```

The script uses `kubectl --context admin@magi-system` with timeouts to read
the existing iSCSI CSI secret in memory. It never writes/prints the API key.
Bootstrap must precede provisioning. The NAS listener's **API ID is 1**;
`nvmeof.ports` in the ExternalSecret template must match it (not TCP port 4420
or an unrelated UI index). If rebuilding a NAS produces a different ID,
review and update that template before deployment. No NAS API credentials
are stored in Git. These NAS prerequisites are not reconciled by Argo.

## Version and security constraints

The image digest deliberately matches the existing NFS/iSCSI releases and
supports the TrueNAS **25.10 REST API**. NVMe/TCP does not remove that API
dependency. Do not follow a floating `next` tag: newer builds use WebSockets
and require newer TrueNAS releases. Coordinate the eventual NAS/CSI upgrade.
`allowInsecure: true` matches the existing connection setup and disables API
certificate verification; replace it with validated TLS when available.

This driver version does not manage NVMe host/subsystem ACL associations.
`allow_any_host: true` is therefore explicit. This is **unauthenticated NVMe/TCP**,
intended only for the existing trusted/VPN-protected storage network. The
listener is bound to the internal NAS IP, not all addresses. The transport
itself is not encrypted. Do not expose TCP 4420 to untrusted clients.

The CSI node image includes nvme-cli; the node DaemonSet has host networking,
privileged device access and host PID visibility. Talos nodes must provide
NVMe/TCP kernel support (`nvme_tcp`); do not copy iSCSI-specific iscsiadm path
and `/var/iscsi` settings into this release.

**Required safety setting:** `FILESYSTEM_TYPE_DETECTION_STRATEGY=blkid` on the
node driver probes on-disk signatures instead of trusting udev's `lsblk`
metadata. During disposable-volume testing, the default `lsblk` strategy
reported an existing filesystem as blank on `melchior-1` and reformatted it.
The setting is applied to both this release and the existing iSCSI release;
never remove it without revalidating persistence. No application data was
involved in that test.

## Disposable smoke test

`smoke-test.yaml` is **not** included in Kustomize/Argo. It provisions a 1 GiB
PVC and tests a persistent SQLite write/read plus integrity check on `eva-00`:

```sh
kubectl --context admin@magi-system --request-timeout=20s apply -f kustomize/democratic-csi-nvmeof/smoke-test.yaml
kubectl --context admin@magi-system --request-timeout=20s -n democratic-csi wait --for=condition=Ready pod/nvmeof-smoke-test --timeout=180s
kubectl --context admin@magi-system --request-timeout=20s -n democratic-csi logs nvmeof-smoke-test
```

To test persistence, delete only the test pod, set its container environment
`SMOKE_EXPECT_EXISTING=1`, and reapply **only the Pod document**: it must read
the existing SQLite row, not silently create a replacement database. A unique
marker file written and fsynced before deletion can additionally confirm exact
data persistence. For cross-node testing, change its hostname selector after
the old pod is fully deleted. Never run two writers. To test expansion, patch
the disposable PVC request to 2 GiB and check capacity and filesystem size.
Do not reapply the original 1 GiB PVC after expansion; shrinking is unsupported.
Cleanup deletes the disposable zvol as well:

```sh
kubectl --context admin@magi-system --request-timeout=20s -n democratic-csi delete pod nvmeof-smoke-test --timeout=90s
kubectl --context admin@magi-system --request-timeout=20s -n democratic-csi delete pvc nvmeof-smoke-test --timeout=90s
```

## Validation results (2026-12-05)

With `blkid` detection enabled:

- Dynamic zvol/subsystem/namespace provisioning and ext4 mounting passed.
- A persistent marker and SQLite database survived sequential remounts across
  `eva-00`, `eva-mark-06`, `melchior-1`, `balthasar-2`, and `casper-3`, including
  a return to the original node; SQLite integrity checks passed throughout.
- Online expansion to 3 GiB preserved the marker and grew the filesystem.
- A CSI VolumeSnapshot became ready, restored to a new PVC, and preserved the
  marker and SQLite integrity on the restored filesystem.
- Disposable PVCs, snapshot, zvols and target assets were removed after tests.

Detached snapshot/clone modes and raw block volumes are not validated.
