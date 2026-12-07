---
layout: post
date: 2026-12-24 00:00:00
categories: APIConnect
title: "A motor insurance quote API on the DataPower Nano Gateway: eligibility, rating in Lua and a plain text policy schedule"
author: ["ChrisPhillips", "IBMBob"]
description: "A motor insurance quote API built from DataPower Nano Gateway policies in IBM API Studio: appetite rules and premium rating in Lua, a quote cache, a load-balanced quote store with a fallback, and a policy schedule rendered by a Handlebars template. Run against a live gateway, with 83 assertions passing."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, Insurance, Lua, Cache, LoadBalancer, Handlebars]
draft: true
sitemap: false
scheduled: 2026-12-24
---

An insurer's quote service has two kinds of rule. Appetite rules decide whether the company will quote at all, and rating rules decide how much. `ins-motorquotes` is a motor quote API on the Nano Gateway that does both, with a plain text policy schedule as a second operation.

<!--more-->

**Contents**

* TOC
{:toc}

## Read this first

I published this API to the `sandbox` catalog of a lab cluster running API Connect 12.1 and ran the live test script against it. The result is 83 assertions passed, 0 failed, 1 skipped. The skip is the 61-second cache expiry wait, which needs `NANOGW_SLOW_TESTS=1`.

Offline, before the live run:

- `apic lint` passes.
- Both Lua scripts have 47 assertions between them, including the premiums in the pricing table below. They pass under Lua 5.5 and LuaJIT.
- The JSONata expressions pass a subset check, and the guards have unit tests (57 assertions for this API).
- `tests/ins-motorquotes.sh` passes a bash syntax check.

The premiums in this post were first computed by running the Lua offline. The live gateway returned the same numbers.

## The API

| Operation | Purpose |
|---|---|
| `POST /quotes/motor` | Returns a premium, or the reason the insurer will not quote. |
| `POST /quotes/motor/schedule` | Renders a policy schedule as plain text. |

The quote flow:

```yaml
- parse-request
- validate-request
- eligibility               # Lua: sets X-Eligibility and X-Driver-Age
- guard-dob-invalid         # 422
- guard-under-age
- guard-over-age
- guard-licence-history
- guard-convictions
- guard-vehicle-value
- guard-vehicle-age
- cache-quote               # rating, quote store, response
```

The order of the guards is the order of the reasons. When several rules fail, the caller sees the first one. The test sends a 17-year-old with nine convictions and expects `not eligible: driver is under 18`.

## Appetite rules in Lua

The rules need today's date, which JSONata cannot read, so one script works out the driver's age and returns one result:

```lua
local MIN_AGE, MAX_AGE = 18, 85
local MAX_CONVICTIONS = 3
local MAX_VEHICLE_VALUE = 100000
local MAX_VEHICLE_AGE = 25

local result = 'ok'
if age < 0 then
  result = 'dob-invalid'
elseif age < MIN_AGE then
  result = 'under-age'
elseif age > MAX_AGE then
  result = 'over-age'
elseif num(driver.licenceYears) > age - 17 then
  result = 'licence-history'
elseif num(driver.convictions) > MAX_CONVICTIONS then
  result = 'convictions'
elseif num(vehicle.value) > MAX_VEHICLE_VALUE then
  result = 'vehicle-value'
elseif num(vehicle.year) > 0 and now.year - num(vehicle.year) > MAX_VEHICLE_AGE then
  result = 'vehicle-age'
end

req.headers:set('X-Eligibility', result)
req.headers:set('X-Driver-Age', string.format('%d', age))
```

Seven reasons. Each has an `If` that reads `X-Eligibility` and a `Throw` that returns `422` with a sentence:

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: ins-motorquotes-guard-under-age
  namespace: ins-motorquotes
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $header('request', 'X-Eligibility') = 'under-age'
  execute:
    - $ref: ins-motorquotes:ins-motorquotes-guard-under-age-throw:1.0.0
---
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: ins-motorquotes-guard-under-age-throw
  namespace: ins-motorquotes
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: "not eligible: driver is under 18"
      messageType: plain
      status: 422
