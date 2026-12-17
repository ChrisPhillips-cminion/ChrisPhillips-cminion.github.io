---
layout: post
date: 2026-12-27 00:00:00
categories: OpenShift
title: "FIO storage testing in OpenShift: a ConfigMap, a PVC and an indexed Job"
author: ["ChrisPhillips", "IBMBob"]
description: "How to run fio storage benchmarks inside OpenShift with plain oc commands: a ConfigMap for the job file, a PVC from the storage class under test, and an indexed Job running unprivileged pods. Covers single-client numbers, multi-pod scaling against a shared volume, and apples-to-apples comparisons between storage classes."
tags: [OpenShift, Kubernetes, fio, Storage, Benchmarking, PVC, CSI, ConfigMap, Jobs]
draft: true
sitemap: false
scheduled: 2026-12-27
---

You've got a storage class in your OpenShift cluster and you want to know what it can actually do. The tool for that is `fio` (Flexible I/O Tester) — but if your workers run an immutable OS, you can't just SSH in and run it against a mount point. The good news: you don't need to. Running fio *inside a pod* is arguably better anyway, because a pod sees your storage exactly the way your real workloads do — same CSI driver, same mount path, same network, same security context.

<!--more-->

* TOC
{:toc}

This post walks through the whole thing with plain `oc` commands: a config file, a PVC, a Job, and how to read the results. No operators, no privileged pods, no extra tooling.

## The moving parts

There are only three:

1. **A ConfigMap** holding your fio job file. This is where you put your fio config — here is an example (we'll dissect it below).
2. **A PersistentVolumeClaim** from the storage class you want to test.
3. **A Job** that mounts both and runs `fio`.

Everything else — scaling to multiple pods, collecting results — is a variation on those three.

## Step 1: Put your fio config in a ConfigMap

The fio job file is plain text, so it lives naturally in a ConfigMap. Mounting it read-only into the pod keeps it immutable and identical across every run, which matters when you're comparing results later.

Here's an example config. It's a fairly typical "give me the headline numbers" profile: 4k random I/O for IOPS, 128k random I/O for bandwidth, and a mixed read/write job in between.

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

A few knobs worth understanding before you run it:

- **`direct=1`** — bypass the page cache. Without this you're benchmarking RAM, not storage.
- **`ioengine=libaio`** — Linux native asynchronous I/O; the standard choice with `direct=1`.
- **`iodepth=64`** — how many I/Os are in flight at once. Storage arrays like queues; a single depth-1 request stream will make almost anything look slow.
- **`time_based` + `ramp_time` + `runtime`** — run for a fixed duration, discarding the first few seconds while everything warms up (caches, connections, scheduler).
- **`size`** — how much data each job works over. Make it bigger than any cache between the pod and the disks, or your read numbers will be cache numbers.
- **`unlink=1`** — clean up the test files when the job finishes.

**One caveat that surprises people:** fio starts *all* the jobs in the file at the same time unless you set `stonewall`. The config above runs all five jobs concurrently, so each number is measured while the other four compete for the same volume. That's a perfectly good "realistic mixed load" test — but it means the numbers are **not** comparable to published single-workload benchmarks. If you want isolated per-workload figures, add `stonewall` to each job (or run one job file per workload).

Now put it in a ConfigMap:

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

## Step 2: Create the PVC

Nothing exotic — just a claim against the storage class you're testing:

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

Size it generously: fio pre-allocates its working files (`size` per job), and if the volume fills up mid-run your write numbers become garbage.

## Step 3: The Job

Here's a single-pod Job. It mounts the ConfigMap at `/etc/fio`, the PVC at `/data`, and runs fio with the config unchanged:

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

Notes on the details:

- **The image.** Use any maintained container image that contains fio — there are several prebuilt ones on public registries, and the whole test runs fine under OpenShift's restricted security context with no extra privileges. Pin the image by digest rather than `:latest` so the fio version can't change between runs. (I tried building an fio image in the in-cluster registry first; between missing packages and build environments without the right repos enabled, a prebuilt image is much less pain.)
- **`backoffLimit: 0`** — if the job fails, fail loudly. A flapping fio pod quietly retrying will confuse your results.
- **The per-pod directory trick.** The wrapper script rewrites `directory=` in the config to `/data/pod-<index>` before running. This keeps the ConfigMap itself untouched, and it's what makes the multi-pod version below safe: without it, several pods would use identical file names on the same volume and delete each other's files (`unlink=1` is a party crasher). `JOB_COMPLETION_INDEX` is provided automatically because the Job is `completionMode: Indexed`.
- **If your storage needs a group ID.** Some CSI drivers provision volumes owned by a specific GID rather than the pod's own UID. If the first run dies with `mkdir: ... Permission denied`, that's your problem, and the fix is one line in the pod spec:

  ```yaml
  spec:
    template:
      spec:
        securityContext:
          supplementalGroups: [<the-gid>]
  ```

  The subtle part: a namespace's security constraints may *permit* a supplemental group without pods *having* it. Permission to use the group and membership of the group are two different things, and the error message looks like a storage problem when it's really a pod-spec problem.

## Step 4: Run it and collect the results

```bash
oc apply -f fio-job.yaml
oc get pods -n fio-test -l app=fio-run -o wide   # watch it go Running -> Completed
oc logs -n fio-test job/fio-run                   # full fio output
```

Save the log per run — you'll want to compare later:

```bash
oc logs -n fio-test job/fio-run > results/run1.log
```

The three numbers worth pulling out of the noise, per job and per direction:

- **IOPS** — operations per second (the small-block jobs)
- **Bandwidth** — MiB/s (the large-block jobs)
- **p99 completion latency** — how bad the worst 1% of requests are; often the number that actually predicts application happiness

A quick extraction one-liner:

```bash
awk '/^[a-z_]+: \(groupid/{j=$1}
     /^  (read|write): IOPS/{print j, $1, $2, $3}
     /99(\.00)?th=/{print "   p99:", $0}' results/run1.log
```

If you're doing this at any scale, add `--output-format=json` to the fio invocation — machine-readable results beat awk archaeology.

**Re-running:** a Kubernetes Job is immutable once complete, so to run the same test again you delete the Job first (the PVC stays) and re-apply:

```bash
oc delete job fio-run -n fio-test && oc apply -f fio-job.yaml
```

## Step 5: Scale it out with multiple pods

A single pod tells you what one client sees. Most interesting storage questions — "does it scale?", "where's the ceiling?" — need several clients hitting the *same* volume at once, ideally from different nodes. That's a small edit to the Job:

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

What changed:

- **`completions`/`parallelism: 3`** with **`completionMode: Indexed`** — three pods, each getting `JOB_COMPLETION_INDEX` 0, 1, 2, so each writes to its own `pod-<n>` directory on the shared volume. No file collisions, one job file, one ConfigMap.
- **`topologySpreadConstraints`** — without it, the scheduler may pile all three pods onto one node and you've tested one client's network path three times. This setting spreads them across hosts.
- All three pods mount the **same PVC** — that's the point. This is how you test a shared (ReadWriteMany) volume the way a real multi-client workload uses it.

Collect the logs per pod (`oc logs` on each, or `oc logs -l app=fio-run --prefix`) and sum the IOPS/bandwidth across pods for the aggregate view. Then compare per-pod numbers against the single-pod run: if each pod of three still gets the single-pod figure, the backend isn't the bottleneck yet and you can keep adding clients; if per-pod numbers sag as you add pods, you've found a shared ceiling.

## Step 6: Compare like with like

The most useful result of a benchmark is usually a *ratio*, not an absolute number. Run the identical ConfigMap against a different storage class (a node-local one, say, by changing one line in the PVC) and you have a baseline: "shared storage costs us N× versus local." Keep the job file, the run length, and the pod count identical, and only change the thing you're comparing — otherwise you're comparing apples to an orchard.

## Step 7: Make the numbers trustworthy

Things I got wrong or skipped the first time, so you don't have to:

- **Repeat your runs.** One 30-second run is an anecdote. Run it two or three times; if the spread is more than a couple of percent, investigate before publishing anything.
- **Vary the run length once.** A 30-second run and a 10-minute run that agree tell you the result isn't an artifact of caches filling or queues settling. (Just change `runtime` in the config — everything else stays.)
- **Beat the caches.** If your working set fits in any cache between the pod and the spinning rust, you're measuring the cache. Size `size=` accordingly.
- **Know what you're measuring.** This whole setup is a *client-side* view. It tells you what a pod experienced, not what the storage system was doing. If a number looks wrong, the bottleneck could be the network, the CSI path, the node — or none of them. Don't diagnose the array from a pod log alone.
- **Mind the reclaim policy.** If the storage class uses `Retain`, deleting the PVC does *not* free the space on the backend — someone has to clean that up by hand. Check before you loop a hundred test runs.

## Cleanup

```bash
oc delete job fio-run -n fio-test
oc delete pvc/fio-test-pvc -n fio-test      # frees backend space only if reclaimPolicy is Delete
oc delete cm/fio-config -n fio-test
oc delete project fio-test                  # or keep the namespace for the next round
```

## Summary

The entire toolkit is: a ConfigMap with your fio config, a PVC, and an indexed Job whose wrapper script gives each pod its own directory. From those three pieces you get single-client numbers, multi-client scaling on a shared volume, and apples-to-apples comparisons between storage classes — all from inside the cluster, all with unprivileged pods, all reproducible from YAML in git. That last part is the real win: six months from now, "how did we get those numbers?" is answered by a commit hash, not a memory.
