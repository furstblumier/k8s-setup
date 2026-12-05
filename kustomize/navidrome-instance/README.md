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

`config-pvcs.yaml` declares the active NVMe claim.
`persistence.config.existingClaim` selects it. Use exactly one
replica and `Recreate`: ReadWriteOnce does not prevent two writers on one node.
The democratic-csi node driver must retain its
`FILESYSTEM_TYPE_DETECTION_STRATEGY=blkid` setting to avoid Talos/udev signature
misdetection on remount.

The active PVC has Argo `Prune=false,Delete=false` protection. Its bound PV was
additionally patched to `persistentVolumeReclaimPolicy: Retain` during migration.
Newly provisioned PVs inherit their StorageClass policy instead.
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

After successful login/playback testing, the owner requested deletion of the
original `navidrome-instance-config` NFS claim and its backing dataset. There
is no longer a migration-time rollback copy. For recovery, first commit zero
replicas and wait for complete shutdown, then restore a consistent independent
backup before starting Navidrome. Never run two writers against the config
volume. Independent backups of the active config volume are still needed.
