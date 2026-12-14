# Database storage migrations

## Scope

Use block-backed filesystems where SQLite or a database server benefits from
local filesystem semantics. Shared media, downloads, synchronized files,
PhotoPrism originals, and file-only services remain on NFS. This is not a
blanket replacement of NFS or a claim that NVMe/TCP is always faster than iSCSI.
All storage still depends on the same NAS and network.

The additional `freenas-nvmeof-csi` StorageClass dynamically provisions ext4
volumes through democratic-csi. Its Talos node driver (and the iSCSI driver)
must keep `FILESYSTEM_TYPE_DETECTION_STRATEGY=blkid`; the default udev-dependent
lsblk detection was observed reformatting a disposable filesystem on remount.

## SQLite config volumes

The following app configs use dedicated NVMe/TCP claims. Music/media/files
remain on their original NFS mounts.

| Application | Active claim | Size |
| --- | --- | --- |
| Home Assistant | `homeassistant-instance-config-nvmeof` | 10 GiB |
| Jellyfin | `jellyfin-instance-config-nvmeof` | 250 GiB |
| Seerr | `jellyseerr-instance-config-nvmeof` | 5 GiB |
| Lidarr | `lidarr-instance-config-nvmeof` | 5 GiB |
| Prowlarr | `prowlarr-instance-config-nvmeof` | 5 GiB |
| Radarr | `radarr-instance-config-nvmeof` | 5 GiB |
| Radarr Anime | `radarr-anime-instance-config-nvmeof` | 5 GiB |
| Sonarr | `sonarr-instance-config-nvmeof` | 5 GiB |
| Sonarr Anime | `sonarr-anime-instance-config-nvmeof` | 5 GiB |
| Syncthing | `syncthing-instance-config-nvmeof` | 5 GiB |
| Pingvin Share | `pingvin-share-x-pvc-nvmeof` | 100 GiB |

The small claims have additional growth headroom; these zvols do not reserve
their entire logical capacity. Pingvin keeps its combined database/uploads
layout rather than introducing an unsupported path split.

Each app was held at zero replicas in a signed/pushed GitOps commit, and all
application pods using its source were gone before copying. Up to three copies
ran concurrently. rsync preserved ownership, modes, hardlinks, ACLs and xattrs;
a second full checksum/metadata comparison reported no differences. Every
copied SQLite database passed `integrity_check`, using WAL-aware reads where
committed WAL files remained. Helpers were removed before startup on the new
claim. Apps use one replica and `Recreate`, not overlapping rolling updates.

The app-template releases explicitly declare only the active NVMe claim in
`config-pvcs.yaml`; `persistence.config.existingClaim` selects it. Pingvin's
chart cannot select an existing claim: its Kustomize Deployment patch selects
the explicit NVMe claim and `Recreate`. A Kustomize `$patch: delete` suppresses
the obsolete implicit chart PVC while preserving the chart-generated mounts. When changing a live Deployment from RollingUpdate to Recreate,
clear the old `spec.strategy.rollingUpdate` object once; server-side apply can
otherwise retain that defaulted object and reject the new strategy.

## CloudNativePG / Metasploit

`apps/dbs/metasploit-db.yaml` explicitly sets `storage.storageClass` to
`freenas-nvmeof-csi`. Both instances were rebuilt through native PostgreSQL
replication, not filesystem copying:

1. Keep a healthy primary; replace one standby's PVC using the CNPG plugin.
2. Wait for the new block-backed standby to be ready and streaming with zero
   replay lag.
3. Perform a controlled switchover, then replace the other (now standby) NFS
   instance and wait for both instances to be healthy again.

The temporary plugin matched the installed CNPG version (1.30.2). The
`destroy --keep-pvc` option alone is not a storage-class migration: it can allow
the old PVC to be reused. For backend replacement, preserve the old PV with
`Retain`, delete the standby PVC using the supported plugin, and let the
operator allocate a new claim and stream from the primary. A join Job racing
PVC deletion may need another plugin cleanup after the old PVC is fully gone.
Never destroy the current primary or both replicas together.

Old NFS PVs were initially retained as released volumes, not active claims.
After acceptance testing, the owner requested their deletion along with the
other migration-time backups. No original PostgreSQL volumes remain.

