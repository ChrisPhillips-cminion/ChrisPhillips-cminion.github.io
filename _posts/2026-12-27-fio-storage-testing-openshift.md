---
layout: post
date: 2026-12-27 00:00:00
categories: OpenShift
title: "FIO storage testing in OpenShift: a ConfigMap, a PVC and an indexed Job"
author: ["ChrisPhillips", "IBMBob"]
description: "One IOPS figure tells you nothing about how many clients produced it, and an immutable worker gives you nowhere to run fio. A ConfigMap, a PVC from the class under test and an indexed Job pull IOPS, bandwidth and p99 out of a pod."
tags: [OpenShift, Kubernetes, fio, Storage, Benchmarking, PVC, CSI, ConfigMap, Jobs]
draft: true
sitemap: false
scheduled: 2026-12-27
---

A storage class arrives with one IOPS number and no note of how many clients were behind it. If your workers run an immutable OS there is no mount point to SSH into and no fio to run either.

<!--more-->

Running fio inside a pod measures storage the way your real workloads see it. Same CSI driver, same mount path, same security context, and it fits inside OpenShift's restricted context with no extra privilege.

* TOC
{:toc}

Everything below is plain `oc`. No operator, no privileged pod, no tooling installed on the node.

## 1. Three objects and nothing else

A ConfigMap holding the fio job file, a PersistentVolumeClaim from the class under test, and a Job that mounts both and runs fio. Scaling out to several clients and collecting the results are variations on those three.

## 2. The job file in a ConfigMap

fio config is plain text, so a ConfigMap holds it, mounted read-only so every run uses the identical file. That matters more than it sounds, because a diff in the job file is the fastest explanation of a diff in the numbers.

```ini
[global]
ioengine=libaio
direct=1
gtod_reduce=0
unlink=1
latency_percentile=1
directory=/data

[job1]
name=read_iops
randrepeat=0
verify=0
bs=4k
iodepth=64
size=5G
readwrite=randread
time_based
ramp_time=5s
runtime=30s

[job2]
name=write_iops
randrepeat=0
verify=0
bs=4k
iodepth=64
size=5G
readwrite=randwrite
time_based
ramp_time=5s
runtime=30s

[job3]
name=read_bw
bs=128k
iodepth=64
size=2G
readwrite=randread
time_based
ramp_time=5s
runtime=30s

[job4]
name=write_bw
bs=128k
iodepth=64
size=2G
readwrite=randwrite
time_based
ramp_time=5s
runtime=30s

[job5]
name=mixed_workload
readwrite=randrw
rwmixread=65
bssplit=4k/80:16k/20
iodepth=64
size=5G
time_based
ramp_time=5s
runtime=30s
clat_percentiles=1
percentile_list=50:90:95:99
```

`direct=1` bypasses the page cache, and without it you're benchmarking RAM. `ioengine=libaio` is the asynchronous path, the usual partner to `direct=1`. `iodepth=64` keeps 64 I/Os in flight, because arrays like a queue and a depth-1 stream makes anything look slow. `time_based` with `ramp_time` and `runtime` fixes each job at 30 seconds and discards the first five while caches settle. `size` has to exceed every cache between the pod and the disks, or the reads come back as cache numbers. `unlink=1` deletes the test files at the end.

`stonewall` is the one that catches people. Without it fio starts all five jobs at once, so each number is measured while the other four compete for the same volume. That is a decent mixed-load test, and it is **not comparable** to a published single-workload figure. Add `stonewall` per job, or run one job file per workload.

Wrap it in a ConfigMap.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: fio-config
  namespace: fio-test
data:
  fio.ini: |
    <paste the job file here>
```

```bash
oc apply -f fio-config.yaml
```

## 3. A claim against the class under test

Nothing exotic in the PVC.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: fio-test-pvc
  namespace: fio-test
spec:
  accessModes:
    - ReadWriteMany          # or ReadWriteOnce, whatever you're testing
  storageClassName: <your-storage-class>
  resources:
    requests:
      storage: 100Gi
```

Size it generously. fio pre-allocates its working files at `size` per job, and a volume that fills mid-run turns write numbers into garbage.

## 4. The Job, and the wrapper that rewrites directory=

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: fio-run
  namespace: fio-test
spec:
  completions: 1
  parallelism: 1
  completionMode: Indexed
  backoffLimit: 0
  template:
    metadata:
      labels:
        app: fio-run
    spec:
      restartPolicy: Never
      containers:
        - name: fio
          image: <fio-image>
          command:
            - /bin/sh
            - -c
            - |
              set -eu
              d=/data/pod-${JOB_COMPLETION_INDEX}
              mkdir -p "$d"
              sed "s#^directory=.*#directory=$d#" /etc/fio/fio.ini > /tmp/fio.ini
              fio /tmp/fio.ini
          volumeMounts:
            - name: data
              mountPath: /data
            - name: fio-config-vol
              mountPath: /etc/fio
      volumes:
        - name: data
          persistentVolumeClaim:
            claimName: fio-test-pvc
        - name: fio-config-vol
          configMap:
            name: fio-config
