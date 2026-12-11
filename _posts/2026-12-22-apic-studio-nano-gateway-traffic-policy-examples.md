---
layout: post
date: 2026-12-22 00:00:00
categories: APIConnect
title: "CORS, CountLimit, Cache and SQLInjectionFilter in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "Worked examples of the DataPower Nano Gateway CORS, CountLimit, Cache and SQLInjectionFilter policies in IBM API Studio, with the code view YAML and the real responses, including the places where the gateway did not do what I expected."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, CORS, CountLimit, Cache, SQLInjection]
draft: true
sitemap: false
scheduled: 2026-12-22
---

CORS, CountLimit, Cache and SQLInjectionFilter each decide something before the backend sees the call. I ran each one against a real gateway and recorded what came back. Three of the results surprised me.

<!--more-->

For a limit that resets on a clock, see the RateLimit post. It also covers why a rate limit is a plan setting rather than an assembly policy.

**Contents**

* TOC
{:toc}

## 1. The test project

One API Studio project, one API called `nano-traffic`, one operation for each case:

| Operation | Policy | What it shows |
|---|---|---|
| `OPTIONS /cors/allowed` | `CORS` | Preflight from a listed origin |
| `OPTIONS /cors/denied` | `CORS` | Preflight from a denied origin |
| `GET /limit/count` | `CountLimit` | Refusing the third call |
| `GET /cache/read` | `Cache` | The second caller served from memory |
| `GET /security/sqli` | `SQLInjectionFilter` | A payload blocked, and a payload that is not |

`CORS` is not an assembly policy. It is a list of rules on the API itself, under `spec.cors`. The other three sit in an `OperationSwitch` assembly. There is no backend. Each operation builds its own response with a `Set` policy, so a response that came from a policy cannot be mistaken for one that came from a backend.

Every call goes to the published product URL with the client credentials of a subscribed application, except the CORS preflight, which I also ran without them:

```bash
curl -s -i \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<gateway-host>/1.0.0/nano-traffic/limit/count?client=test1"
```

TLS was validated against the cluster's own CA on every call.

## 2. Example 1: CORS preflight from a listed origin

The rules live in a `CORS` resource that the API references:

```yaml
kind: API
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  type: REST
  description: "Worked CORS/CountLimit/Cache/SQLInjectionFilter patterns for the DataPower Nano Gateway."
spec:
  api-spec:
    $path: ./nano-traffic-spec.yml
  policy-sequence:
    - $ref: nanogw-policy-samples:nano-traffic-sequence:1.0.0
  uriSchemes:
    $ref: nanogw-policy-samples:nano-traffic-uri:1.0.0
  cors:
    $ref: nanogw-policy-samples:nano-traffic-cors:1.0.0
```

```yaml
kind: CORS
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic-cors
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  rules:
    - action: allow
      originList:
        - https://app.example.test
      allowMethods: [GET, POST, OPTIONS]
      allowHeaders: [Content-Type, X-Request-Id, X-Version]
      exposeHeaders:
        predefined: true
        backend: true
      maxAge: 600
      allowCredentials: false
    - action: deny
      originList:
        - https://evil.example.test
```

The preflight a browser would send:

```bash
curl -i -X OPTIONS \
  -H 'Origin: https://app.example.test' \
  -H 'Access-Control-Request-Method: GET' \
  -H 'Access-Control-Request-Headers: X-Request-Id' \
  "https://<gateway-host>/1.0.0/nano-traffic/cors/allowed"
```

Response:

```
HTTP/2 204
access-control-allow-methods: GET
access-control-allow-headers: Content-Type
access-control-allow-headers: X-Request-Id
access-control-allow-headers: X-Version
access-control-allow-origin: https://app.example.test
vary: origin
```

The same call without the client credentials returns the identical response. That is correct. Browsers do not send credentials on a preflight, and the gateway answers it before any assembly runs. The `Set` policy behind `/cors/allowed` was never reached.

Three details:

* `Access-Control-Allow-Methods` holds only the method I asked about, not the `GET, POST, OPTIONS` I configured.
* `Access-Control-Allow-Headers` is the full configured list, not just `X-Request-Id`.
* There is no `Access-Control-Max-Age`.

The last one is a mistake in my project. The YAML says `maxAge: 600` and lint accepts it. I read the API resource on the cluster after publishing, and the rule has no `maxAge` field at all.

A real request from the same origin carries the response headers a browser needs:

```bash
curl -i -H "X-IBM-Client-Id: <client-id>" -H "X-IBM-Client-Secret: <client-secret>" \
  -H 'Origin: https://app.example.test' \
  "https://<gateway-host>/1.0.0/nano-traffic/limit/count?client=test1"
```

```
HTTP/2 200
access-control-expose-headers: location
access-control-expose-headers: retry-after
vary: origin
access-control-allow-origin: https://app.example.test
```