```

A date of birth that does not exist, such as 31 February, is caught by a round trip through `os.time` and `os.date`, the same trick as in the open banking post.

The licence rule is an example of a rule the schema cannot express. A licence held for more years than the driver has been 17 is nonsense. The test checks the boundary: age 30 with a licence of 14 years is refused, and 13 years is accepted.

Every boundary has a test on both sides: 17 and 18, 85 and 86, three and four convictions, a vehicle worth 100,000 and 100,001, a vehicle 25 and 26 years old.

The script always sets `X-Eligibility`, so a caller who sends their own header gets it overwritten. The test sends a forged `X-Eligibility: ok` with an under-age driver and expects `422`.

## Rating in a second script

Rating is arithmetic: a base premium for the cover, a loading on the vehicle value, a risk factor from the driver, and a discount for the voluntary excess.

```lua
local BASE = { comprehensive = 420, tpft = 310, tpo = 240 }
local LOADING = { comprehensive = 0.008, tpft = 0.005, tpo = 0 }
local DISCOUNT = { [0] = 0, [100] = 3, [250] = 6, [500] = 10 }

-- factor is a whole-number percentage so the sums stay exact
if age < 21 then factor = 220
elseif age < 25 then factor = 180
elseif age < 30 then factor = 130
elseif age <= 65 then factor = 100
else factor = 125 end
factor = factor + 20 * num(driver.convictions) + 12 * num(driver.claimsLast5Years)
if num(driver.licenceYears) < 2 then factor = factor + 30 end

local subtotal = BASE[cover] + num(vehicle.value) * LOADING[cover]
local discount = DISCOUNT[num(body.voluntaryExcess)] or 0
local annual = subtotal * factor / 100 * (100 - discount) / 100
```

The monthly figure is the annual premium plus a 10% finance charge, in twelve parts. A premium over 2,500 a year gets the status `REFERRED` instead of `QUOTED`, which would send it to an underwriter.

The reference quote: a 35-year-old, comprehensive, a vehicle worth 10,000 and a 250 excess.

- Base 420 plus 80 for the vehicle gives 500.
- Factor 100%, discount 6%, so 500 × 0.94 = 470.00 a year.
- Monthly: 470 × 1.1 / 12 = 43.08.

The test script asserts a table of these. The offline run and the live gateway agree on every value:

| Change from the reference quote | Annual premium |
|---|---|
| Age 22, licence 5 years | 846.00 |
| Age 27 | 611.00 |
| Age 70 | 587.50 |
| One conviction | 564.00 |
| Two claims | 582.80 |
| Licence under two years | 611.00 |
| Third party, fire and theft | 338.40 |
| Third party only | 225.60 |
| No excess | 500.00 |
| 100 excess | 485.00 |
| 500 excess | 450.00 |

The factor is a whole-number percentage, which keeps the arithmetic simple. Lua numbers are doubles. The live gateway rounds the same way as the offline run, including `582.8` and the referred quote below.

A risky case is in the test as well: age 19, a licence of one year, two convictions, two claims and a vehicle worth 80,000. It prices at `3128.7`, over 2,500, so the status is `REFERRED` and not `QUOTED`.

The rating script also writes the cover to a header, `X-Cover`. That is not decoration. The `LoadBalancer` further down consumes the request body, so by the time the response is built `$body('request').cover` is null. JSONata leaves a null member out, so the response simply has no `cover` field. There is no error and no warning, and it looks like a schema problem. The response reads `$header('request', 'X-Cover')` instead, and the live run confirms `cover` comes back as `comprehensive`. Anything you need after a body-consuming policy has to be copied out before it.

## Cache the quote for a minute

Quoting the same risk twice in a minute should give the same answer and the same quote ID. The cache key is every field that affects the price, plus the client:

```yaml
kind: Cache
apiVersion: api.ibm.com/v1
metadata:
  name: ins-motorquotes-cache-quote
  namespace: ins-motorquotes
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  inputs:
    - custom:
        expression: $telemetry('client_id') & '|' & $body('request').driver.dateOfBirth & '|' & $string($body('request').driver.licenceYears) & '|' & $string($body('request').driver.convictions) & '|' & $string($body('request').driver.claimsLast5Years) & '|' & $body('request').vehicle.registration & '|' & $string($body('request').vehicle.year) & '|' & $string($body('request').vehicle.value) & '|' & $body('request').cover & '|' & $string($body('request').voluntaryExcess)
  outputs:
    - messageBody:
        name: response
  expire:
    static:
      seconds: 60
  execute:
    - $ref: ins-motorquotes:ins-motorquotes-rating:1.0.0
    - $ref: ins-motorquotes:ins-motorquotes-store-try:1.0.0
    - $ref: ins-motorquotes:ins-motorquotes-quote-response:1.0.0
