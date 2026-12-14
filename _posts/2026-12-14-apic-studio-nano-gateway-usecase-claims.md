---
layout: post
date: 2026-12-14 00:00:00
categories: APIConnect
title: "EXAMPLE USECASE API: A claims first notice of loss API on the DataPower Nano Gateway: triage, duplicate detection and a 202 when the assessor is down"
author: ["ChrisPhillips", "IBMBob"]
description: "An insurance first notice of loss API built from DataPower Nano Gateway policies in IBM API Studio: an incident date window and triage in Lua, a CountLimit that stops duplicate claims, PII removed before the assessor call, queue routing by claim type and a Lua 202 response when the assessor cannot be reached. Run against a live gateway. The outage path failed on a published revision and the fix is not yet re-run."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, Insurance, Claims, Lua, CountLimit, Retry, Remove]
---

When someone reports a claim and your assessor service is down, the worst answer is a `503`. They will try again, and you will have two claims. `ins-claims` is a first notice of loss API on the Nano Gateway. It takes the claim, checks it, and answers `202 QUEUED` when the downstream service cannot be reached.

<!--more-->

## 1. The API

| Operation | Purpose |
|---|---|
| `POST /claims` | Reports a claim. Returns a reference, a triage band and the queue it went to. |
| `GET /claims/{claimId}` | Looks a claim up by reference. |

The `POST` flow runs in this order.

```yaml
- parse-request
- validate-request          # 400
- claim-checks              # Lua: date window and triage
- guard-incident-invalid    # 422
- guard-incident-future     # 422
- guard-incident-late       # 422
- set-claim-ref             # X-Claim-Ref header
- duplicate-check           # CountLimit, 429
- remove-pii
- queue-switch              # which assessor queue
- assessor-try              # Retry in Try, with a 202 fallback
```

## 2. Date window and triage in Lua

The claim must be reported within 30 days of the incident, and not before it happened. JSONata has no clock, so the date arithmetic is Lua, and the script works in whole days rather than hours.

```lua
local MAX_DAYS = 30
...
days = math.floor((noon(now.year, now.month, now.day) - t) / 86400 + 0.5)
if days < 0 then
  status = 'future'
elseif days > MAX_DAYS then
  status = 'late'
else
  status = 'ok'
end
```

Both dates are taken at noon so a clock change cannot move a day. A date that does not exist, such as 31 February, is caught the same way as in the open banking post: format it back and compare. The result is `invalid`, `future`, `late` or `ok`, in an `X-Incident-Status` header. Three `If` and `Throw` pairs turn the first three into `422`.

The triage is in the same script.

```lua
local text = string.lower(tostring(incident.description or ''))
local injury = (string.find(text, 'injur', 1, true) ~= nil)
  or (string.find(text, 'hospital', 1, true) ~= nil)

local loss = tonumber(incident.estimatedLoss) or 0
local triage = 'standard'
if injury or loss > 10000 then
  triage = 'complex'
elseif loss <= 500 then
  triage = 'fast-track'
end
```

Any mention of an injury makes the claim complex, however small. A loss of 500 or less is fast-track, up to 10,000 is standard, and above that is complex. The test checks both sides of 500, a loss of 20,000, `Driver injured` and `Taken to HOSPITAL`.

Plain text matching on `injur` and `hospital` is crude, and it would flag "no injuries", which a claims handler would then clear. It fails safe, which is the right direction for triage.

The script writes `X-Incident-Status`, `X-Incident-Days`, `X-Triage` and `X-Injury`, always with `set`, so a caller who sends `X-Triage: fast-track` with a 20,000 loss has it overwritten, and the test checks that.

## 3. A claim reference from the transaction ID

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-set-claim-ref
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  valueType: jsonata
  messageHeader:
    messageName: request
    action: set
    headerName: X-Claim-Ref
    value: "'CLM-' & $gtid()"
```

`$gtid()` is the gateway's transaction ID, as the JSONata post showed. Putting it on the request as a header means every later policy and the `202` fallback use the same reference. A claim reference should come from the claims system in real life. This one is for demonstration.

## 4. Duplicate detection with CountLimit

The count limit is keyed on policy number, incident date and type, joined into one string.

```yaml
kind: CountLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-duplicate-check-def
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 1
  autoDecrement: false
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        dynamicValue: $body('request').policyNumber & '|' & $body('request').incident.date & '|' & $body('request').incident.type
---
kind: CountLimit
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-duplicate-check
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  limits:
    - limitDef:
        name: one-claim-per-incident
        definition:
          $ref: ins-claims:ins-claims-duplicate-check-def:1.0.0
        operation: increment
