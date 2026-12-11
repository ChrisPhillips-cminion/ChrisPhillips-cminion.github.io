---
layout: post
date: 2026-12-26 00:00:00
categories: APIConnect
title: "API Connect v12 deployment profiles: every profile for every component, and what each one means"
author: ["ChrisPhillips"]
description: "A complete reference to the IBM API Connect v12 deployment and component profiles. How the nAxcB.mC naming convention works, which profiles exist for the Management, CMS Portal, Developer Portal, Analytics, DataPower API Gateway, DataPower Nano Gateway, webMethods API Gateway and Federated API Management components, whether each one is HA or not, and how the licensed CPU is calculated from the profile."
tags: [APIConnect, APIConnectv12, DeploymentProfiles, Sizing, HA, OpenShift, Kubernetes, DataPower, NanoGateway, webMethods, DeveloperPortal, CMSPortal, FederatedAPIManagement, Licensing]
draft: true
sitemap: false
scheduled: 2026-12-26
---

In API Connect v12 you do not size a deployment by hand-editing container resources. Every component is deployed with a named profile, set in one field: `spec.profile` in the component's custom resource. The profile decides the replica count, the CPU and memory requests and limits for every container, the PVC sizes, and — because API Connect is licensed on CPU limits — what you are charged.

This post lists every profile that exists for every v12 component, and decodes what each name means. The facts come straight from the v12.1.x IBM Knowledge Center (topic names are at the end), so you can hold it against the docs.

<!--more-->

**Contents**

* TOC
{:toc}

## 1. How to read a profile name: nAxcB.mC

Every profile — for every component — uses the same naming convention: `nAxcB.mC`.

| Segment | Meaning |
|---|---|
| `nA` | The number of replicas of each pod. Each replica must run on a different worker node. |
| `cB` | The minimum number of virtual cores required on the worker node to deploy the profile. |
| `mC` | The minimum amount of memory, in GB, required by the profile on the worker node. |

So `n3xc4.m8` means: three replicas of every pod (spread across three worker nodes), each worker node providing at least 4 cores and 8 GB of memory. `n1xc2.m16` means one replica of every pod, deployable on a single worker node with at least 2 cores and 16 GB.

## 2. The HA question: n1, n2 and n3

The first segment is the one that matters most, because it is the availability statement:

* **`n1` profiles are not HA.** They provide a single replica of each pod and can be deployed on a single worker node. If a pod fails, that component is unavailable until Kubernetes restarts it.
* **`n3` profiles are HA.** They provide three replicas of each pod and require at least three worker nodes. If one replica pod fails, the other two replicas continue serving requests.
* **`n2` profiles** exist on some components (Developer Portal, webMethods API Gateway, Federated API Management). Read the component section carefully — on some of them the replica pattern is not uniform across pods, and the webMethods `n2xc4.m6` profile still requires three worker nodes because one of its containers runs three replicas.

## 3. What a profile actually sets

A profile is not a guideline. When the operator deploys a component with a profile, it sets:

* CPU requests and limits, and memory requests and limits, for every container in the component.
* The number of replicas of each pod.
* PVC sizes where the component uses persistent storage.

It also fixes your license charge. API Connect is licensed based on the CPU usage of the deployment, and only some containers require license entitlement. The formula, per the KC:

```text
total licensed CPU limit = (total CPU limits of all licensed containers) * (number of replicas)
```

The worked example the KC gives is the Management `n3xc2.m16` profile: the three licensed containers are `apim`, `postgres` and `taskmanager`, with CPU limits of 625, 750 and 625 millicores; at three replicas that is `(625 + 750 + 625) * 3 = 6000` millicores of licensed CPU.

The API Connect operator itself (`ibm-apiconnect`) uses the same requests and limits for all profiles — 75m/1000m CPU and 128Mi/1Gi memory, one replica — and does not require license entitlement.

## 4. Management component (`ManagementCluster`)

