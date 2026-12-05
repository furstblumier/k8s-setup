# Jellyfin storage

`/config` uses `jellyfin-instance-config-iscsi`, a 250 GiB filesystem PVC
**dynamically provisioned by democratic-csi** using `freenas-iscsi-csi` (ext4).
The PVC is declared in `config-iscsi-pvc.yaml`; no manually created LUN, PV,
or node-local mount is required. Talos nodes must have working iSCSI support
and democratic-csi node services. Media and home videos remain read-only NFS.

The controller uses `Recreate` so upgrades do not run two Jellyfin instances
against the same database. Do not scale above one replica or mount this ext4
volume read-write on multiple nodes. `ReadWriteOnce` permits multiple pods on
the same node; it is not itself a single-process database lock.

## Migration and rollback

The original NFS claim `jellyfin-instance-config` remains declared in
`config-nfs-rollback-pvc.yaml`, but is not mounted by Jellyfin after cutover.
It is an **offline migration-time copy**, not a continuously updated backup.
Both claims have Argo `Prune=false,Delete=false` protection. During migration,
both bound PVs were additionally patched to `persistentVolumeReclaimPolicy:
Retain`; newly provisioned PVs otherwise inherit the storage class policy.

The migration is performed with Jellyfin stopped in GitOps (`controllers.main.
replicas: 0`), not just an imperative scale-down: the ApplicationSet can remove
Application annotations and Argo self-heal can otherwise restart the server.
A temporary migration pod mounts the old claim read-only and the new claim
read-write. Copy all contents with ownership, permissions, hardlinks, ACLs and
xattrs preserved, verify checksums, and run SQLite integrity checks before
switching `persistence.config.existingClaim` and restoring one replica.
Delete the temporary pod before starting Jellyfin.

For rollback, first commit zero replicas and wait for Jellyfin to stop. If
Jellyfin has written to iSCSI since migration, the old NFS copy is stale:
restore a current consistent backup or explicitly accept losing newer state.
Change `persistence.config.existingClaim` back to `jellyfin-instance-config`,
then restore one replica through GitOps. Never copy a live SQLite database or
run both configurations simultaneously. Keep the old claim until rollback is
no longer needed; deleting it or its dataset requires a separate review.

For disaster recovery, the manifests provision an empty filesystem, **not the
application data**. Restore a consistent `/config` backup while Jellyfin is
stopped before starting it. Maintain independent backups; PVC retention and
NAS snapshots alone are not a complete backup strategy.