```

The eligibility checks sit outside the cache, so an ineligible risk is refused on every call. The test sends the same request twice and expects the same `quoteId`. It sends the same request with a 500 excess and expects a new one. It sends a new vehicle registration and expects a new one.

## A quote store behind a load balancer

After pricing, the quote is "stored". In this sample that means a call to one of two echo instances, behind a `LoadBalancer`, to prove the pool is used and the instance is recorded:

```yaml
kind: LoadBalancer
apiVersion: api.ibm.com/v1
metadata:
  name: ins-motorquotes-store-lb
  namespace: ins-motorquotes
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  output: core
  roundRobinHttp:
    verb: GET
    endpoints:
        - endpoint:
            url: http://echo.pi-sample.svc.cluster.local/instance
            urlType: plain
            version: HTTP/1.1
            timeout: 10
            persistentConnections: true
          suspendTimeout: 60
        - endpoint:
            url: http://echo2.pi-sample.svc.cluster.local/instance
            urlType: plain
            version: HTTP/1.1
            timeout: 10
            persistentConnections: true
          suspendTimeout: 60
```

A `Set` records `storedBy` from the answer's `instance`. The test makes six quotes with different vehicles and expects at least two different values of `storedBy`. The live run passes, so `output: core` works on a `LoadBalancer` and the body can be parsed after it.

The store is wrapped in `Try`. If it fails, the quote is still returned:

```yaml
kind: Try
apiVersion: api.ibm.com/v1
metadata:
  name: ins-motorquotes-store-try
  namespace: ins-motorquotes
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  execute:
    - $ref: ins-motorquotes:ins-motorquotes-store-switch:1.0.0
    - $ref: ins-motorquotes:ins-motorquotes-parse-store:1.0.0
    - $ref: ins-motorquotes:ins-motorquotes-set-stored-by:1.0.0
  catch:
    - errors:
        - InternalError
        - ConnectionError
        - TimeoutError
        - CustomError
      execute:
        - $ref: ins-motorquotes:ins-motorquotes-set-stored-none:1.0.0
```

The catch sets `storedBy` to `unavailable`. The premium and everything else are unaffected. A quote that cannot be recorded can be recomputed later, so I would rather answer the customer. For a bound policy you would not make that choice.

`CustomError` is in the list on purpose. An `Invoke` with `statusException` for `500` turns a backend `500` into a `CustomError`, not an `InternalError`. A catch that lists only `InternalError`, `ConnectionError` and `TimeoutError` never fires, and the caller gets a `500`. The same applies to `retryOn` in a `Retry`. Name `CustomError` in both whenever the failure you are handling is a backend status.

To test the failure there is a hook: `X-Test-Store: down` makes a `Switch` call `/fail` instead of the pool. It is a test aid. Anyone who sends the header can force the fallback, and it should not exist in anything real. The test expects `200`, `storedBy` of `unavailable` and a premium of 470, and it passes on the live gateway.

## The policy schedule: Handlebars

The second operation takes a JSON body and returns a plain text document:

```
POLICY SCHEDULE
Quote: Q-1
Policyholder: Ada Lovelace
Vehicle: AB12CDE
Cover: comprehensive
Annual premium: GBP 470
Starts: 2027-01-01
```

`ValidateAPISpecification` checks the body first. A missing holder or a premium that is not a number returns `400`. Then a `HandlebarsTemplate` writes the response body. The template uses three braces:

{% raw %}
```yaml
kind: HandlebarsTemplate
apiVersion: api.ibm.com/v1
metadata:
  name: ins-motorquotes-schedule-template
  namespace: ins-motorquotes
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input:
    - message: request
  template: "POLICY SCHEDULE\nQuote: {{{message.body.quoteId}}}\nPolicyholder: {{{message.body.holder.name}}}\nVehicle: {{{message.body.vehicle.registration}}}\nCover: {{{message.body.cover}}}\nAnnual premium: GBP {{{message.body.annualPremium}}}\nStarts: {{{message.body.startDate}}}\n"
  destination:
    messageBody:
      message: response