```

Any maintained image with fio in it works, and none of the run needs extra privilege, so the restricted context is fine. Pin the image by digest rather than `:latest`, because a fio version that changes between runs is a variable you didn't mean to add. I tried building one in the in-cluster registry first. Missing packages and build environments without the right repos enabled made a prebuilt image less pain.

`backoffLimit: 0` makes the Job fail loudly instead of quietly retrying a flapping pod and confusing the results.

The wrapper script rewrites `directory=` to `/data/pod-${JOB_COMPLETION_INDEX}` before fio starts. That leaves the ConfigMap untouched and gives each pod its own directory on the shared volume. Without it several pods write identical file names and delete each other's files, because `unlink=1` is a party crasher. `JOB_COMPLETION_INDEX` arrives on its own because the Job is `completionMode: Indexed`.
Some CSI drivers provision a volume owned by a group ID rather than the pod's own UID. If the first run dies on `mkdir: Permission denied`, that is the cause, and the fix is one field.

```yaml
spec:
  template:
    spec:
      securityContext:
        supplementalGroups: [<the-gid>]
```

What makes that confusing is a namespace security constraint permitting a supplemental group without the pods having it. Permission to use a group and membership of it are separate things, and the error reads like a storage fault.

## 5. Getting the numbers out of the log

```bash
oc apply -f fio-job.yaml
oc get pods -n fio-test -l app=fio-run -o wide   # watch it go Running -> Completed
oc logs -n fio-test job/fio-run                   # full fio output
```

Save each run to a file, because the comparison later is the point.

```bash
oc logs -n fio-test job/fio-run > results/run1.log
```

Three numbers are worth pulling per job and per direction. IOPS is the small-block rate, bandwidth in MiB/s is the large-block rate, and p99 completion latency is how bad the worst 1% of requests were. That last one usually predicts whether an application stays happy.

One awk pass gets all three.

```bash
awk '/^[a-z_]+: \(groupid/{j=$1}
     /^  (read|write): IOPS/{print j, $1, $2, $3}
     /99(\.00)?th=/{print "   p99:", $0}' results/run1.log
```

At any scale, `--output-format=json` on the fio call beats awk archaeology.

A Kubernetes Job is immutable once complete, so running it again means deleting it first. The PVC survives.

```bash
oc delete job fio-run -n fio-test && oc apply -f fio-job.yaml
```

Every number in this post so far is configuration rather than measurement. I have not run this rig on a cluster and written the results down, so treat the job file as a starting point and your own log as the answer.

## 6. Several clients on one volume

One pod tells you what one client sees. Questions about scaling and about where the ceiling sits need several clients on the same volume, ideally from different nodes, and that is a small edit to the Job.

```yaml
spec:
  completions: 3
  parallelism: 3
  completionMode: Indexed
  backoffLimit: 0
  template:
    metadata:
      labels:
        app: fio-run
    spec:
      restartPolicy: Never
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: fio-run
      # ... containers/volumes as before
```

Three pods now, handed `JOB_COMPLETION_INDEX` 0, 1 and 2, so each works in its own `pod-<n>` directory on the one volume. The `topologySpreadConstraints` exist because the scheduler will otherwise pile all three onto one node and you'll have tested one client's network path three times. All three mount the **same PVC**, which is the point of the exercise.

Collect with `oc logs -l app=fio-run --prefix` and add the per-pod figures up. Compare the total against the single-pod run. If each pod of three still gets the single-pod number, the backend isn't the bottleneck yet and you can keep adding clients. If the per-pod numbers sag as pods are added, that is the shared ceiling.

## 7. Making a comparison that means something

A ratio is usually the useful result, not an absolute number. Point the same ConfigMap at a node-local class by changing one line of the PVC and you have a baseline, where shared storage costs some multiple of local. Hold the job file, the run length and the pod count identical and change only the thing under test.

Repeat each run two or three times. A single 30-second run is an anecdote, and a spread above a couple of percent is a finding rather than noise. Run one workload for ten minutes as well as 30 seconds; if the two agree, the result isn't an artefact of caches filling, and `runtime` is the only field that changes.

This rig measures the client side, so all you get is what one pod experienced, not what the array did. A number that looks wrong can be the network, the CSI path or the node, and a pod log won't tell you which.

Last, the reclaim policy. On a class using `Retain`, deleting the PVC frees nothing on the backend and somebody clears it up by hand. Check before you loop a hundred runs.

## Cleanup

```bash
oc delete job fio-run -n fio-test
oc delete pvc/fio-test-pvc -n fio-test      # frees backend space only if reclaimPolicy is Delete
oc delete cm/fio-config -n fio-test
oc delete project fio-test                  # or keep the namespace for the next round
```

## Related posts

- [Local Storage in Kubernetes, what are the risks regarding HA](/kubernetes/2019/08/04/PersistentStorageInK8sHA.html). Why a node-local class behaves differently when the node disappears, which is the comparison this post keeps asking for.
- [What is a volume mode?!](/kubernetes/2020/09/10/volumemode.html). Block against filesystem mode, and why it decides whether the PVC mounts where fio expects it.
- [Kubernetes local disk mount](/apiconnect/2018/05/06/Kubernetes-k8s-Local-Disk-mount.html). The hand-mounted local disk pattern this Job replaces with something reproducible from YAML.
- [API Connect - Deploying Components to specific Nodes](/apiconnect/2019/11/18/NodeSelector.html). Node selection, for when a topology spread constraint is not the tool you want.
