---
layout: post
date: 2026-12-18 00:00:00
categories: APIConnect
title: "QuickNote: the extra IP in X-Forwarded-For through APIC on SaaS isn't a problem, it's the standard working"
author: ["ChrisPhillips", "RickyMoorhouse"]
description: "A call goes through the API Connect SaaS free trial to a backend, and an unfamiliar IP turns up appended to X-Forwarded-For — so the backend denies it. That's not a fault: every proxy in the path appends an IP to the list, because that is how the header is defined. The real issue is the backend treating the header as a single client address instead of a chain of custody."
tags: [APIConnect, APIC, SaaS, X-Forwarded-For, HTTP, Security, Troubleshooting]
---

A question came through from someone routing calls through the API Connect SaaS free trial: their backend was seeing an IP appended to `X-Forwarded-For` that it didn't recognise — one that didn't belong to the IBM instance either — and the backend was denying the call because of it.

There's a short answer and a useful answer. The short answer: every element in the network path that proxies the request will add an IP to that list — it's how the standard works. Usually when I see questions like this, it's because the header is being misunderstood, misused, or both.

<!--more-->

## 1. The header is a list, and it's supposed to grow

`X-Forwarded-For` is not "the client's IP address". It's a running record of every connection a request has travelled over, and it's append-only by design. Each proxy in the path takes the address it received the request *from* and appends it to the front of the list. So a request that hops through two proxies arrives at the backend looking like:

```
X-Forwarded-For: 203.0.113.7, 198.51.100.2, 192.0.2.14
```

Reading left to right: the original client (as far as anyone can tell), then the IP each subsequent proxy saw on its inbound connection. The rightmost entry is always the most recent hop — the address of whatever is directly in front of the system reading the header.

An extra IP appearing in that list when you insert another proxy into the path is not an anomaly. It's the header doing exactly what it was defined to do. (The formalised successor, RFC 7239 `Forwarded`, works on the same chain-of-custody principle.)

## 2. What APIC SaaS is adding

When your call goes through the API Connect SaaS free trial, it isn't going straight from your client to your backend. It's traversing IBM's shared SaaS infrastructure first — ingress, load balancing, the gateway itself. Every one of those is a proxy hop, and every hop appends the address it saw. The "unfamiliar" IP is the SaaS infrastructure doing what any proxy does. It's not familiar to your IBM instance because it belongs to IBM's SaaS estate, not yours.

If it helps, run the same API through a gateway you control and watch the header: you'll see your own gateway's IP appended for exactly the same reason. The SaaS trial isn't doing anything different in kind — it's just another hop you don't own.

## 3. Why the backend denying on it is the actual problem

Here's the misuse. The backend is treating `X-Forwarded-For` as though it were a single-valued client address, seeing an entry it doesn't recognise, and refusing the call. But an unknown IP appearing in the list isn't evidence of anything — the list *grows by design* every time the network path grows. Denying on "there's an IP in here I don't know" will eventually deny every legitimate request that crosses any new proxy.

There's a second, subtler trap: the leftmost entry is trivially spoofable. Nothing stops a client from sending its own `X-Forwarded-For` header, and well-behaved proxies will append to it rather than replace it. Any security decision made on the leftmost value is a security decision made on data the client controls.

## 4. What to do instead

The header is a chain of custody, and the only sound way to read it is from a known trust boundary:

- **Count from the right, not the left.** The entry appended by the last proxy you *trust* is the client address as that proxy actually saw it. If your backend sits behind the APIC gateway, the useful client IP is the one the gateway appended — the entries to the right of it are IBM's infrastructure, the entries to the left are claims made by other parties.
- **Allowlist the proxy, not the chain.** If the backend needs to restrict who can talk to it, restrict it to the addresses it legitimately sits behind — the gateway's egress IPs, or whatever network hop is directly in front of it. Don't try to match "known good client IPs" against a list the client can contribute to.

Two lines on the backend — allowlist the hop in front of it, take the client address from the entry that hop appended — and the unfamiliar IP stops being a denial reason and becomes just another entry in the log.

## Related posts

- [API Connect - Filtering requests by source IP with the API Gateway]({% post_url 2024-11-5-APIC-FilterGwIP %}). The same header read at the front door instead of at the backend, with a GlobalPolicy and some GatewayScript doing the CIDR check.
- [Reverse Proxy API Connect - Nginx]({% post_url 2021-04-26-nignx-reverseproxy-apic %}). Putting another proxy in front of API Connect, which is another entry in the list by the time the call lands.
- [What the API Connect invoke timeout actually does in DataPower]({% post_url 2026-12-07-datapower-apic-invoke-timeouts %}). The other half of the gateway-to-backend call, and what the wire between APIC and your backend is actually doing.