Six profiles. The `n3` set is HA; the `n1` set is not. The licensed containers are `apim`, `postgres` and `taskmanager`.

| Profile | Replicas | HA | apim limit | postgres limit | taskmanager limit | Licensed CPU (total) |
|---|---|---|---|---|---|---|
| `n1xc2.m16` | 1 | No | 625m | 750m | 625m | 2.0 vCPU |
| `n1xc3.m16` | 1 | No | 900m | 1200m | 900m | 3.0 vCPU |
| `n1xc4.m16` | 1 | No | 1250m | 1500m | 1250m | 4.0 vCPU |
| `n3xc2.m16` | 3 | Yes | 625m | 750m | 625m | 6.0 vCPU |
| `n3xc3.m16` | 3 | Yes | 900m | 1200m | 900m | 9.0 vCPU |
| `n3xc4.m16` | 3 | Yes | 1250m | 1500m | 1250m | 12.0 vCPU |

What the profile names mean here: moving from `c2` to `c4` raises the CPU limits of the licensed containers (and several others) on each replica; moving from `n1` to `n3` triples the replicas and triples the licensed CPU. The `postgres` container has a 150 Gi PVC on the `n1xc3.m16` and `n1xc4.m16` profiles and a 230 Gi PVC on the three-replica profiles.

Two things sit outside the per-profile tables. First, all Management profiles run unlicensed job pods for startup, upgrade, backup and restore tasks (`management-up-apim-schema`, `management-up-apim-data-populate`, `management-up-lur-schema`, `management-up-lur-data-populate`, `management-apim-restore`). Second, optional features add containers on top of the profile: API governance (`compliance-service`, `compliance-ui`), the API Assistant set (`agent`, `api-assistant-proxy`, `genai-service`, `api-assistant-tools-registry`, codegen and connector containers), and 2DCDR (`postgres-remote` tunnels). The `agent`, proxy, genai and tools-registry containers require license entitlement; the codegen, connector and rationalization containers do not.

## 5. CMS Portal component (`PortalCluster`)

Six profiles. The licensed container is `web`, in the `www` pod.

| Profile | Replicas | HA | web limit | Licensed CPU (total) |
|---|---|---|---|---|
| `n1xc2.m8` | 1 | No | 2000m | 2.0 vCPU |
| `n1xc4.m16` | 1 | No | 4000m | 4.0 vCPU |
| `n1xc8.m16` | 1 | No | 8000m | 8.0 vCPU |
| `n3xc3.m8` | 3 | Yes | 3000m | 9.0 vCPU |
| `n3xc4.m8` | 3 | Yes | 4000m | 12.0 vCPU |
| `n3xc8.m16` | 3 | Yes | 8000m | 24.0 vCPU |

The profile sets the limits on the `db` (and `dbproxy`), `www` (web and admin) and `nginx` containers. A `sync-backup` job pod handles scheduled portal backups; it is unlicensed and identical across profiles. The `db-remote`, `www-remote` and `tunnel` pods only appear for 2DCDR deployments, where their replica count matches the remote site's profile.

## 6. Developer Portal component (`DevPortalCluster`)

This is the second portal, deployed with its own CR, and it has just two profiles:

| Profile | devportal replicas | proxy replicas | HA | Licensed CPU (total) |
|---|---|---|---|---|
| `n1xc2.m4` | 1 | 1 | No | 2.0 vCPU |
| `n2xc2.m4` | 2 | 1 | Partial | 4.0 vCPU |

The licensed container is `devportal` (2000m CPU limit); `proxy` (750m) does not require entitlement. Note the meaning of `n2` here: on `n2xc2.m4` the `devportal` pod runs two replicas but `proxy` stays at one. The Developer Portal cannot be installed through the top-level CR deployment profiles — it is an individual-CR component.

## 7. Analytics component (`AnalyticsCluster`)

