---
layout: post
date: 2026-12-09 00:00:00
categories: APIConnect
title: "The RateLimit policy in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "Worked examples of the DataPower Nano Gateway RateLimit policy in IBM API Studio, with the code view YAML and the real response: a windowed limit, per-tenant keys, weighted calls, refunds, continue and return500."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, RateLimit]
draft: true
sitemap: false
scheduled: 2026-12-09
---

RateLimit counts calls inside a window. This post runs seven variations against a real gateway, with the YAML from API Studio code view and the status the caller got.

<!--more-->

The traffic post covers `CountLimit`.

**Contents**

* TOC
{:toc}

## The test project

One API Studio project, one API called `nano-ratelimit`, one operation per variation. Every operation calls the same echo backend, which returns the headers it received. A refused call never reaches it.

`ExtractIdentity`, `Authenticate` and `Authorize` check client credentials, then a `RateLimit` runs before an `invoke`.

Every call goes to the published product URL with the client credentials of a subscribed application. Most operations take a `run` query parameter. It is part of the limit key in these samples, so I can use a new bucket for each test:

```bash
curl -s \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-ratelimit/rate/consume?run=test1"
```

## How a limit is built

In API Studio a limit is two resources. A `RateLimitDef` holds the numbers. The `RateLimit` policy references it:

```yaml
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-def-quota
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 3
  intervalLen: 1
  intervalUnit: minute
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        dynamicValue: $queryParameter('request', 'run')
```

```yaml
kind: RateLimit
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-consume
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  limits:
    - limitDef:
        name: quota
        operation: consume
        definition:
          $ref: nanogw-policy-samples:nano-ratelimit-def-quota:1.0.0
```

`max` is the allowance for each interval. `intervalLen` and `intervalUnit` set the window. I used one minute throughout. My project used the two-resource form above.

`dynamicValue`, `weightExpr` and `exceedAction` sit under `extensions.dp-nano-gateway.spec` in my project files.

## Example 1: three a minute

`consume` takes one unit per call. The window is `max: 3` per minute, keyed on `?run=`.

```bash
curl ... "https://<gateway-host>/1.0.0/nano-ratelimit/rate/consume?run=test1"
```

Four calls in a row:

| Call | Status |
|---|---|
| 1 | 200 |
| 2 | 200 |
| 3 | 200 |
| 4 | 429 |

The fourth call:

```
HTTP/2 429

Too Many Requests
```

The gateway answered. The backend never saw the fourth call. The refusal has no `Content-Type` and no `Retry-After` header.

## Example 2: one bucket per tenant

Key the limit on a header the caller sends:

```yaml
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-def-tenant
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 2
  intervalLen: 1
  intervalUnit: minute
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        dynamicValue: $header('request', 'X-Tenant') & ':' & $queryParameter('request', 'run')
```

The `& ':' & $queryParameter(...)` tail exists only so I can replay the test.

```bash
curl ... -H 'X-Tenant: acme' "https://<gateway-host>/1.0.0/nano-ratelimit/rate/keyed?run=test2"
```

Three calls with `acme` and one with `globex`:

| Tenant | Call | Status |
|---|---|---|
| acme | 1 | 200 |
| acme | 2 | 200 |
| acme | 3 | 429 |
| globex | 1 | 200 |

`globex` had its own two calls. Exhausting `acme` did not touch it.

## Example 3: weighted calls

`weightExpr` makes the cost of a call a number the request computes:

```yaml
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-def-weighted
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 10
  intervalLen: 1
  intervalUnit: minute
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        weightExpr: $number($header('request', 'X-Weight'))
        dynamicValue: $queryParameter('request', 'run')
```

```bash
curl ... -H 'X-Weight: 7' "https://<gateway-host>/1.0.0/nano-ratelimit/rate/weighted?run=test3"
```

Four calls on the same key:

| `X-Weight` | Status | Units used |
|---|---|---|
| 7 | 200 | 7 of 10 |
| 4 | 429 | still 7 |
| 3 | 200 | 10 of 10 |
| 1 | 429 | still 10 |

A refused call did not spend anything.

I tried three bad values on fresh keys:

| `X-Weight` | Status |
|---|---|
| (no header) | 500 |
| `0` | 500 |
| `1.5` | 500 |

The runtime did not fall back to a weight of 1.

## Example 4: a refund that does not work across operations

`consume` takes a unit. `replenish` gives it back. This looks like a reservation: take the unit before the work and return it if the work fails.

```yaml
kind: RateLimit
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-refund
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  limits:
    - limitDef:
        name: refundable
        operation: replenish
        definition:
          $ref: nanogw-policy-samples:nano-ratelimit-def-refundable:1.0.0
```

The definition is `max: 1` per minute. I used a `consume` in one operation and the `replenish` above in another, both with the same limit name, the same definition and the same key. Four calls:

| Call | Status |
|---|---|
| `GET /rate/refundable` | 200 |
| `GET /rate/refundable` | 429 |
| `GET /rate/refund` | 200 |
| `GET /rate/refundable` | 429 |

The refund ran and returned `200`. The bucket stayed empty. A `replenish` in one operation did not restore a `consume` in another.

## Example 5: count but do not refuse

`exceedAction` decides what an over-limit call does:

| Value | Over-limit result |
|---|---|
| `return429` | `429`. The default |
| `return500` | `500` |
| `continue` | the call carries on |

With `continue` the counter still moves but nothing is refused:

```yaml
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-def-continue
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 1
  intervalLen: 1
  intervalUnit: minute
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        exceedAction: continue
        dynamicValue: $queryParameter('request', 'run')
```

Three calls with `max: 1`:

| Call | Status |
|---|---|
| 1 | 200 |
| 2 | 200 |
| 3 | 200 |

The second and third calls were over the limit and still reached the backend.

## Example 6: report it as a 500

```yaml
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: nano-ratelimit-def-return500
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 1
  intervalLen: 1
  intervalUnit: minute
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        exceedAction: return500
        dynamicValue: $queryParameter('request', 'run')
```

First call `200`. Second call:

```
HTTP/2 500

Internal Server Error
```

## Summary

- Pick `max` and the window first.
- `dynamicValue` gave `acme` and `globex` separate buckets.
- A missing weight header, `0` and `1.5` all returned `500`.
- A `replenish` in one operation did not restore a `consume` in another.
- With `exceedAction: continue` over-limit calls reached the backend. With `return500` the second call returned `500`.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-ratelimit*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway with the API Connect 12.1 documentation set. Check the version you run.
