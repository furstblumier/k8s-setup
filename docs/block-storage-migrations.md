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
| Seerr | `jellyseerr-instance-config-nvmeof` | 5 GiB |
| Lidarr | `lidarr-instance-config-nvmeof` | 5 GiB |
| Prowlarr | `prowlarr-instance-config-nvmeof` | 5 GiB |
| Radarr | `radarr-instance-config-nvmeof` | 5 GiB |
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

The app-template releases explicitly declare both claims in `config-pvcs.yaml`.
Their `persistence.config.existingClaim` selects the active NVMe claim. Pingvin's
chart cannot select an existing claim: its Kustomize Deployment patch selects
the NVMe claim and `Recreate`, while the chart continues to declare the protected
old NFS claim. When changing a live Deployment from RollingUpdate to Recreate,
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

Old NFS PVs were retained as released volumes, not active claims. They are not
independent backups or automatically reusable primaries. The old standby
volume may contain an interrupted rebuild; prefer a consistent PostgreSQL
backup or the fully shut-down former-primary volume for expert-led recovery.

## PhotoPrism MariaDB

The MariaDB migration uses an operator-managed single-transaction logical
backup while the PhotoPrism frontend is stopped. Its data is stored in the
`photoprism-nvme-migration` NVMe PVC; the Backup resource is declared in
`apps/dbs/photoprism-nvme-backup.yaml`.

The separate `photoprism-db-nvmeof` MariaDB resource in
`apps/dbs/photoprism-nvme.yaml` restores from that Backup and reuses the existing
root/application Secret references without putting credentials in Git. Its
5 GiB data PVC is `storage-photoprism-db-nvmeof-0`. A generous startup probe
allows initial system-table creation to finish; the operator's short default
interrupted the first empty initialization. Only that never-restored new target
was reset. The original database and completed logical backup were untouched.

The restored database matched the quiesced original exactly: 39 tables,
77,370 photos, 79,147 files and 286 albums. Both root and the unchanged
application credentials were tested, including the new service DNS name.
PhotoPrism uses `photoprism-db-nvmeof.photoprism:3306`; its original storage and
photo-originals mounts remain on NFS.

The original `photoprism-db` resource is retained with `suspend: true`, and its
StatefulSet is scaled to zero after cutover. It is an intentionally offline
rollback resource, explicitly excluded from Argo's active-resource health with
`argocd.argoproj.io/ignore-healthcheck`. It must not be resumed while restoring
or switching back without first stopping the frontend. The completed one-off
Backup archive is also excluded from active-resource health because its source
is intentionally offline; its immutable MariaDB reference is unchanged. The
restored active DB has already recorded `BackupRestored=True`. The active
database uses explicit `suspend: false`: omitting a previously true field can
leave it true with server-side apply.

## Retention and rollback

The SQLite originals remain offline in their namespaces, declared in GitOps,
with Argo `Prune=false,Delete=false`. Both source and destination PVs were
additionally patched to `persistentVolumeReclaimPolicy: Retain` during the
migration. New PVs otherwise inherit the StorageClass reclaim policy.

Do not remove these new rollback volumes without acceptance testing and an
explicit cleanup decision. They are stale after cutover, not ongoing backups.
To roll back an app, first commit zero replicas and wait for complete shutdown.
Restore current consistent data, or explicitly accept losing post-cutover
changes, before selecting the old claim and restoring one replica. Never run
two SQLite writers against the same filesystem.

Jellyfin remains on iSCSI. Navidrome's earlier NVMe pilot was accepted and its
original NFS rollback volume was deleted at the owner's request. Do not confuse
that cleanup with permission to delete this batch's original volumes.

Maintain independent, consistent application/database backups. GitOps recreates
resources and empty storage; it does not recreate application data. Two database
replicas on the same NAS do not protect against a NAS failure.