That is what `exposeHeaders.predefined: true` adds.

## 3. Example 2: a denied origin

The same rules, with `Origin: https://evil.example.test`:

```bash
curl -i -X OPTIONS \
  -H 'Origin: https://evil.example.test' \
  -H 'Access-Control-Request-Method: GET' \
  -H "X-IBM-Client-Id: <client-id>" -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<gateway-host>/1.0.0/nano-traffic/cors/denied"
```

```
HTTP/2 200

OK
```

No `Access-Control-Allow-*` header came back. The body is the plain text `OK`. It is not the JSON the `Set` policy would have built, so the assembly did not run.

A status check cannot tell this from a working call. A `200` came back. The test has to assert that `access-control-allow-origin` is absent.

The denial applies to any request with that `Origin`, not only the preflight. A normal `GET` to `/limit/count` with `Origin: https://evil.example.test` also returned `200` with the body `OK`, and none of the assembly's JSON. CORS is still not authorisation. A caller that sends no `Origin`, or a different one, is not affected. The assembly has to authenticate the request itself.

## 4. Example 3: an origin with no rule

This is the result I did not expect. I called the preflight with an origin that is in neither rule, asking for a method and a header that no rule allows:

```bash
curl -i -X OPTIONS \
  -H 'Origin: https://other.example.test' \
  -H 'Access-Control-Request-Method: DELETE' \
  -H 'Access-Control-Request-Headers: X-Anything' \
  -H "X-IBM-Client-Id: <client-id>" -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<gateway-host>/1.0.0/nano-traffic/cors/allowed"
```

```
HTTP/2 204
access-control-allow-methods: DELETE
access-control-allow-headers: X-Anything
access-control-allow-origin: https://other.example.test
vary: origin
```

The gateway echoed back the origin, the method and the header exactly as asked. An origin with no matching rule is allowed everything. The only way to refuse an origin is an explicit `deny` rule. Listing the origins you want does not make an allow-list.

I ran this once, for `GET` and for `DELETE`.

The reverse case also behaves as a refusal. The listed origin `https://app.example.test` asking for `DELETE`, which its rule does not allow, got `200` and `OK` with no CORS headers, the same as the denied origin.

If the request has no `Origin` header, it reaches the assembly:

```
HTTP/2 200

{"cors":"handled by the API-level policy"}
```

## 5. Example 4: CountLimit

`CountLimit` is two resources. A `CountLimitDef` holds the number, and the policy references it:

```yaml
kind: CountLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic-limit-def
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 2
  autoDecrement: false
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        dynamicValue: $queryParameter('request', 'client')
```

```yaml
kind: CountLimit
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic-count-limit
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  limits:
    - limitDef:
        name: calls-per-window
        definition:
          $ref: nanogw-policy-samples:nano-traffic-limit-def:1.0.0
        operation: increment
```

A `Set` policy follows it. The body it builds says `count limit exceeded`, which is wrong, as the results below show.

```bash
curl -i -H "X-IBM-Client-Id: <client-id>" -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<gateway-host>/1.0.0/nano-traffic/limit/count?client=test1"
```

Three calls on the same `client` value, then one on a different value:

| `client` | Call | Status |
|---|---|---|
| `test1` | 1 | 200 |
| `test1` | 2 | 200 |
| `test1` | 3 | 429 |
| `test2` | 1 | 200 |

Calls 1 and 2:

```
HTTP/2 200

{"error":"count limit exceeded","limit":"calls-per-window","allowed":2}
```

Call 3:

```
HTTP/2 429

Too Many Requests
```

The JSON that says `count limit exceeded` came back on the calls that succeeded. The `Set` policy only runs when `CountLimit` lets the call through, so the wording in my sample is wrong. The refusal is the gateway's plain text `Too Many Requests`, with no `Content-Type` and no `Retry-After`. Treat the body of a `Set` after a limit as the success response.

`dynamicValue` selects the bucket. `test2` had its own two calls. A request with no `client` parameter returned `500 Internal Server Error`, because the expression produced nothing.

## 6. Example 5: Cache

A `Cache` policy wraps a list of actions. On a miss it runs them and stores the named outputs. On a hit it skips them and restores the outputs:

```yaml
kind: Cache
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic-cache
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  inputs:
    - custom:
        expression: "$relativeUrl('request')"
  outputs:
    - messageBody:
        name: response
  expire:
    static:
      seconds: 60
  execute:
    - $ref: nanogw-policy-samples:nano-traffic-set-cache-response:1.0.0
```

The wrapped `Set` builds a body from the URL and a request header:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic-set-cache-response
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  valueType: jsonata
  messageBody:
    messageName: response
    value: |
      {
        "cacheKey": $relativeUrl('request'),
        "version": $header('request', 'X-Version')
      }
