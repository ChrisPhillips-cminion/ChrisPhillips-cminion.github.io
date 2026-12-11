---
layout: post
date: 2026-12-26 00:00:00
categories: APIConnect
title: "API Connect v12 deployment profiles: every profile for every component, and what each one means"
author: ["ChrisPhillips", "IBMBob"]
description: "API Connect v12 ships 33 deployment profiles across eight components, and the name carries most of the answer: `n3xc2.m16` is three replicas, two cores and 16 GB per worker node. The traps are what the name hides, like `n2xc4.m6` on the webMethods gateway still needing three worker nodes, and the `c1` Analytics profiles that don't collect analytics data."
tags: [APIConnect, APIConnectv12, DeploymentProfiles, Sizing, HA, OpenShift, Kubernetes, DataPower, NanoGateway, webMethods, DeveloperPortal, CMSPortal, FederatedAPIManagement]
draft: true
sitemap: false
scheduled: 2026-12-26
---

In API Connect v12 you don't size a deployment by hand-editing container resources. Every component is deployed with a named profile, set in one field: `spec.profile` in the component's custom resource. The profile sets the default replica count and the CPU and memory requests and limits for every container, plus the PVC sizes.

The facts come straight from the v12.1.x IBM Knowledge Center (topic names are at the end), so you can hold the post against the docs.

