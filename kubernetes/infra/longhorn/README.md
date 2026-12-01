# Longhorn

## Daily config snapshots

`recurringjob-config-snapshot.yaml` snapshots every volume in the `config` group once a day
and keeps a week of them. It exists so that an upgrade that migrates a config database
always has a recent point to revert to.

A volume joins the group through 2 labels on its PVC. Longhorn copies them to the volume:

```yaml
recurring-job.longhorn.io/source: enabled
recurring-job-group.longhorn.io/config: enabled
```

The Prometheus TSDB and Loki are deliberately left out. Their data is rewritten constantly,
so each snapshot would keep every overwritten block alive and fill the data disks.

### PVCs labeled by hand

Most members carry the labels in this repo: the media config PVCs and Grafana's PVC (through
`grafana.persistence.extraPvcLabels` in the kube-prometheus-stack values).

Two PVCs cannot. They come from StatefulSet `volumeClaimTemplates`, which are immutable, so
adding the labels through the chart would make the Helm upgrade fail. They were labeled
directly on the cluster:

| PVC | Namespace |
|---|---|
| `home-assistant-home-assistant-0` | `home-assistant` |
| `alertmanager-kube-prometheus-stack-alertmanager-db-alertmanager-kube-prometheus-stack-alertmanager-0` | `monitoring` |

Nothing in git restores these labels. If either PVC is recreated — a reinstall, a restore,
a storage migration — label it again:

```bash
kubectl -n <namespace> label pvc <pvc> \
  recurring-job.longhorn.io/source=enabled \
  recurring-job-group.longhorn.io/config=enabled
```

### Checking membership

```bash
kubectl -n longhorn-system get volumes.longhorn.io \
  -l recurring-job-group.longhorn.io/config=enabled
```

Volume names are PV names; `kubectl get pv` maps them back to their PVCs.

## Backups to the NAS

The backup target is an NFS share on the NAS (`/volume1/longhorn-backups`), set through
`defaultBackupStore` in `release.yaml`. `recurringjob-config-backup.yaml` backs up the same
`config` group as the snapshots: daily and weekly jobs, one volume at a time. The NAS copies
the share off-site with Hyper Backup.

Only the `config` group is backed up. No RecurringJob may list the `default` group: Longhorn
puts every unlabeled volume there, including the Prometheus TSDB and Loki. A PVC that loses
its labels (see "PVCs labeled by hand") also drops out of the backups. The
`LonghornBackupStale` alert catches that.

NAS share settings that Longhorn needs: NFS rule with Read/Write, "Map all users to admin",
and "Allow connections from non-privileged ports". Keep the recycle bin off, or the blocks
that retention deletes never free space.

### Restore drill

Restore one small volume from its newest backup into a new volume in the Longhorn UI
(`kubectl -n longhorn-system port-forward svc/longhorn-frontend 8080:80`), create a PV/PVC
for it, mount it read-only in a scratch pod, and compare the file list with the live volume.
Delete the scratch pod, PVC, PV and volume afterwards. Repeat after each Longhorn minor
upgrade.
