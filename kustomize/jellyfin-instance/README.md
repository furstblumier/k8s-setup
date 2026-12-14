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
`snapcontent-3ceaa83b-e7a9-4b76-b270-c7c445ee1683` was retained during recovery.
A temporary raw-block iSCSI clone of this snapshot allowed offline journal
recovery using `e2fsck -f -p`; a subsequent `e2fsck -f -n` passed cleanly.
The repaired clone was mounted read-only and copied to the new NVMe claim with
`rsync -aHAX --numeric-ids`. A full checksum/metadata comparison reported no
differences. WAL-aware checks on independent copies of both databases returned
`integrity_check=ok`, with matching counts: 2 users, 6,725 BaseItems, 675
UserData rows, and 48 permissions. The helper pod was removed before startup
on the NVMe claim.

Jellyfin subsequently reported `Healthy` on the writable NVMe filesystem.
Seerr's connection test, live library refresh, and full Movies/Shows
availability scan all succeeded. After this verification, the owner requested
removal of the recovery copies. The temporary clone, original iSCSI claim/PV,
and pre-repair snapshot/content were removed; the identifiers above are
historical, not available recovery assets. The active NVMe claim retains Argo
`Prune=false,Delete=false` protection and its PV has reclaim policy `Retain`.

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
