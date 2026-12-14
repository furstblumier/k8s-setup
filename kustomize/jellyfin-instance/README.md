# Jellyfin storage

`/config` uses `jellyfin-instance-config-nvmeof`, a 250 GiB ext4 filesystem PVC
**dynamically provisioned by democratic-csi** using `freenas-nvmeof-csi`
(NVMe/TCP). The PVC is declared in `config-nvmeof-pvc.yaml`. Media and home
videos remain read-only NFS. Both block-storage CSI drivers must retain
`FILESYSTEM_TYPE_DETECTION_STRATEGY=blkid` on Talos.

The controller uses `Recreate` so upgrades do not run two Jellyfin instances
against the same database. Do not scale above one replica or mount this ext4
volume read-write on multiple nodes. `ReadWriteOnce` permits multiple pods on
the same node; it is not itself a single-process database lock.

## Recovery and migration, 2026-12-13

After a NAS power outage, the former iSCSI filesystem remained in ext4
`emergency_ro` state and Jellyfin failed writing `/config/log/.jellyfin-log`.
Jellyfin was stopped with zero replicas in GitOps before recovery. No original
iSCSI data was modified during this migration.

A CSI snapshot, `jellyfin-iscsi-before-recovery-20261213`, preserved the stopped
source. Its VolumeSnapshotContent
`snapcontent-3ceaa83b-e7a9-4b76-b270-c7c445ee1683` has `deletionPolicy: Retain`.
A temporary raw-block iSCSI clone of this snapshot allowed offline journal
recovery using `e2fsck -f -p`; a subsequent `e2fsck -f -n` passed cleanly.
The repaired clone was mounted read-only and copied to the new NVMe claim with
`rsync -aHAX --numeric-ids`. A full checksum/metadata comparison reported no
differences. WAL-aware checks on independent copies of both databases returned
`integrity_check=ok`, with matching counts: 2 users, 6,725 BaseItems, 675
UserData rows, and 48 permissions. The helper pod was removed before startup
on the NVMe claim.

The source iSCSI claim `jellyfin-instance-config-iscsi` remains declared in
`config-iscsi-pvc.yaml` as a retained recovery copy, **not an active mount**.
Both config claims have Argo `Prune=false,Delete=false` protection and their
PVs have `persistentVolumeReclaimPolicy: Retain`. The original iSCSI filesystem
still needs journal recovery before writable reuse; do not simply switch back
to it or delete it/the snapshot without explicit approval.

The earlier NFS-to-iSCSI migration's original NFS rollback volume was deleted
at the owner's request. It is not available for recovery.

## Future recovery

First commit zero replicas and wait until all Jellyfin pods are gone. Preserve
a snapshot/backup before filesystem repair; never run fsck on a mounted
filesystem. Prefer repairing a disposable clone while keeping the original
unchanged. Do not run two instances or copy a live SQLite database. Include
committed WAL files when checking or restoring SQLite data, and verify both
files and databases before starting the server on a replacement volume.

Neither iSCSI nor NVMe/TCP protects against NAS power/network loss. Maintain
independent, consistent backups and suitable power protection. GitOps recreates
resources and empty storage, **not application data**; retained volumes and
NAS snapshots alone are not a complete disaster-recovery strategy.