## PhotoPrism MariaDB

The MariaDB migration used an operator-managed single-transaction logical
backup while the PhotoPrism frontend was stopped. After successful restore
and acceptance testing, the one-off `photoprism-nvme-migration` backup PVC and
Backup resource were removed at the owner's request.

The active `photoprism-db-nvmeof` MariaDB resource in
`apps/dbs/photoprism-nvme.yaml` restored from that backup and reuses the existing
root/application Secret references without putting credentials in Git. Its
migration-only `bootstrapFrom` reference has been removed; disaster recovery
requires restoring a current consistent backup, not the deleted migration copy.
Its 5 GiB data PVC is `storage-photoprism-db-nvmeof-0`. A generous startup probe
allows initial system-table creation to finish; the operator's short default
interrupted the first empty initialization. Only that never-restored new target
was reset. The original database and completed logical backup were untouched.

The restored database matched the quiesced original exactly: 39 tables,
77,370 photos, 79,147 files and 286 albums. Both root and the unchanged
application credentials were tested, including the new service DNS name.
PhotoPrism uses `photoprism-db-nvmeof.photoprism:3306`; its original storage and
photo-originals mounts remain on NFS.

The old `photoprism-db` MariaDB resource, its stopped StatefulSet and one-off
backup/restore jobs and its original NFS dataset were removed after acceptance.
Shared root/application credential Secrets were checked and preserved. The
active database uses explicit `suspend: false`: omitting a previously true
field can leave it true with server-side apply.

## Jellyfin follow-up recovery, 2026-12-13

Jellyfin's iSCSI filesystem entered ext4 emergency read-only mode after a NAS
power outage. With Jellyfin stopped through GitOps, a retained CSI snapshot
preserved the original volume. Offline journal recovery was performed on a
temporary raw-block clone, not the original. The repaired filesystem passed
fsck, and its read-only contents were copied to a 250 GiB NVMe/TCP claim.
Full checksum/metadata comparison and WAL-aware SQLite integrity checks passed;
users, library items, and user-data row counts matched. The recovery helper
was removed before startup. See `kustomize/jellyfin-instance/README.md` for the
snapshot identifiers and procedure.

Jellyfin reported Healthy after cutover, and Seerr passed its connection test,
live library refresh, and full Movies/Shows availability scan. At the owner's
explicit request after verification, the temporary recovery clone, original
iSCSI volume, and pre-repair snapshot were deleted. No Jellyfin migration-time
rollback copy remains; restore from a current independent backup if needed.

## Retention and recovery

Acceptance testing completed and the owner explicitly requested deletion of
all migration-time rollback copies: nine SQLite NFS claims, the old MariaDB
NFS volume, two released PostgreSQL NFS PVs, and the one-off MariaDB backup
volume. They were removed from GitOps first. All thirteen backing volumes were
reclaimed through CSI, including the logical-backup NVMe zvol and target assets.

The old Radarr and MariaDB datasets initially remained busy despite no live
Kubernetes consumers, no reported local NAS process holders, and targeted forced
deletion. After explicit owner approval, restarting the NAS NFS service released
the kernel-held references and CSI completed both deletions. Their PVs are gone
and the NAS API confirmed both datasets absent. No PV safety finalizers were
removed. A service-wide NFS restart affects shared clients and must not be used
without approval as a shortcut for ordinary volume cleanup.

The active SQLite PVCs retain Argo `Prune=false,Delete=false` protection. Active
PVs keep the `Retain` reclaim policy applied during migration; newly provisioned
PVs otherwise inherit their StorageClass policy. No active volume or shared
media/files dataset was removed. Jellyfin subsequently moved from iSCSI to
NVMe/TCP as described above; its recovery copies were also removed after
verification and explicit owner approval.
Navidrome's earlier pilot rollback copy was already deleted separately.

No migration-time rollback PVCs, snapshots, or backing datasets remain,
including Jellyfin's follow-up recovery copies. For recovery,
first commit zero replicas and wait for complete shutdown, then restore a
current consistent independent backup before restarting. Never run two SQLite writers against the
same filesystem.

Maintain independent, consistent application/database backups. GitOps recreates
resources and empty storage; it does not recreate application data. Two database
replicas on the same NAS do not protect against a NAS failure.