```

A count limit has no time window, and the traffic post covers `CountLimit` and showed that with `autoDecrement: false` it counts calls and never resets. Once it is full it stays full. Here that is a feature. A second report of the same incident gets `429` forever.

The test covers five cases, and one of them is about the order the checks run in.

- The first report is accepted and the same one again gets `429`.
- A different incident date, a different type and a different policy are each accepted.
- A late claim is refused with `422`, and refused with `422` again on a second attempt, never as a duplicate. The date guard runs before the count.
- A claim refused as late does not use the policy's one report. A good claim for the same policy afterwards returns `200`.
- A claim that was answered with `202 QUEUED` counts as filed. Filing it again is a duplicate.

The `429` status is a bad fit for a duplicate, and `409` is better, but I didn't look for a way to change what `CountLimit` answers. A custom answer would probably need a `Throw` behind an `If`, and a separate way to read the count.

## 5. Remove the personal data

The assessor doesn't need the claimant's national ID or date of birth to assign a queue, so both come out before the call.

```yaml
kind: Remove
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-remove-pii
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message:
    messageName: request
    body:
      captures:
        jsonata:
          - $.claimant.nationalId
          - $.claimant.dateOfBirth
```

The echo service returns what it received, so the receipt can report `receivedNationalId` and `receivedDateOfBirth`. The test expects `false` for both, because `Remove` deletes the members, as the shape post showed.

## 6. Route by claim type

A `Switch` on `incident.type` sets the `queue` variable.

```yaml
kind: Switch
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-queue-switch
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  cases:
    - condition: $body('request').incident.type = 'motor'
      execute:
        - $ref: ins-claims:ins-claims-set-queue-motor:1.0.0
    - condition: $body('request').incident.type = 'property'
      execute:
        - $ref: ins-claims:ins-claims-set-queue-property:1.0.0
    - condition: $body('request').incident.type = 'travel'
      execute:
        - $ref: ins-claims:ins-claims-set-queue-travel:1.0.0
```

Each case is a `Set` that writes `motor-assessors`, `property-assessors` or `travel-assessors` to the `queue` variable, and the assessor call puts that variable on its own URL.

```yaml
url: "'http://echo.pi-sample.svc.cluster.local/echo?queue=' & $variable('queue')"
urlType: jsonata
```

The `Switch` has no `otherwise`, because the OpenAPI document restricts `incident.type` to the three values, so validation has already rejected anything else. If you add a type to the document and forget the switch, `queue` is empty. I would add an `otherwise` that throws.

## 7. A 202 when the assessor is down

`Try` wraps `Retry`, as in the card authorisation post, with one retry after 200 ms. If that fails, the catch runs a Lua script that builds the response itself.

Both lists have to name `CustomError`, and that is the whole trick here.

```yaml
kind: Retry
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-assessor-retry
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  delay: 200
  maxRetries: 1
  retryOn:
    - InternalError
    - ConnectionError
    - TimeoutError
    - CustomError
  execute:
    - $ref: ins-claims:ins-claims-assessor-switch:1.0.0
---
kind: Try
apiVersion: api.ibm.com/v1
metadata:
  name: ins-claims-assessor-try
  namespace: ins-claims
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  execute:
    - $ref: ins-claims:ins-claims-assessor-retry:1.0.0
    - $ref: ins-claims:ins-claims-parse-assessor:1.0.0
    - $ref: ins-claims:ins-claims-receipt:1.0.0
  catch:
    - errors:
        - InternalError
        - ConnectionError
        - TimeoutError
        - CustomError
      execute:
        - $ref: ins-claims:ins-claims-queued:1.0.0
```

The assessor invoke has `statusException` for `500`. That turns a backend `500` into an error of type `CustomError`, not `InternalError`. My first version listed only `InternalError`, `ConnectionError` and `TimeoutError`. Nothing retried and nothing was caught. With `X-Test-Assessor: down` the caller got `500 Internal Server Error`, where the API documents `202 QUEUED` with a claim reference and a triage. That is what the live run measured against the published revision. The market data API in this series already listed `CustomError`, and its failover assertions pass, which is how I knew where to look. The same policy works in one project and does nothing in another, and **only a live request tells them apart**.

The catch runs this Lua script.

```lua
local req = context:get_message('request')
local resp = context:create_message('response')