```

`inputs` and `outputs` are single-key maps: `custom: {expression: ...}` and `messageBody: {name: response}`.

The test is to change an input that is not part of the key and see whether the old answer comes back. First call with `X-Version: v1`, second with `X-Version: v2`, same `key`:

```bash
curl ... -H 'X-Version: v1' "https://<gateway-host>/1.0.0/nano-traffic/cache/read?key=test1"
curl ... -H 'X-Version: v2' "https://<gateway-host>/1.0.0/nano-traffic/cache/read?key=test1"
```

| Call | Header | Response body |
|---|---|---|
| 1 | `v1` | `{"cacheKey":"/cache/read?key=test1","version":"v1"}` |
| 2 | `v2` | `{"cacheKey":"/cache/read?key=test1","version":"v1"}` |

The second caller sent `v2` and got `v1` back. The assembly did not run. A third call with a different `key` and `v2` ran normally and returned `v2`.

The cache key here is the whole relative URL including the query string. The same `key` with an extra `&x=1` is a different entry, and ran the assembly again.

I also checked the expiry. A call with `v1`, another with `v2` after 20 seconds, and one with `v3` after about 65 seconds:

| Elapsed | Header | `version` returned |
|---|---|---|
| 0s | `v1` | `v1` |
| ~20s | `v2` | `v1` |
| ~65s | `v3` | `v3` |

That matches `static: {seconds: 60}`.

`expire` takes one of four forms. I used `static`.

I cached `messageBody` only.

Anything stateful in the cached actions happens once per entry. A counter or an audit event inside `execute` is skipped on every hit.

## 7. Example 6: SQLInjectionFilter

The filter looks at the request before the rest of the assembly and refuses what looks like SQL:

```yaml
kind: SQLInjectionFilter
apiVersion: api.ibm.com/v1
metadata:
  name: nano-traffic-sqli
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  filterOn: uri
  injectionRules:
    predefined:
      - likeMatch
      - escapeSequence
      - keywordInjection
      - metacharacters
      - oracleBufferOverflow
      - simpleMetacharacters
    custom: []
  message: request
```

A `Set` policy then returns the `name` parameter so I can see what survived. I asked for six rule families.

Seven payloads, sent through the same call:

```bash
curl ... "https://<gateway-host>/1.0.0/nano-traffic/security/sqli?name=<payload>"
```

| `name` as sent | Status | Body |
|---|---|---|
| `ada` | 200 | `{"filter":"passed","query":"ada"}` |
| `ada%27+OR+1%3D1--` | 500 | `Internal Server Error` |
| `ada%27%20OR%201%3D1--` | 200 | `{"filter":"passed","query":"ada%27%20OR%201%3D1--"}` |
| `x%27%3B+DROP+TABLE+users--` | 500 | `Internal Server Error` |
| `x%27%3BDROP%20TABLE%20users--` | 500 | `Internal Server Error` |
| `1+UNION+SELECT+password+FROM+users` | 200 | passed |
| `1%20UNION%20SELECT%20password%20FROM%20users` | 200 | passed |

What I saw:

* A block is a `500`, not a `400`. It lands in your server-error dashboards, and the body is the generic `Internal Server Error`.
* The same payload written with `+` for the spaces was blocked. Written with `%20` it passed. The rule appears to read the URI after `+` becomes a space and before `%20` does. `' OR 1=1--` got past the filter in the `%20` form.
* `UNION SELECT` passed in both forms. The six families caught payloads that contain a quote. A payload with no quote is not caught by this set.
* The filter only reads the URI. A header carrying `' OR 1=1--` went through and the call returned `200`. I sent that header on a clean `name`.

I would treat this policy as one layer. Validate parameters against the schema in the OpenAPI definition, and use parameterised queries in whatever sits behind the gateway.

## Summary

| Policy | What I saw |
|---|---|
| `CORS` | A listed origin got a `204` with the allow headers. A denied origin, or a listed origin asking for an unlisted method, got `200 OK` and no CORS headers. An origin with no rule was allowed anything it asked for. |
| `CountLimit` | The third call on a key returned `429` with the plain text `Too Many Requests`. Keys are independent. A missing key returned `500`. |
| `Cache` | The second caller got the first caller's body. The key is the full relative URL. The entry expired inside 65 seconds. |
| `SQLInjectionFilter` | Quoted payloads were blocked with `500`. The `%20` form of the same payload passed, and so did `UNION SELECT` with no quote. |

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-traffic*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

* I ran these against one real gateway on a lab cluster, with TLS verified against the cluster's CA. Every response is from a live call. Hostnames, credentials and the upstream details are placeholders.
* The CORS results come from a single gateway version. The no-rule behaviour contradicts what I wrote down earlier and I found nothing in the product reference to explain it. Check it on your own gateway before relying on either.
* The SQL filter result is a test of six rule families and a handful of payloads. It is not a security assessment.
