---
layout: post
date: 2026-12-23 00:00:00
categories: APIConnect
title: "A PSD2-style open banking API on the DataPower Nano Gateway: consent, scopes, scanner blocking and page size limits"
author: ["ChrisPhillips", "IBMBob"]
description: "An open banking account information API built from DataPower Nano Gateway policies in IBM API Studio: strict CORS, Block rules, consent and scope guards, a Lua consent expiry check, query validation, a page size clamp and a conditional rate limit. Run against a live gateway, with 78 assertions passing."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, Banking, OpenBanking, PSD2, CORS, Block, ValidateAPISpecification]
draft: true
sitemap: false
scheduled: 2026-12-23
---

In open banking the account system knows nothing about consent. A third-party provider asks for a balance, and something has to check the customer agreed. `bank-openbanking` is a PSD2-style account information API where the Nano Gateway is that something.

<!--more-->

**Contents**

* TOC
{:toc}

## Read this first

I published this API to the `sandbox` catalog of a lab cluster running API Connect 12.1 and ran the live test script against it. The result is 78 assertions passed, 0 failed, 1 skipped. The skip is the 11-second cache expiry wait, which needs `NANOGW_SLOW_TESTS=1`.

The first live run passed 51 and failed 27. All 27 had one cause, in the test script and not the API. It is the bearer token rule in the section on forwarding the token.

Offline, before the live run:

- `apic lint` passes.
- The Lua consent check has 15 assertions. They pass under Lua 5.5 and LuaJIT.
- Every JSONata expression passes a subset check for what the gateway supports, and the guard expressions have unit tests (46 assertions for this API).
- `tests/bank-openbanking.sh` passes a bash syntax check.

## The API

| Operation | Purpose |
|---|---|
| `POST /consents` | A provider asks to read an account. Returns a consent ID. |
| `GET /accounts/{accountId}/balances` | Reads balances. Needs a consent that covers `balances`. |
| `GET /accounts/{accountId}/transactions` | Reads transactions between two dates. Needs a consent that covers `transactions`. |

The provider sends the consent ID in `X-Consent-Id` and the scopes it was granted in `X-Consent-Scope`, for example `accounts,balances`. In a real deployment the gateway would look those up. Here they are headers, which is enough to show where the checks go. The limit of that shortcut is in the notes.

## CORS: one origin, everything else denied

```yaml
kind: CORS
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-cors
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  rules:
    - action: allow
      originList:
        - https://tpp.example.test
      allowMethods: [GET, POST, OPTIONS]
      allowHeaders: [Authorization, Content-Type, X-Request-Id, X-Consent-Id, X-Consent-Scope]
      exposeHeaders:
        predefined: true
        backend: true
      allowCredentials: false
    - action: deny
      originList:
        - '*'
```

CORS is a browser control. It does nothing to `curl`. It still matters here, because a provider's web app is the likely client, and a wide-open origin lets any page in the customer's browser call the API.

The test sends a preflight `OPTIONS` from the allowed origin and expects `Access-Control-Allow-Origin` to match it. It sends one from `https://other.example.test` and expects no `Access-Control-Allow-Origin` header. Both pass on the live gateway, so the catch-all `deny` rule does what I read the documentation to say.

## Block: scanners and debug flags

`Block` rejects a request on an exact match, and the answer is a bare `403`, as the traffic post showed. Two policies:

```yaml
kind: Block
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-block-scanners
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  header:
    denyList:
      - name: User-Agent
        value: sqlmap/1.7.2
      - name: User-Agent
        value: Nikto/2.1.6
---
kind: Block
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-block-debug
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  queryParam:
    denyList:
      - name: debug
        value: 'true'
      - name: admin
```

The second has two entries of different kinds. `debug` with the value `true` is blocked. `admin` has no value, so it is a query flag. The product documentation says `queryParam` supports flags, that is keys without values. The live test confirms it: `?admin` returns `403`, `?debug=true` returns `403` and `?debug=false` returns `200`.

I wanted a regular expression for the user agents, so one rule would cover `sqlmap/*`. The version of `apic lint` I used rejects `valueType: regex` on `Block`, so these are exact matches. A scanner that changes its version string walks through. This only stops lazy tools. The test script checks that `debug=false` is not blocked, so the value match is exact.

After the `Block` policies comes an `SQLInjectionFilter` on the URI. As in the traffic post, that filter blocked with a `500` and missed `%20`-encoded payloads, so the test accepts `400`, `403` or `500`.

## Consent and scope guards

Three `If` and `Throw` pairs:

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-guard-consent-id
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $not($exists($header('request', 'X-Consent-Id')))
  execute:
    - $ref: bank-openbanking:bank-openbanking-guard-consent-id-throw:1.0.0
---
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-guard-consent-id-throw
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: no consent supplied
      messageType: plain
      status: 403