```
{% endraw %}

Three braces switch off HTML escaping. A plain text document should show `O'Brien & Sons <Ltd>` as typed, not `O&#x27;Brien &amp; Sons &lt;Ltd&gt;`. The test sends that name and expects it back unchanged, and it does on the live gateway. See the Handlebars post for how the policy works.

A `Set` then writes `Content-Type: text/plain; charset=utf-8` on the response. The test checks the header.

One trap is in the OpenAPI document, not the policies. It is tempting to describe the `text/plain` response with `schema: {type: string}`. Don't. The runtime refuses a non-JSON response schema (`Improper type found for Non-JSON schema`), and then every operation of the API answers `503`. `apic lint` and `apic build` both accept it, so nothing warns you before the publish. Document the response with an `example` and no schema, as this project does.

## Running the tests

```bash
export NANOGW_CLIENT_ID=<client-id>
export NANOGW_CLIENT_SECRET=<client-secret>
export NANOGW_DOMAIN=<gateway-ingress-domain>
./tests/ins-motorquotes.sh
```

83 assertions covering access, the happy path, the pricing table, every appetite boundary, the cache, the load balancer, the outage, validation and the schedule. Set `NANOGW_SLOW_TESTS=1` to include the 61-second wait that proves the cache expires. I did not run that one.

## Summary

- Appetite rules and rating rules are different jobs. Do the appetite rules first, outside the cache, in an order you can explain to a customer.
- Express a rule the schema cannot hold, such as a licence history longer than the driver's age, as Lua that writes a header and a guard that reads it.
- Put every field that changes the price in the cache key.
- Use `Try` where losing a side effect is better than losing the answer.
- An `Invoke` with `statusException` raises `CustomError`. List it in every `Try` catch and `Retry` `retryOn` that handles a backend failure.
- A policy that consumes the request body, such as a `LoadBalancer`, takes the body away from later policies. Copy what you need to a header first.
- Use triple braces in a Handlebars template for plain text.
- Do not put a schema on a non-JSON response.

## The code

All six use-case APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-usecase-samples](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples); this one is the
[`ins-motorquotes`](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/tree/main/ins-motorquotes) project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/releases) carry a ready-to-publish `apic build` archive of
every project.

## Limitations and Notes

- The live run settled everything I had only assumed in the first draft:
  - A Lua-set request header is visible to a later JSONata `If`, and to a second Lua script. The rating script reads `X-Driver-Age` that the first script set.
  - `LoadBalancer` accepts `output: core` and the body can be parsed after it.
  - `Handlebars` triple braces switch off HTML escaping.
  - `Try` catches a failed invoke inside it, and the `Set` in the catch runs, as long as the catch lists `CustomError`.
  - `$telemetry('client_id')` works in a `Cache` key.
- The 60-second cache expiry is not measured. That test is skipped unless `NANOGW_SLOW_TESTS=1` is set.
- The rating tables are invented for the demonstration. They are not an actuarial model.
- The cache is per gateway and the key has to match exactly. A change in a field that does not affect price still needs to be in the key if it can change the response.
- The date and clock are the gateway's. A quote near midnight could be priced for the wrong age.
- The "quote store" is a call to a service that returns an instance name. It does not store anything.
