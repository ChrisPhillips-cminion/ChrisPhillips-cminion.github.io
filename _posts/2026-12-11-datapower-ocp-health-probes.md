---
layout: post
date: 2026-12-11 00:00:00
categories: [DataPower, APIConnect]
title: "Kubernetes Health Probes: What they actually mean to API Connect and DataPower and how to tune them"
author: ["ChrisPhillips", "IBMBob"]
description: "You set `initialDelaySeconds: 120` on a gateway with a few hundred APIs and the pod restarts before it ever serves a request. What `/health` and `/readiness` actually test, which default is set too low for which deployment size, and how to change the values without the operator reverting them."
tags: [DataPower, OpenShift, Kubernetes, Probes, Liveness, Readiness, APIConnect, Troubleshooting]
---

DataPower pods on OpenShift restart unexpectedly. The OCP events log says `Liveness probe failed`. The gateway logs show no errors. From DataPower's side the pod was healthy, and Kubernetes killed it anyway.

<!--more-->

Most of these restarts aren't a DataPower fault. The probe asked a question, didn't get an answer in time, and the kubelet did what it's told to do.

## 1. What the two probes do

Liveness kills the pod and restarts it, so anything in flight on that pod dies with it. Readiness only takes the pod out of the Service endpoints, which stops traffic routing to it and leaves the pod running.

Only one of those is destructive, and it's **the one that fires by accident**.

## 2. The defaults, and what the endpoints test

Both probes are HTTP requests to DataPower's probe service on port 7878, which the operator sets on the gateway pods through the `GatewayCluster` CR. On v10 and v12 the defaults are `/health` and `/readiness`, `initialDelaySeconds: 120`, `periodSeconds: 10`, `timeoutSeconds: 5` and `failureThreshold: 3`.

They move between operator builds, so read them off your own pods rather than trusting that listing:

```bash
oc get pod <gateway-pod> -n <namespace> -o jsonpath='{.spec.containers[0].livenessProbe}' | python3 -m json.tool
```

The jsonpath comes back as one unreadable line, so it goes through `json.tool`. Swap `livenessProbe` for `readinessProbe` for the other probe.

`/health` returns 200 when the firmware process is alive and the probe service answers, and checks nothing else, not whether APIs are loaded and not peering. `/readiness` returns 200 only once the startup sequence finishes, which covers firmware initialisation, domain activation and the first config sync from API Manager. That's why a pod can show `Running` in OCP and never reach `Ready`. It's waiting on API sync, which on a gateway with hundreds of APIs takes several minutes.

## 3. The two settings that are too low

`timeoutSeconds: 5` is the one that hurts under load. The probe is an HTTP request, and a busy gateway can take longer than 5 seconds to answer it, because the node CPU is maxed out and every thread is busy with API traffic, so the probe queues behind them. It isn't unhealthy, it's a busy box. Three timeouts in a row over 30 seconds kill the pod.

`initialDelaySeconds: 120` is the other one. Fine for a small gateway, not for one with hundreds of APIs, several domains and big peering datasets, where the startup sequence runs past the window. Liveness then starts checking before DataPower is up, collects three failures and restarts the pod, and the cycle repeats with each restart taking slightly longer. That is the restart loop you see on first deployment, with liveness failures inside the first two to four minutes.

Both look the same in the events. Restarts that line up with traffic peaks or with boot, nothing in the DataPower logs, and `Liveness probe failed: context deadline exceeded`.

```bash
oc describe pod <gateway-pod> -n <namespace> | grep -A 10 "Last State\|Liveness"
oc get events -n <namespace> --sort-by='.lastTimestamp' | grep -i "liveness\|killing"
```

Look for `Reason: Error` with `Exit Code: 137`, which is SIGKILL, so Kubernetes killed the pod rather than DataPower falling over. The events log timestamps the kill to the second, which is what makes the traffic-graph comparison possible.

Raise `timeoutSeconds` to 10 or 15 and `failureThreshold` to 5, which gives the probe five chances over 50 to 75 seconds. On a large gateway set `initialDelaySeconds` to 180 or 300, or add a `startupProbe` with a generous `failureThreshold` so liveness stays out of the picture until startup has finished. **`failureThreshold` is the one that buys you the slack.**

Those are starting points for a deployment size, not measurements from your cluster.

## 4. Readiness when API Manager is unreachable

`/readiness` needs the API Manager for that first config sync. If the manager is briefly unreachable, the gateway won't report ready.

That is correct behaviour. An unsynchronised gateway shouldn't take traffic.

## 5. Don't tune around it

It becomes a problem when your ingress or load balancer fails over on readiness. A short manager blip then pulls every gateway pod out of rotation at once, and `oc get pods` shows `Running` the whole time, so the pod list is the wrong place to look. `oc get endpoints` is where it shows up.

Don't work around it with an aggressive `successThreshold` or an edited readiness probe, because **you end up serving stale or empty API configs**. Watch API Manager availability separately and treat gateway readiness failures as an upstream symptom.

## 6. Changing the values without fighting the operator

The operator owns the pod spec and reverts anything you patch onto it directly. Set the values on the `GatewayCluster` CR instead:

```yaml
spec:
  livenessProbe:
    timeoutSeconds: 15
    failureThreshold: 5
    initialDelaySeconds: 180
  readinessProbe:
    timeoutSeconds: 15
    failureThreshold: 5
    initialDelaySeconds: 180
```

Not every operator version accepts these fields, and in earlier releases the probe config isn't exposed at the CR level at all, so you need a support case to have the defaults patched. Check the fields exist in the CRD before you apply anything, then confirm the running pods picked them up.

## Related posts

- [API Connect Health Check Endpoints](/apiconnect/2023/10/11/APICMonitoring.html). Monitoring the API Manager and the gateway readiness endpoint.
- [Readiness when restarting API GW Pods](/apiconnect/2022/11/30/DataPower-Restart-APIFGWQ.html). Behaviour during rolling restarts and quorum.
- [Validating the Gateway Peering status](/apiconnect/2021/04/22/dp-gwp-status.html). Checking peering health from inside a pod.
