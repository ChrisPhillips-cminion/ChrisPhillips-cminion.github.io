---
layout: post
date: 2026-12-07 00:00:00
categories: APIConnect
title: "What the API Connect invoke timeout actually does in DataPower"
author: ["ChrisPhillips", "IBMBob"]
description: "You set a 120-second timeout on your API Connect invoke policy, but analytics shows successful calls taking four minutes. What the invoke timeout actually measures, why trickling payloads bypass it, and how slow backends cause gateway memory pressure."
tags: [APIConnect, DataPower, Timeout, Invoke, Performance, Gateway]
draft: true
sitemap: false
scheduled: 2026-12-07
---

A transaction in API Connect analytics takes 240 seconds to finish. The assembly invoke policy has a timeout of 120 seconds.

<!--more-->

The invoke timeout does not measure the whole transaction.

## What the invoke timeout actually measures

The `timeout` property on an API Connect `invoke` policy (default 60 seconds) is an idle timer waiting for the backend to start sending its HTTP response. It is not a stopwatch on the whole transaction.

In your API assembly definition in API Connect (what you see in the Assembly UI and OpenAPI YAML), the invoke policy is configured like this:

```yaml
- invoke:
    version: 2.3.0
    title: invoke
    target-url: http://backend.example.com/api/v1/orders
    timeout: 60
    verb: keep
    backend-type: detect
    chunked-uploads: true
    persistent-connection: true
    follow-redirects: false
    inject-proxy-headers: false
    inject-user-agent: true
    stop-on-error:
      - ConnectionError
```

DataPower compiles this policy into a native `assembly-invoke` object where `timeout` maps to the backend socket response timer and `stop-on-error` catches `ConnectionError`.

When DataPower executes an `invoke` policy:

1. It opens a TCP connection (or reuses a persistent one from the pool) to the backend.
2. It sends the request payload.
3. It starts the `timeout` clock, waiting for the backend to send the HTTP response headers.

If the backend does not respond with any HTTP data within the configured timeout window, DataPower terminates the connection, triggers a `ConnectionError`, and diverts the transaction to your assembly error catch rule (returning an HTTP 500 by default).

If the backend sends the HTTP response status line and headers at second 118, the timeout condition is satisfied. The timer stops ticking for response headers.

## The trickle problem: why slow payloads bypass the timeout

The invoke timeout only fires when no data arrives at all.

- TCP keep-alives do not prevent a timeout. They are empty ACK probes at layer 4. They hold the TCP connection open in the network stack but do not satisfy DataPower's application-level read timer. If a backend sends TCP keep-alives while stalling on the HTTP response, the invoke timeout still fires and takes the HTTP 500 error path.
- HTTP keep-alive (`Connection: keep-alive`) is socket persistence between requests. During an active request, the connection is either waiting for bytes or receiving bytes.
- Trickled payload bytes reset the clock. Say the backend sends HTTP headers, then a few bytes every ten seconds with `Transfer-Encoding: chunked`. DataPower is reading application data, so the socket is never idle.

A backend can take four minutes to deliver a 50 KB payload without ever triggering a 120-second invoke timeout, as long as no individual gap between arriving chunks exceeds the inactivity timer.

## Persistent connections and connection pooling

By default, `persistent-connection` is enabled (`on`) on every `assembly-invoke` action.

Persistent connections let DataPower keep backend TCP sockets open in a pool and reuse them across API calls. That avoids the TCP and TLS handshake on every transaction.

Three settings control them:
1. Inactivity time: how long an idle pooled connection stays open before DataPower closes it.
2. Usage time (lifetime): the maximum duration of a single socket connection.
3. Usage count: the maximum number of requests sent over a single socket before it is retired.

Most backend HTTP servers enforce their own keep-alive timeouts and maximum request counts. With `persistent-connection on`, DataPower keeps the socket pool until the server closes it or the idle timeout expires.

### Persistence over localhost and port exhaustion

An old DataPower guideline recommended disabling persistence for loopback connections (`127.0.0.1` or `localhost`). It came from an edge-case race where both sides close the socket at the same moment. That fails roughly one transaction in a million.

If your application can tolerate or retry a one-in-a-million failure, use persistence over localhost.

Disabling persistence on localhost has a cost too. Under high request volume, a new TCP connection for every request can lead to ephemeral port exhaustion on the loopback interface as sockets accumulate in `TIME_WAIT`.

## How slow backends cause gateway memory pressure

Teams often set a 120-second timeout expecting the gateway to cut off a struggling backend after two minutes. It does not.

Under load:
- 1,000 clients make API calls per minute.
- A downstream backend slows down, taking 180 seconds to trickle each response back.
- Data keeps trickling in, so none of the 120-second invoke timeouts fire.
- All 1,000 transactions stay active in DataPower memory at the same time.

Each in-flight transaction holds socket descriptors, assembly context variables and streaming buffers. As concurrent connections pile up, DataPower comes under memory pressure, starts watchdog throttling, and can restart when memory runs out.

The slow backend is never cut off. Transactions stay open on the gateway until resources run out.

## How to protect the gateway

There are three things to do on the gateway.

### 1. Reduce invoke timeouts to fail fast
Set the invoke timeout to what you expect from the service. If a backend normally responds in 200ms and should never take more than 5 seconds, set the timeout to 5 seconds, not 60 or 120. A fast error protects the gateway and tells the client straight away.

### 2. Set frontside client timeouts
Align your client-facing timeouts with your backend SLAs. If your ingress controller or load balancer cuts connections at 60 seconds, an invoke timeout of 120 seconds means DataPower keeps processing after the client has gone.

### 3. Use gateway extensions for backend pooling limits
For hard caps on backend persistent connection lifetimes, connection limits or socket idle timers that the assembly UI does not expose, set backend connection properties or User Agent settings in a gateway extension (`gwd_extension`). IBM has a configuration example and walkthrough in [Creating a gateway extension to tune timeout settings for API Gateway](https://www.ibm.com/support/pages/ibm-api-connect-configuration-example-creating-gateway-extension-tune-timeout-settings-api-gateway).

## Limitations and Notes

- The invoke `timeout` only controls the wait for the backend response on that invoke action. It is not an end-to-end timer.
- Sequential invoke policies in one assembly each have their own timer. Three invokes with 60-second timeouts can run for 180 seconds in total.
- Schema validation, XSLT or GatewayScript processing after the backend response is not bounded by the invoke timeout.

## Summary

The invoke timeout is an idle timer for the start of a response. If a backend starts replying and then trickles data, it does not protect the gateway. Set invoke timeouts to your backend SLA so slow calls fail fast, and do not treat the invoke policy as a transaction stopwatch.

*Next: [Stopping slow backends from causing DataPower memory pressure (Part 2)]({% post_url 2026-12-08-datapower-apic-preventing-pileups-part2 %}). The timeout hierarchy, gateway extension tuning, and why raising timeouts makes the problem worse.*