Ten profiles, and the list is where the meaning lives. The `c1` profiles are a different kind of Analytics deployment, not a smaller analytics one:

> The `c1` profiles (`n1xc1.m16` and `n3xc1.m16`) do not support analytics data collection. Do not enable `analyticsMode` when you use `c1` profiles. These profiles are designed for Developer Portal, Federated API Management, and API Agent mode without analytics ingestion.

The operator enforces this: on `c1` you must enable at least one of `federatedAPIManagementMode`, `devPortalMode`, `apiAgentMode` or `apiSecurityMode`, and `analyticsMode` must stay off. Ingestion is disabled by default on `c1`; it can be enabled when `federatedAPIManagementMode: true` for audit event routing, and when enabled it runs one replica and requires entitlement (400m CPU).

| Profile | Replicas | HA | analyticsMode |
|---|---|---|---|
| `n1xc1.m16` | 1 | No | Not supported |
| `n1xc2.m16` | 1 | No | Supported |
| `n1xc4.m32` | 1 | No | Supported |
| `n1xc6.m48` | 1 | No | Supported |
| `n3xc1.m16` | 3 | Yes | Not supported |
| `n3xc4.m32` | 3 | Yes | Supported |
| `n3xc6.m48` | 3 | Yes | Supported |
| `n3xc8.m64` | 3 | Yes | Supported |
| `n3xc8.m96` | 3 | Yes | Supported |
| `n3xc8.m128` | 3 | Yes | Supported |

The licensed containers are `ingestion`, `storage` (plus `stunnel` on shared storage) and `storage-os-master` on dedicated storage. Storage type is a choice on the three-replica profiles: `shared` gives you one storage pod; `dedicated` gives you two (`storage` and `storage-os-master`). The `warehouse` and `forklift` containers run one replica even on the `n3` profiles. Every profile also runs unlicensed `osinit` and `oscron` job pods.

One AnalyticsCluster resource can also act as the backend for Federated API Management and the Developer Portal. The KC is explicit that running those workloads on the same cluster reduces the capacity available for analytics, and that you should plan for extra resources — for example a larger deployment profile and more disk space.

## 8. DataPower API Gateway component (`GatewayCluster`)

Four profiles, and the simplest decode in the product: the `c` number is the CPU limit of the `datapower` container, and memory is 8 Gi on all of them.

| Profile | Replicas | HA | datapower limit | Licensed CPU (total) |
|---|---|---|---|---|
| `n1xc1.m8` | 1 | No | 1000m / 8Gi | 1.0 vCPU |
| `n1xc4.m8` | 1 | No | 4000m / 8Gi | 4.0 vCPU |
| `n3xc1.m8` | 3 | Yes | 1000m / 8Gi | 3.0 vCPU |
| `n3xc4.m8` | 3 | Yes | 4000m / 8Gi | 12.0 vCPU |

The `datapower` container is the licensed container. All profiles show a PVC size of 30Gi, but that is only required if the Token Management Service (TMS) is enabled — if TMS is not enabled, there is no PVC requirement.

## 9. DataPower Nano Gateway component (`NanoGatewayCluster`)

One profile. The KC states it as an important note:

> The `n1xc2.m4` profile is the only supported production profile for the Nano Gateway subsystem.

There is no `n3` Nano Gateway profile, so there is no HA Nano Gateway deployment by profile. The profile deploys:

| Pod | CPU limit | Replicas | Licensed |
|---|---|---|---|
| `nanogw-gateway-proxy` | 750m | 1 | No |
| `nanogw-analytics-collector` | 750m | 1 (HPA to 5) | No |
| Management instance | 300m | 1 | Yes |
| Runtime for gateway API pod | 300m | 1 | Yes |
| Runtime product pod (one per published product) | 300m | 1 each | Yes |

The scaling model is per component, and it is not the profile that decides all of it:

