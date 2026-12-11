---
layout: post
date: 2026-12-21 00:00:00
categories: APIConnect
title: "Load balancing, retry and circuit breaking in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "Worked examples of the DataPower Nano Gateway LoadBalancer, Retry and EnforceCircuitBreaker policies in IBM API Studio, with the code view YAML and the real response: round robin, weighted random, a retry that hides a failure, a retry that gives up and a circuit that opens."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, LoadBalancer, Retry, CircuitBreaker]
draft: true
sitemap: false
scheduled: 2026-12-21
---

`LoadBalancer`, `Retry` and `EnforceCircuitBreaker` deal with a backend that misbehaves. This post runs each against a real gateway, with the YAML from API Studio code view and the response that came back.

<!--more-->

The companion post on control flow covers `Or` and `Try`, which handle a failure inside one request. These three policies deal with failures across requests.

**Contents**

* TOC
{:toc}

## 1. The test project

One API Studio project, one API called `nano-resilience`, one operation per example. The backend is two small pods, `echo` and `echo2`. Each answers `{"instance": "<pod>"}` on `/instance`. `/fail` always returns `500`. `/flaky` returns `500` on the first call for a given `key`, then `200`.

`ExtractIdentity`, `Authenticate` and `Authorize` check client credentials, then an `OperationSwitch` sends each operation to its own policies.

Every call goes to the published product URL with the client credentials of a subscribed application:

```bash
curl -s \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-resilience/lb/round-robin"
```

## 2. Example 1: round robin

`LoadBalancer` is an `invoke` with a pool instead of a URL. Each endpoint is a full invoke target, plus its own `suspendTimeout`:

```yaml
kind: LoadBalancer
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-lb-round-robin
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  output: response
  roundRobinHttp:
    verb: GET
    endpoints:
      - endpoint:
          name: echo-1
          url: http://echo.pi-sample.svc.cluster.local/instance
          urlType: plain
          version: HTTP/1.1
          timeout: 10
          persistentConnections: true
        suspendTimeout: 60
      - endpoint:
          name: echo-2
          url: http://echo2.pi-sample.svc.cluster.local/instance
          urlType: plain
          version: HTTP/1.1
          timeout: 10
          persistentConnections: true
        suspendTimeout: 60
```

Four calls in a row:

```
{"instance": "echo-2"}
{"instance": "echo-1"}
{"instance": "echo-2"}
{"instance": "echo-1"}
```

The calls alternate. The first one landed on `echo-2`. One call cannot tell a load balancer from an invoke, so I ran four.

## 3. Example 2: weighted random

`weightedRandomHttp` is the same pool with a `weight` on each endpoint and a random choice:

```yaml
kind: LoadBalancer
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-lb-weighted
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  output: response
  weightedRandomHttp:
    verb: GET
    endpoints:
      - endpoint:
          name: echo-1
          url: http://echo.pi-sample.svc.cluster.local/instance
          urlType: plain
          version: HTTP/1.1
          timeout: 10
          persistentConnections: true
        suspendTimeout: 60
        weight: 9
      - endpoint:
          name: echo-2
          url: http://echo2.pi-sample.svc.cluster.local/instance
          urlType: plain
          version: HTTP/1.1
          timeout: 10
          persistentConnections: true
        suspendTimeout: 60
        weight: 1
```

Twenty calls:

| Instance | Calls |
|---|---|
| `echo-1` | 16 |
| `echo-2` | 4 |

Both members were used and the heavier one took 16 of the 20 calls.

## 4. Example 3: retry hides a transient failure

`Retry` runs its `execute` block. If it raises one of the `retryOn` errors, `Retry` waits `delay` milliseconds and tries again, up to `maxRetries` times:

```yaml
kind: Retry
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-retry-flaky
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  delay: 300
  maxRetries: 2
  retryOn:
    - CustomError
  execute:
    - $ref: nanogw-policy-samples:nano-resilience-invoke-flaky:1.0.0
```

The invoke inside has a `statusException` for `500`:

```yaml
kind: Invoke
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-invoke-flaky
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  endpoint:
    http:
      statusException:
        - pattern: '500'
      target:
        url: "'http://echo.pi-sample.svc.cluster.local/flaky?fail=1&key=' & $queryParameter('request', 'key')"
        urlType: jsonata
        timeout: 10
        version: HTTP/1.1
      verb: GET
```

The backend fails the first call for a given `key`. A fresh key each time makes the demo repeatable:

```bash
curl ... "https://<gateway-host>/1.0.0/nano-resilience/retry/flaky?key=test1"
```

```
HTTP/2 200
content-type: application/json

{"instance": "echo-1", "call": 2, "outcome": "success"}
```

`"call": 2` is the proof. The first attempt got a `500`, the runtime retried and the second attempt got a `200`. The caller never saw the failure. The call took 0.5 seconds.

`retryOn` takes an error type, not a status code. An invoke with `statusException` for `500` raises `CustomError`, so that is the type to list. `InternalError` would not match it.

## 5. Example 4: retry gives up

The same policy against a backend that always fails:

```yaml
kind: Retry
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-retry-exhausted
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  delay: 300
  maxRetries: 2
  retryOn:
    - CustomError
    - ConnectionError
  execute:
    - $ref: nanogw-policy-samples:nano-resilience-invoke-fail:1.0.0
```

```
HTTP/2 500

Internal Server Error
```

This took about 1.2 seconds. The caller got a `500` with the body `Internal Server Error`.

## 6. Example 5: circuit breaker

`EnforceCircuitBreaker` counts failures of its `execute` block. When the count crosses a threshold inside a window, it stops running that block and runs `fallbackExecute` instead:

```yaml
kind: EnforceCircuitBreaker
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-circuit-breaker
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  preventHalfOpen: true
  recoveryDuration: 10
  breakConditions:
    reportedFailures:
      failureCount: 3
      failureDuration: 30
  execute:
    - $ref: nanogw-policy-samples:nano-resilience-invoke-fail:1.0.0
  fallbackExecute:
    - $ref: nanogw-policy-samples:nano-resilience-throw-circuit-open:1.0.0
```

The invoke is the `/fail` one with `statusException` for `500`. The fallback throws a `503` from the gateway, so it needs no backend:

```yaml
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: nano-resilience-throw-circuit-open
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: 'circuit open: backend reported 3 failures in 30s'
      messageType: plain
      status: 503
```

Five calls in a row:

| Call | Status | Body |
|---|---|---|
| 1 | 500 | `Internal Server Error` |
| 2 | 500 | `Internal Server Error` |
| 3 | 500 | `Internal Server Error` |
| 4 | 503 | `circuit open: backend reported 3 failures in 30s` |
| 5 | 503 | `circuit open: backend reported 3 failures in 30s` |

Three failures opened the circuit. From call 4 the fallback answered.

I waited 40 seconds and called again. The circuit had closed, so the call reached the backend and failed with a `500`. Three more calls over the next 7 seconds all returned `500`.

## Summary

- Round robin alternated between the two pods. Weighted random sent 16 of 20 calls to the pod with weight 9.
- With `statusException` on the invoke, a `500` counted as a failure for `Retry` and for the circuit breaker.
- `Retry` hid a first-call `500`. Against a backend that always fails it returned a `500` after about 1.2 seconds.
- The circuit breaker opened after three failures and the fallback returned `503`.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-resilience*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway with the API Connect 12.1 documentation set. Check the version you run.
- I tested on the cluster, against one gateway replica.
- The retry timings are single measurements from my lab cluster.