***Note: this information is subject to change between versions, so please check the [API Connect KC](https://www.ibm.com/docs/en/api-connect) for the latest information.***

<!--more-->

* TOC
{:toc}

## 1. How to read a profile name: nAxcB.mC

Every profile for every component uses the same naming convention: `nAxcB.mC`.

| Segment | Meaning |
|---|---|
| `nA` | The number of replicas of each pod. Each replica must run on a different worker node. |
| `cB` | The minimum number of virtual cores required on the worker node to deploy the profile. |
| `mC` | The minimum amount of memory, in GB, required by the profile on the worker node. |

So `n3xc4.m8` means: three replicas of every pod (spread across three worker nodes), each worker node providing at least 4 cores and 8 GB of memory. `n1xc2.m16` means one replica of every pod, deployable on a single worker node with at least 2 cores and 16 GB.

## 2. The HA question: n1, n2 and n3

The first segment is the one that matters most, because it is the availability statement:

* `n1` profiles are not HA. They provide a single replica of each pod and can be deployed on a single worker node. If a pod fails, that component is unavailable until Kubernetes restarts it.
* `n3` profiles are HA. They provide three replicas of each pod and require at least three worker nodes. If one replica pod fails, the other two replicas continue serving requests.
* `n2` profiles exist on some components (Developer Portal, webMethods API Gateway, Federated API Management). Read the component section carefully, because on some of them the replica pattern is not uniform across pods, and the webMethods `n2xc4.m6` profile still requires three worker nodes because its `opensearch` runs three replicas.

## 3. What a profile actually sets

A profile is not a guideline. The operator applies it as the default values for CPU and memory requests and limits, and replica counts. Overrides are possible, and section 12 covers how far that goes.

## 4. Management component (`ManagementCluster`)

Six profiles. The `n3` set is HA; the `n1` set isn't.

| Profile | Replicas | HA | apim limit | postgres limit | taskmanager limit |
|---|---|---|---|---|---|
| `n1xc2.m16` | 1 | No | 625m | 750m | 625m |
| `n1xc3.m16` | 1 | No | 900m | 1200m | 900m |
| `n1xc4.m16` | 1 | No | 1250m | 1500m | 1250m |
| `n3xc2.m16` | 3 | Yes | 625m | 750m | 625m |
| `n3xc3.m16` | 3 | Yes | 900m | 1200m | 900m |
| `n3xc4.m16` | 3 | Yes | 1250m | 1500m | 1250m |

What the profile names mean here: moving from `c2` to `c4` raises the CPU limits of `apim`, `postgres` and `taskmanager` (and several other containers) on each replica; moving from `n1` to `n3` triples the replicas. The `postgres` container has a 150 Gi PVC on the `n1xc3.m16` and `n1xc4.m16` profiles and a 230 Gi PVC on the three-replica profiles.

Two things sit outside the per-profile tables. First, all Management profiles run job pods for startup, upgrade, backup and restore tasks (`management-up-apim-schema`, `management-up-apim-data-populate`, `management-up-lur-schema`, `management-up-lur-data-populate`, `management-apim-restore`). Second, optional features add containers on top of the profile: API governance (`compliance-service`, `compliance-ui`), the API Assistant set (`agent`, `api-assistant-proxy`, `genai-service`, `api-assistant-tools-registry`, codegen and connector containers), and 2DCDR (`postgres-remote` tunnels).

## 5. CMS Portal component (`PortalCluster`)

Six profiles.

| Profile | Replicas | HA | web limit |
|---|---|---|---|
| `n1xc2.m8` | 1 | No | 2000m |
| `n1xc4.m16` | 1 | No | 4000m |
| `n1xc8.m16` | 1 | No | 8000m |
| `n3xc3.m8` | 3 | Yes | 3000m |
| `n3xc4.m8` | 3 | Yes | 4000m |
| `n3xc8.m16` | 3 | Yes | 8000m |

The `n1xc2.m8` profile is only recommended for **sandbox and testing**.

The profile sets the limits on the `db` (and `dbproxy`), `www` (web and admin) and `nginx` containers. A `sync-backup` job pod handles scheduled portal backups; it is identical across profiles. The `db-remote`, `www-remote` and `tunnel` pods only appear for 2DCDR deployments, where their replica count matches the remote site's profile.

## 6. Developer Portal component (`DevPortalCluster`)

This is the second portal, deployed with its own CR, and it has just two profiles.

| Profile | devportal replicas | proxy replicas | HA |
|---|---|---|---|
| `n1xc2.m4` | 1 | 1 | No |
| `n2xc2.m4` | 2 | 1 | Partial |

Container limits are `devportal` 2000m and `proxy` 750m. Note the meaning of `n2` here: on `n2xc2.m4` the `devportal` pod runs two replicas but `proxy` stays at one.

## 7. Analytics component (`AnalyticsCluster`)

Ten profiles, and the list is where the meaning lives. The `c1` profiles are a different kind of Analytics deployment, not a smaller analytics one:

> The `c1` profiles (`n1xc1.m16` and `n3xc1.m16`) do not support analytics data collection. Do not enable `analyticsMode` when you use `c1` profiles. These profiles are designed for Developer Portal, Federated API Management, and API Agent mode without analytics ingestion.

The operator enforces this: on `c1` you must enable at least one of `federatedAPIManagementMode`, `devPortalMode`, `apiAgentMode` or `apiSecurityMode`, and `analyticsMode` must stay off. Ingestion is disabled by default on `c1`; it can be enabled when `federatedAPIManagementMode: true` for audit event routing, and when enabled it runs one replica (400m CPU limit).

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

Storage type is a choice on the three-replica profiles: `shared` gives you one storage pod (`storage`, plus `stunnel` when the storage is remote); `dedicated` gives you two (`storage` and `storage-os-master`). The `warehouse` and `forklift` containers run one replica even on the `n3` profiles. Every profile also runs `osinit` and `oscron` job pods.

One AnalyticsCluster resource can also act as the backend for Federated API Management and the Developer Portal. The KC is explicit that running those workloads on the same cluster reduces the capacity available for analytics, and that you should plan for extra resources, for example a larger deployment profile and more disk space.

## 8. DataPower API Gateway component (`GatewayCluster`)

Four profiles, and the simplest decode in the product: the `c` number is the CPU limit of the `datapower` container, and memory is 8 Gi on all of them.

| Profile | Replicas | HA | datapower limit |
|---|---|---|---|
| `n1xc1.m8` | 1 | No | 1000m / 8Gi |
| `n1xc4.m8` | 1 | No | 4000m / 8Gi |
| `n3xc1.m8` | 3 | Yes | 1000m / 8Gi |
| `n3xc4.m8` | 3 | Yes | 4000m / 8Gi |

All profiles show a PVC size of 30Gi, but that is only required if the Token Management Service (TMS) is enabled. If TMS isn't enabled, there is no PVC requirement.

## 9. DataPower Nano Gateway component (`NanoGatewayCluster`)

One profile. The KC flags it as an important note.

> The `n1xc2.m4` profile is the only supported production profile for the Nano Gateway subsystem.

There is no `n3` Nano Gateway profile. The single-replica footprint of `n1xc2.m4` covers the stateless management pods. It says nothing about the data-plane runtime instances: those are configured per published product, and they are what scale to serve traffic. The profile deploys these pods.

| Pod | CPU limit | Replicas |
|---|---|---|
| `nanogw-gateway-proxy` | 750m | 1 |
| `nanogw-analytics-collector` | 750m | 1 (HPA to 5) |
| Management instance | 300m | 1 |
| Runtime for gateway API pod | 300m | 1 |
| Runtime product pod (one per published product) | 300m | 1 per published product |

Scaling is per component, and the profile doesn't decide all of it.

* `nanogw-gateway-proxy` runs as a single replica **by design**. It is stateless and rebuilds its entire state from API Manager snapshots on startup.
* `nanogw-analytics-collector` defaults to 1 replica with HPA enabled up to 5 replicas at a 70% CPU target.
* `nanogw-management` and `nanogw-runtime-config` default to 1 replica; the counts are controllable via `spec.template` overrides in the `NanoGatewayCluster` CR.
* `nanogw-runtime` is scaled by the HPA setting configured during registration in API Connect Manager; that is what adds or removes runtime product pods as traffic changes.

So the honest reading of the Nano Gateway profile: the profile fixes the small management footprint, and data-plane capacity comes from the runtime pods, one per published product, scaled through the HPA setting and template overrides rather than through a different profile name.

## 10. webMethods API Gateway component (`WMAPIGatewayCluster`)

Two profiles.

| Profile | apigateway | opensearch | proxy | HA |
|---|---|---|---|---|
| `n1xc3.m6` | 1 replica | 1 replica | 1 replica | No |
| `n2xc4.m6` | 2 replicas | 3 replicas | 1 replica | Partial |

Container limits are the same in both profiles (`apigateway` 2000m, `opensearch` 2000m, `proxy` 750m). The `n2xc4.m6` profile requires **three worker nodes**, because its own `opensearch` runs three replicas even though the profile is named `n2`. The KC states the node requirement explicitly.

That OpenSearch belongs to the gateway, not to Analytics. The KC's own `sudo apic status` output lists `wmapig-2920f9d1-apigateway-0`, `wmapig-2920f9d1-opensearch-0` and `wmapig-2920f9d1-proxy-...` in the same gateway CR, so the pod forcing the third node is one the gateway carries itself.

## 11. Federated API Management component (`FederatedAPIManagementCluster`)

Two profiles, five pods each: `ingw` (mtls-gw), `ingress`, `asset-catalog`, `metrics-processor` and `webapp`. Container limits are `asset-catalog` 1000m and `metrics-processor` 2000m.

| Profile | Replicas per pod | HA |
|---|---|---|
| `n1xc3.m4` | 1 | No |
| `n2xc3.m4` | Default 2, max 3 | Yes |

On `n2xc3.m4` every pod can scale from the default 2 replicas up to a maximum of 3.

## 12. Mixing, matching and changing profiles

Three properties of the profile system are worth stating plainly.

1. Component profiles don't have to match. A three-replica Management component can run with a one-replica Portal component. Each component's profile is chosen independently.
2. Multiple instances of a component can coexist, each with its own profile, for example a three-replica Management component with two Portal services, one `n1` and one `n3`.
3. Profiles can be changed after installation. Edit the CR (`kubectl edit ManagementCluster`, `PortalCluster`, `AnalyticsCluster`, `GatewayCluster`) and change `spec.profile`. The KC lists four caveats.
   * Changing from a one-replica to a three-replica profile requires three-replica hardware, meaning at least 3 worker nodes.
   * There might be downtime during the change, based on the resources configured for each microservice in the profile.
   * Analytics: if you have a three-replica profile and want to change to one replica, you must first change the analytics configuration to shared storage, because dedicated storage isn't supported on the one-replica profile.
   * Management: if the `natscluster` pods continue to restart after changing to a three-replica profile, delete all three pods to restart them in clustered mode.

There are further ways to override these details beyond the profile itself. Raise a support case if you require this.

## 13. Quick reference

| Component | CR | Not HA | HA |
|---|---|---|---|
| Management | `ManagementCluster` | `n1xc2.m16`, `n1xc3.m16`, `n1xc4.m16` | `n3xc2.m16`, `n3xc3.m16`, `n3xc4.m16` |
| CMS Portal | `PortalCluster` | `n1xc2.m8`, `n1xc4.m16`, `n1xc8.m16` | `n3xc3.m8`, `n3xc4.m8`, `n3xc8.m16` |
| Developer Portal | `DevPortalCluster` | `n1xc2.m4` | none (`n2xc2.m4` is 2-replica) |
| Analytics | `AnalyticsCluster` | `n1xc1.m16`, `n1xc2.m16`, `n1xc4.m32`, `n1xc6.m48` | `n3xc1.m16`, `n3xc4.m32`, `n3xc6.m48`, `n3xc8.m64`, `n3xc8.m96`, `n3xc8.m128` |
| DataPower API Gateway | `GatewayCluster` | `n1xc1.m8`, `n1xc4.m8` | `n3xc1.m8`, `n3xc4.m8` |
| DataPower Nano Gateway | `NanoGatewayCluster` | `n1xc2.m4` (only production profile) | none |
| webMethods API Gateway | `WMAPIGatewayCluster` | `n1xc3.m6` | none (`n2xc4.m6` is 2/3/1-replica, needs 3 nodes) |
| Federated API Management | `FederatedAPIManagementCluster` | `n1xc3.m4` | none (`n2xc3.m4` is default 2, max 3) |

## References

All facts above are from the v12.1.x IBM Knowledge Center. Search the KC for these sections to check any of it.

* Deployment and component profiles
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

## Related posts

- [QuickNote: a page of publish errors, and the setting that wasn't the problem]({% post_url 2026-12-20-apic-studio-nanogw-publish-error-misread %}). What a Nano Gateway deployment looks like from the error side, and why the culprit is usually not the policy.
- [Nano Gateway RateLimit policy examples]({% post_url 2026-12-09-apic-studio-nano-gateway-ratelimit-policy-examples %}). The runtime product pods from this post, doing actual work behind a published product.
- [Kubernetes health probes: what they actually mean to API Connect and DataPower]({% post_url 2026-12-11-datapower-ocp-health-probes %}). The pod-level settings that sit underneath every profile here, and which defaults are too tight.
- [The invoke timeout does not measure the whole transaction]({% post_url 2026-12-07-datapower-apic-invoke-timeouts %}). Why a three-replica gateway still struggles with slow backends.