* `nanogw-gateway-proxy` runs as a single replica **by design**. It is stateless and rebuilds its entire state from API Manager snapshots on startup.
* `nanogw-analytics-collector` defaults to 1 replica with HPA enabled up to 5 replicas at a 70% CPU target.
* `nanogw-management` and `nanogw-runtime-config` default to 1 replica; the counts are controllable via `spec.template` overrides in the `NanoGatewayCluster` CR.
* `nanogw-runtime` is scaled by the HPA setting configured during registration in API Connect Manager.

So the honest reading of the Nano Gateway profile: the fixed footprint is small and unlicensed, the licensed CPU is the 300m-limit runtime pods, and scaling is done through template overrides and HPA rather than through a different profile name.

## 10. webMethods API Gateway component (`WMAPIGatewayCluster`)

Two profiles. The `apigateway` container is chargeable; `opensearch` and `proxy` are free.

| Profile | apigateway | opensearch | proxy | HA |
|---|---|---|---|---|
| `n1xc3.m6` | 1 replica | 1 replica | 1 replica | No |
| `n2xc4.m6` | 2 replicas | 3 replicas | 1 replica | Partial |

Container limits are the same in both profiles (`apigateway` 2000m, `opensearch` 2000m, `proxy` 750m). The `n2xc4.m6` profile requires three worker nodes — the KC calls this out explicitly — because `opensearch` runs three replicas even though the profile is named `n2`. The webMethods API Gateway cannot be installed through the top-level CR deployment profiles.

## 11. Federated API Management component (`FederatedAPIManagementCluster`)

Two profiles, five pods each: `ingw` (mtls-gw), `ingress`, `asset-catalog`, `metrics-processor` and `webapp`. The licensed containers are `asset-catalog` (1000m) and `metrics-processor` (2000m); the other three do not require entitlement.

| Profile | Replicas per pod | HA | Licensed CPU (total) |
|---|---|---|---|
| `n1xc3.m4` | 1 | No | 3.0 vCPU |
| `n2xc3.m4` | Default 2, max 3 | Yes | 6.0 vCPU (at default) |

On `n2xc3.m4` every pod can scale from the default 2 replicas up to a maximum of 3. Like the webMethods API Gateway and the Developer Portal, FAM cannot be installed through the top-level CR deployment profiles — it is an individual-CR component.

## 12. Top-level CR deployment profiles (OpenShift and IBM Integration Software)

Separate from the component profiles, there are the API Connect deployment profiles for top-level CR (TLCR) installations. These apply **only** to TLCR installs — if you deploy subsystems with individual CRs, you pick the component profiles yourself. The deployment profiles provide one Management component instance, and one instance of the Portal, Analytics and Gateway components:

| Deployment profile | Management | Portal | Analytics | Gateway | HA |
|---|---|---|---|---|---|
| `n1xc7.m48` | `n1xc2.m16` | `n1xc2.m8` | `n1xc2.m16` | `n1xc1.m8` | No |
| `n1xc16.m72` | `n1xc4.m16` | `n1xc4.m16` | `n1xc4.m32` | `n1xc4.m8` | No |
| `n1xc12.m64` (remote gateway) | `n1xc4.m16` | `n1xc4.m16` | `n1xc4.m32` | — | No |
| `n3xc16.m64` | `n3xc4.m16` | `n3xc4.m8` | `n3xc4.m32` | `n3xc4.m8` | Yes |
| `n3xc12.m56` (remote gateway) | `n3xc4.m16` | `n3xc4.m8` | `n3xc4.m32` | — | Yes |

The two "remote gateway" profiles are for use with existing or independently deployed gateways. Note the KC detail: deploying them also deploys a default gateway with the `n1xc4.m8` profile, but that gateway is not included in the deployed footprint count (`n1xc4.m8` on `n1xc12.m64`, `n1xc4.m8` on `n3xc12.m56`).

On IBM Integration Software, the profiles are presented as tiles in the Platform UI, and the Portal, Analytics and Gateway components are automatically registered with the Management component during installation.