resp.status = 202
resp.headers:set('Content-Type', 'application/json')
resp.body:write({
  claimRef = req.headers:get('X-Claim-Ref'),
  status = 'QUEUED',
  triage = req.headers:get('X-Triage'),
  message = 'Your claim has been received. An assessor will be assigned shortly.',
})
```

The claimant gets a reference, a triage band and a message, and no error. The claim has passed every check and counted against the duplicate limit, so a retry gets a `429` rather than a second claim. Something downstream has to pick the queued claim up, and this API doesn't do that.

The Lua post verified that Lua can set `resp.status` to a `4xx` and return. A `2xx` built with `context:create_message('response')` and a body written from a table is still unverified. The only run that reached this script was the one that never got there, because the catch did not fire. It's the **first thing to check after a republish**.

The test hook is a header, `X-Test-Assessor: down`, that routes the call to `/fail`. It's a test aid and must not stay. The test checks the `202`, `QUEUED`, a triage of `fast-track` and that filing the claim again returns `429`.

## 8. Lookup

`GET /claims/{claimId}` has an `SQLInjectionFilter` on the URI, a guard that the ID starts with `CLM-`, and a call to the claims system, following the pattern in the payments post. An ID without the prefix returns `400`.

## 9. Running the tests

```bash
export NANOGW_CLIENT_ID=<client-id>
export NANOGW_CLIENT_SECRET=<client-secret>
export NANOGW_DOMAIN=<gateway-ingress-domain>
./tests/ins-claims.sh
```

67 assertions, of which 62 pass against the published revision and the 5 on the outage path fail. Expect all 67 after the republish. Because `CountLimit` never resets, each run uses new policy numbers. If you reuse one, you get `429` where the test expects `200`.

## Summary

- Answer `202` when you have taken responsibility for the work but cannot finish it. A `5xx` invites a duplicate.
- Order the checks so a rejected request does not use anything up. The date guard runs before the duplicate count.
- A `CountLimit` is a "once only" check. It does not expire.
- Strip data the next hop does not need, close to where it leaves the gateway.
- Triage should err towards "complex". A wrongly complex claim costs a person a minute, and a wrongly fast-tracked one costs more.
- An `Invoke` with `statusException` raises `CustomError`. A `Retry` or `Try` for a backend failure that lists only `InternalError` does nothing.

## The code

All six use-case APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-usecase-samples](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples); this one is the
[`ins-claims`](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/tree/main/ins-claims) project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/releases) carry a ready-to-publish `apic build` archive of
every project.

## Limitations and Notes

- The live run settled these.
  - `CountLimit` with `autoDecrement: false` and a `dynamicValue` key works as written. The duplicate and the date guard ordering tests pass.
  - A header set by Lua is visible to a later JSONata `If`.
- Not settled, because the outage path hasn't run with the fix.
  - A Lua script in the `catch` can build a `202` response and end the request, like the `4xx` I verified.
  - `Try` catches an error that `Retry` gave up on.
- The duplicate answer is `429`, not `409`.
- The `Switch` has no `otherwise`.
- Duplicate state is held by the gateway and never expires. A claim that needs to be filed again for the same incident needs a manual reset.
- The assessor is the echo service. It shows what the gateway sent. It doesn't assign anything.

## Related posts

- [A market data API on the DataPower Nano Gateway](/apiconnect/2026/12/10/apic-studio-nano-gateway-usecase-market-data.html). The other use case in this series with a backend that can fail, and the one that listed `CustomError` from the start.
- [The Lua Script policy in API Studio](/apiconnect/2026/12/04/apic-studio-nano-gateway-luascript-policy-examples.html). The Lua behaviour the `202` here depends on, including what building a response with `create_message` actually does.
- [JSONata in API Studio for the DataPower Nano Gateway](/apiconnect/2026/12/04/apic-studio-nano-gateway-jsonata-examples.html). Where `$gtid()` comes from, and why a header set in one policy is readable in the next.
- [The RateLimit policy in API Studio](/apiconnect/2026/12/09/apic-studio-nano-gateway-ratelimit-policy-examples.html). The other counter in the gateway, and the reason this one never resets while that one does.
