# Navidrome NVMe/TCP pilot

Only the 2 GiB `/config` filesystem (SQLite database, config and cache) is on
`freenas-nvmeof-csi`, using the dynamically provisioned claim
`navidrome-instance-config-nvmeof`. Music remains on the existing read-only NFS
share `/mnt/pool1/media`, mounted at `/media`.

This is a low-impact database-storage pilot, not a reason to migrate file-only
or shared workloads off NFS. Both iSCSI and NVMe/TCP provide suitable local
filesystem semantics for SQLite; neither removes dependence on the NAS or
network, and music playback still depends on NFS.

## GitOps and data protection

`config-pvcs.yaml` declares both the active NVMe claim and original NFS claim.
`persistence.config.existingClaim` selects the active one. Use exactly one
replica and `Recreate`: ReadWriteOnce does not prevent two writers on one node.
The democratic-csi node driver must retain its
`FILESYSTEM_TYPE_DETECTION_STRATEGY=blkid` setting to avoid Talos/udev signature
misdetection on remount.

Both PVCs have Argo `Prune=false,Delete=false` protection. Both currently bound
PVs were additionally patched to `persistentVolumeReclaimPolicy: Retain` during
the migration. Newly provisioned PVs inherit their StorageClass policy instead.
The manifests reproduce storage allocation, not application contents: restore
a consistent backup into a new empty volume before starting Navidrome.

## Migration and rollback

The pilot copy passed a full rsync checksum/metadata comparison with no
differences and SQLite `integrity_check`. User, media and playlist counts were
recorded before startup for post-cutover validation.

The pilot is migrated offline: commit `controllers.main.replicas: 0`, wait for
Argo to sync and the application pod to stop, then copy `/config` while the old
claim is mounted read-only. Preserve ownership, modes, ACLs, xattrs and links;
verify file checksums and SQLite integrity before cutover. Remove the helper
pod before selecting the NVMe claim and committing one replica again. A plain
imperative scale-down is insufficient because Argo can self-heal it.

The original `navidrome-instance-config` NFS claim is preserved and unmounted
after cutover. It is an offline migration-time copy, **not an ongoing backup**.
For rollback, first commit zero replicas and wait for complete shutdown.
Restore current data from a consistent backup or copy it back while stopped;
using the untouched original copy discards all post-migration changes. Set
`persistence.config.existingClaim: navidrome-instance-config`, then restore one
replica through GitOps. Never run both configurations concurrently.

Keep the original claim until the pilot is accepted. Its PVC and backing NAS
dataset must not be deleted without an explicit decision. Independent backups
of the active config volume are still needed.