Five older profiles — `n3xc11.m48`, `n3xc14.m48`, `n1xc10.m48`, `n3xc16.m48` and `n3xc12.m40` — are deprecated and should not be used for new installations.

## 13. Mixing, matching and changing profiles

Three properties of the profile system are worth stating plainly:

1. **Component profiles do not have to match.** A three-replica Management component can run with a one-replica Portal component. Each component's profile is chosen independently.
2. **Multiple instances of a component can coexist**, each with its own profile — for example a three-replica Management component with two Portal services, one `n1` and one `n3`.
3. **Profiles can be changed after installation.** Edit the CR (`kubectl edit ManagementCluster`, `PortalCluster`, `AnalyticsCluster`, `GatewayCluster`) and change `spec.profile`. The caveats, per the KC:
   * Changing from a one-replica to a three-replica profile requires three-replica hardware — at least 3 worker nodes.
   * There might be downtime during the change, based on the resources configured for each microservice in the profile.
   * Analytics: if you have a three-replica profile and want to change to one replica, you must first change the analytics configuration to shared storage — dedicated storage is not supported on the one-replica profile.
   * Management: if the `natscluster` pods continue to restart after changing to a three-replica profile, delete all three pods to restart them in clustered mode.

## 14. Quick reference

| Component | CR | Not HA | HA |
|---|---|---|---|
| Management | `ManagementCluster` | `n1xc2.m16`, `n1xc3.m16`, `n1xc4.m16` | `n3xc2.m16`, `n3xc3.m16`, `n3xc4.m16` |
| CMS Portal | `PortalCluster` | `n1xc2.m8`, `n1xc4.m16`, `n1xc8.m16` | `n3xc3.m8`, `n3xc4.m8`, `n3xc8.m16` |
| Developer Portal | `DevPortalCluster` | `n1xc2.m4` | — (`n2xc2.m4` is 2-replica) |
| Analytics | `AnalyticsCluster` | `n1xc1.m16`, `n1xc2.m16`, `n1xc4.m32`, `n1xc6.m48` | `n3xc1.m16`, `n3xc4.m32`, `n3xc6.m48`, `n3xc8.m64`, `n3xc8.m96`, `n3xc8.m128` |
| DataPower API Gateway | `GatewayCluster` | `n1xc1.m8`, `n1xc4.m8` | `n3xc1.m8`, `n3xc4.m8` |
| DataPower Nano Gateway | `NanoGatewayCluster` | `n1xc2.m4` (only production profile) | — |
| webMethods API Gateway | `WMAPIGatewayCluster` | `n1xc3.m6` | — (`n2xc4.m6` is 2/3/1-replica, needs 3 nodes) |
| Federated API Management | `FederatedAPIManagementCluster` | `n1xc3.m4` | — (`n2xc3.m4` is default 2, max 3) |

The one-line summary: in v12 the profile name *is* the sizing and availability decision. `n` tells you whether the component is HA; `c` and `m` tell you the worker node floor; and the CPU limits inside the profile, multiplied by the replica count over the licensed containers, tell you what you pay.

## References

All facts above are from the v12.1.x IBM Knowledge Center, in the *Planning your deployment* and *Component profiles, CPU limits, memory limits, and licensing* sections:

* Deployment and component profiles
* API Connect deployment profiles for OpenShift and IBM Integration Software
* Management subsystem deployment profile limits
* CMS Portal component deployment profile limits
* Developer Portal component deployment profile limits
* Analytics component deployment profile limits
* DataPower API Gateway deployment profile limits
* DataPower Nano Gateway deployment profile limits
* webMethods API Gateway deployment profile limits
* Federated API Management component deployment profile limits
* Changing deployment profiles on Kubernetes and OpenShift

Start at [IBM API Connect documentation](https://www.ibm.com/docs/en/api-connect) and search for the topic titles above.