---
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-guard-scope-present
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $not($exists($header('request', 'X-Consent-Scope')))
  execute:
    - $ref: bank-openbanking:bank-openbanking-guard-scope-present-throw:1.0.0
---
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-guard-scope-present-throw
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: consent scope is missing
      messageType: plain
      status: 403
---
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-guard-scope-balances
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $not($contains($header('request', 'X-Consent-Scope'), 'balances'))
  execute:
    - $ref: bank-openbanking:bank-openbanking-guard-scope-balances-throw:1.0.0
---
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-guard-scope-balances-throw
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: consent does not cover balances
      messageType: plain
      status: 403
```

Order matters. `$contains` on a missing header gives no result, and an `If` cannot evaluate that, so the presence check runs first. I saw that behaviour in the earlier JSONata work, not in this project. The transactions route has the same pair with `transactions`. The test calls balances with a scope of `transactions` and expects the `403` and the message.

## Forward the bearer token

The bearer token is checked for presence and forwarded to the account system with `SetAuthorization`, as in the payments post.

`jwt: useIncoming` forwards only a token it can decode: three dot-separated base64url segments, with a header and payload that are JSON. A placeholder such as `Bearer test.jwt.token` is refused with a bare `400` before any other policy runs. The gateway does not check the signature or the expiry. It forwards them. My first test script used the placeholder, and every call that carried a bearer token failed. The script now sends a decodable token, and the payments post has the table of shapes it refuses.

## Transform: normalise the request ID

A `Transform` upper-cases `X-Request-Id`, so logs and the backend see one form:

```yaml
kind: Transform
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-upper-request-id
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  messageHeader:
    messageName: request
    jsonataTransforms:
    - headerNames:
        - X-Request-Id
      transform: $uppercase($header('request', 'X-Request-Id'))
```

The response echoes the ID, and the test expects `req-abc` to come back as `REQ-ABC`.

## A rate limit that only applies to some calls

PSD2 limits how often a provider may read an account without the customer present, to four times a day. A customer-present call carries the customer's IP address in `PSU-IP-Address`. So the limit applies only when that header is missing:

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-if-unattended
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $not($exists($header('request', 'PSU-IP-Address')))
  execute:
    - $ref: bank-openbanking:bank-openbanking-unattended-limit:1.0.0
---
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-unattended-limit-def
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 4
  intervalLen: 1
  intervalUnit: day
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        dynamicValue: $pathParameter('accountId')
```

The counter is per account. The test makes four unattended calls expecting `200`, then a fifth expecting `429`, then a call with `PSU-IP-Address` expecting `200`.

A caller can send any value in `PSU-IP-Address`, including a made-up one, and skip the limit. In production that header needs to be tied to something the gateway can trust. As written, it demonstrates a conditional limit and nothing more.

## Cache the balance for ten seconds

```yaml
kind: Cache
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-cache-balances
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  inputs:
    - custom:
        expression: $telemetry('client_id') & '|' & $pathParameter('accountId')
  outputs:
    - messageBody:
        name: response
  expire:
    static:
      seconds: 10
  execute:
    - $ref: bank-openbanking:bank-openbanking-forward-bearer:1.0.0
    - $ref: bank-openbanking:bank-openbanking-invoke-balances:1.0.0
    - $ref: bank-openbanking:bank-openbanking-parse-balances:1.0.0
    - $ref: bank-openbanking:bank-openbanking-balances-response:1.0.0
```

The key is the client and the account. The unattended limit sits outside the cache, so a cache hit still counts against the daily four. That is the right way round, because the limit counts how often a provider asks, whatever the backend sees.

The cached body includes the first caller's `requestId`. The test reads the account twice with different request IDs and expects the second answer to carry the first ID. It uses a different account and expects its own ID. That is a deliberate oddity to show what a cache hit means. The cache key is the client and account, not the consent. The guards run before the cache, so a call that fails a check never gets a cached answer. Two consents for the same client and account would share an entry, which is fine for a ten second window.

## Transactions: validate the query, then clamp the page size

The OpenAPI document says `fromDate` is required and both dates match `YYYY-MM-DD`, and `limit` is an integer from 1 to 1000. `ValidateAPISpecification` checks the query string against that:

```yaml
kind: ValidateAPISpecification
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-validate-query
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  validate:
    request:
      query: true
```

Bad dates, `limit=abc`, `limit=0` and `limit=5000` all return `400`. The live run shows that `query: true` enforces `pattern`, `minimum` and `maximum` on parameters.

This route runs the validation first, ahead of the bearer check. A call with no `fromDate` and no bearer token returns `400`, not `401`. The test asserts that order.

Then a date order guard. JSONata compares strings, and `YYYY-MM-DD` sorts correctly:

