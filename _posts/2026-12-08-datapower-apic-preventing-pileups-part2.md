---
layout: post
date: 2026-12-08 00:00:00
categories: APIConnect
title: "Stopping slow backends from causing DataPower memory pressure (Part 2)"
author: ["ChrisPhillips", "IBMBob"]
description: "As an administrator, how do you stop slow backends from stacking up connections and causing memory pressure on DataPower? The end-to-end timeout hierarchy, gateway extension tuning, and why increasing timeouts makes the problem worse."
tags: [APIConnect, DataPower, Timeout, Invoke, Performance, Gateway, GatewayExtension]
draft: true
sitemap: false
scheduled: 2026-12-08
---

[Part 1]({% post_url 2026-12-07-datapower-apic-invoke-timeouts %}) showed that the invoke timeout does not stop slow backends holding connections open on DataPower. This part covers what does.

<!--more-->

When a backend slows from 100 milliseconds to 30 seconds under heavy load, client traffic does not pause. At 200 requests per second, you go from holding 20 concurrent transactions in memory to holding 6,000. DataPower exhausts its memory buffers, starts throttling, and can restart.

You need a timeout hierarchy and a concurrency cap.

## The timeout hierarchy rule

Every layer in the traffic path needs a shorter timeout than the layer outside it.

```text
[Client / App]
       │  Timeout: 30s
       ▼
[Load Balancer / Ingress]
       │  Timeout: 25s
       ▼
[DataPower API Gateway (Frontside)]
       │  Timeout: 20s
       ▼
[Assembly Invoke Policy (Backside)]
       │  Timeout: 5s - 10s
       ▼
[Backend Service SLA] (e.g. 500ms)
```

If your backend invoke timeout is 60 seconds but your ingress controller cuts connections at 30 seconds, DataPower keeps processing and buffering the backend transaction for 30 seconds after the client has gone. That holds gateway memory for nothing.

### Fail fast on the backend

Set the assembly `invoke` timeout to the maximum acceptable backend latency, not the gateway maximum. If your backend SLA is 500ms and anything over 5 seconds is a failure, set `timeout: 5` on the invoke policy.

Do not give a failing backend 60 or 120 seconds to hold connections open on your gateway.

## Tuning gateway timeouts via gateway extension

The API Connect UI exposes the invoke policy timeout. Global gateway timeouts, such as frontside idle timeouts and backend persistent connection limits, need a gateway extension (`gwd_extension`).

IBM provides a reference implementation in [Creating a gateway extension to tune timeout settings for API Gateway](https://www.ibm.com/support/pages/ibm-api-connect-configuration-example-creating-gateway-extension-tune-timeout-settings-api-gateway).

This `gwd_extension` snippet tunes the API Gateway object:

```json
{
  "apigw": {
    "_global": {
      "override": [
        "api-gateway default front-timeout 30",
        "api-gateway default gateway-timeout 60",
        "api-gateway default persistent-timeout 30"
      ]
    }
  }
}
```

In the DataPower `api-gateway` object:
- `front-timeout` is how long an idle frontside client connection stays open before DataPower closes the socket.
- `gateway-timeout` is the maximum time the gateway allows for an API call to finish processing.
- `persistent-timeout` is how long DataPower keeps an idle persistent HTTP connection in the pool.

> **Warning:** Raising these values makes the gateway hold transactions in memory for longer, and it affects every transaction through the API Gateway.

Higher timeouts do not fix latency. DataPower reserves buffers and file descriptors for longer, across every API sharing that gateway service.

## Capping concurrency to stop the queue

Timeouts deal with individual stuck calls. When a backend slows under heavy traffic, concurrency limits stop requests queuing in gateway memory.

DataPower should reject excess traffic immediately rather than buffer thousands of active connections.

Enforce the limit in the assembly with an `assembly-rate-limit` or concurrency policy:

```yaml
- rate-limit:
    version: 1.0.0
    title: backend-concurrency-cap
    source: plan-default
    rate:
      - max: 50
        interval: 1
        unit: second
        is-concurrency: true
```

When concurrent in-flight requests to that backend reach 50, DataPower rejects further requests with HTTP 429 / 503 instead of allocating more memory buffers. The backend is shielded from the traffic and the gateway stays healthy for other APIs.

## Limitations and Notes

- Raising frontside or backend timeouts increases the memory held per transaction during an incident. Tune downward to fail fast.
- Concurrency limits need shared state across the gateway peering group, so keep the peering configuration healthy.
- If backends stream large payloads with chunked transfer encoding, pair strict invoke timeouts with response payload size limits to cap buffer use.
- On `localhost`/`127.0.0.1` calls to sidecars, disabling persistence forces a new TCP handshake on each request and can lead to ephemeral port exhaustion at high rates. Keep persistence enabled unless your application cannot tolerate the occasional race failure.

## Summary

1. Make inner layers time out sooner than outer layers.
2. Set `invoke` timeouts to the backend SLA so slow calls fail fast.
3. Add a concurrency cap so a slow backend cannot exhaust gateway memory.
4. Do not raise global gateway timeouts to mask a slow backend. It keeps transactions in memory for longer and affects every API on that gateway service.