```yaml
condition: $exists($queryParameter('request', 'toDate')) and $queryParameter('request', 'toDate') < $queryParameter('request', 'fromDate')
```

The test sends a `toDate` 60 days before the `fromDate` and expects `400` with `toDate must not be before fromDate`.

Next a `Switch` sets the page size. The provider may ask for up to 1000. The account system only gets up to 100, and the default is 25:

```yaml
kind: Switch
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-switch-limit
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  cases:
    - condition: $exists($queryParameter('request', 'limit'))
      execute:
        - $ref: bank-openbanking:bank-openbanking-set-limit-clamped:1.0.0
  otherwise:
    - $ref: bank-openbanking:bank-openbanking-set-limit-default:1.0.0
---
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: bank-openbanking-set-limit-clamped
  namespace: bank-openbanking
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  valueType: jsonata
  variable:
    name: limit
    value: $string($max([$min([$number($queryParameter('request', 'limit')), 100]), 1]))
```

The default policy sets the variable to `'25'`. The invoke builds its URL from the variable. The test checks 7 stays 7, 100 stays 100, 500 becomes 100, 1 stays 1, and no limit gives 25. This matches the clamp pattern from the JSONata post.

## Consents: a Lua expiry check

PSD2 consents must be renewed at least every 90 days. The request carries an `expirationDate`. JSONata has no clock and no date parser, so a Lua script decides:

```lua
local y, m, d = tostring(body.expirationDate or ''):match('^(%d%d%d%d)-(%d%d)-(%d%d)$')
if y then
  y, m, d = tonumber(y), tonumber(m), tonumber(d)
  local t = at_noon(y, m, d)
  -- os.time normalises 2026-02-31 to 3 March; a round trip catches that.
  if os.date('%Y-%m-%d', t) == string.format('%04d-%02d-%02d', y, m, d) then
    ...
    if days < 0 then status = 'past'
    elseif days > MAX_DAYS then status = 'too-far'
    else status = 'ok' end
  end
end
req.headers:set('X-Consent-Expiry-Status', status)
```

Three guards read the status and return `422`: invalid, in the past, more than 90 days away. The round trip catches an impossible date such as 31 February. It compares at noon so a daylight saving change cannot move the day.

The script uses `os.time` and `os.date`, and the Nano Gateway Lua sandbox allows both. The consent tests for 30 days, today, exactly 90 days, 91 days, yesterday and 31 February all pass on the live gateway.

## Running the tests

```bash
export NANOGW_CLIENT_ID=<client-id>
export NANOGW_CLIENT_SECRET=<client-secret>
export NANOGW_DOMAIN=<gateway-ingress-domain>
./tests/bank-openbanking.sh
```

78 assertions across access control, consent expiry, schema, balances, `Block`, SQL injection, the unattended limit, transactions, page size and CORS. Each run uses fresh account IDs, so it can be repeated. `NANOGW_SLOW_TESTS=1` adds the 11-second wait that proves the cache expires. I did not run that one, so the expiry is the only part of the cache that is not measured.

## Summary

- Order the checks: stop known-bad callers first, then validate, then check consent, then spend allowances, then cache.
- A `Cache` key should say who is asking and what for. Put guards before it, so the cache never hides a failed check.
- Use `ValidateAPISpecification` on the query string to push parameter rules into the OpenAPI document.
- Use Lua for dates. JSONata cannot read a clock.
- `Block` is an exact match. Treat it as a filter for lazy tools.
- `SetAuthorization` with `jwt: useIncoming` needs a decodable token. A bare `400` before the assembly runs means it refused the token.

## The code

All six use-case APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-usecase-samples](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples); this one is the
[`bank-openbanking`](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/tree/main/bank-openbanking) project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/releases) carry a ready-to-publish `apic build` archive of
every project.

## Limitations and Notes

- The live run settled everything I had only assumed in the first draft:
  - `ValidateAPISpecification` with `query: true` enforces patterns and numeric ranges.
  - A catch-all `deny` CORS rule stops unlisted origins getting CORS headers.
  - The Lua sandbox allows `os.time` and `os.date`.
  - A header set by Lua is visible to a later JSONata `If`.
  - `$telemetry('client_id')` works in a `Cache` key, and `dynamicValue` works as written in the rate limit definition.
  - A `queryParam` entry in `Block` with no value blocks the flag.
- The cache expiry after ten seconds is not measured. That test is skipped unless `NANOGW_SLOW_TESTS=1` is set.
- The gateway decodes the bearer token and does not verify it.
- The consent is a pair of headers sent by the caller. The gateway trusts them. A real design looks the consent up or validates a signed token.
- The conditional rate limit can be skipped by sending any `PSU-IP-Address`.
- `Block` matches exact values only, so the scanner list is easy to evade.
- The balances are fixed values in a JSONata expression. The echo backend only proves the gateway sent the account ID and the bearer token.
