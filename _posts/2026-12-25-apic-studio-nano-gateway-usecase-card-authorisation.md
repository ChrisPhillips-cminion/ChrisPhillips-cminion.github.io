---
layout: post
date: 2026-12-25 00:00:00
categories: APIConnect
title: "EXAMPLE USECASE API: Card authorisation on the DataPower Nano Gateway: Luhn, risk scoring, a weighted limit and a stand-in fallback"
author: ["ChrisPhillips", "IBMBob"]
description: "I published bank-cardfraud to the Nano Gateway, ran 65 assertions, and 27 of them failed. The build answering the requests was a stale debug revision, and underneath it sat a real defect. An engine 500 arrives as CustomError, which the Retry policy and the Try policy both ignored, so the stand-in was unreachable. The fix is in the source and has not been re-run live."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, Banking, Cards, Fraud, Lua, RateLimit, Retry, Redact]
draft: true
sitemap: false
scheduled: 2026-12-25
---

A card authorisation API has to decline anything that looks like fraud and approve what it can when the authorisation engine is down. `bank-cardfraud` is one `POST /authorisations` operation that does both on the Nano Gateway.

<!--more-->

The decline and the stand-in approval are separate policies in one flow, and the order they run in decides what a request costs.

## 1. What the request carries

One request carries the card, the amount, the channel and the merchant.

```json
{
  "card": { "pan": "<card number>", "expiry": "MM/YY", "cvv": "<cvv>" },
  "amount": 20,
  "currency": "GBP",
  "channel": "pos",
  "merchant": { "id": "M-100", "mcc": "5411", "country": "GB" }
}
```

The policies run in this order, with the status code each one can return.

```yaml
- parse-request
- validate-request          # 400
- card-checks               # Lua: Luhn, expiry, risk score
- guard-pan                 # 422
- guard-expiry-invalid      # 422
- guard-expired             # 422
- guard-risk                # 403 "declined: risk"
- card-allowance            # weighted RateLimit, 429
- remove-cvv
- redact-pan
- engine-try                # Retry inside Try, with a stand-in
```

CORS denies every origin, because this is a server-to-server API and no browser should call it.

## 2. Luhn, expiry and a risk score in one script

One script does the Luhn check, the expiry check and the risk score. JSONata can't loop over digits or read the clock, which is why this part is Lua.

```lua
local pan = tostring(card.pan or ''):gsub('[ %-]', '')
local pan_ok = false
if pan:match('^%d+$') and #pan >= 13 and #pan <= 19 then
  local sum, double = 0, false
  for i = #pan, 1, -1 do
    local d = tonumber(pan:sub(i, i))
    if double then
      d = d * 2
      if d > 9 then d = d - 9 end
    end
    sum = sum + d
    double = not double
  end
  pan_ok = (sum % 10 == 0)
end
```

Spaces and dashes are tolerated, but letters, short numbers and a failed checksum are not. A card is valid until the end of its expiry month, so `MM/YY` is compared by year and month only.

The risk score is a few additions, and it's a demonstration rather than a fraud model. An amount of 500 or more scores 2, and 2000 or more scores 4 instead. A merchant category of 7995, 6051 or 4829 scores 3, which covers gambling, crypto and money transfer. Channel `ecom` scores 1 and a country outside `GB` scores 1. Score 0 to 2 is `low`, 3 to 5 is `medium` and 6 or more is `high`, and the script maps each band to a weight of 1, 3 or 5.

The script writes seven headers and always overwrites them, so a caller can't send their own. `X-Pan-Valid`, `X-Pan-Bin`, `X-Pan-Last4`, `X-Card-Expiry-Status`, `X-Risk-Score`, `X-Risk-Band` and `X-Risk-Weight`. The test script sends `X-Pan-Valid: true` with a bad number and `X-Risk-Band: low` with a high-risk payment, and expects the gateway to ignore both.

The full card number never goes into a header, only the BIN and the last four, which is what a receipt may show. Headers end up in logs and in the backend request, and the number doesn't belong there.

## 3. Guards that throw instead of falling through

Each guard is an `If` and a `Throw`, and most of every Nano Gateway resource is metadata. The risk guard is the shortest one to read.

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-guard-risk
  namespace: bank-cardfraud
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $header('request', 'X-Risk-Band') = 'high'
  execute:
    - $ref: bank-cardfraud:bank-cardfraud-guard-risk-throw:1.0.0
---
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-guard-risk-throw
  namespace: bank-cardfraud
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: "declined: risk"
      messageType: plain
      status: 403
```

The PAN guard is `$not($header('request', 'X-Pan-Valid') = 'true')`. I use `$not(... = ...)` rather than `!=`, because comparing a missing value with `!=` gives `false` in JSONata and the guard would let the request through, as the payments post sets out in more detail.

A number that fails Luhn, one made of letters, an expired card and month 13 all return `422`. Spaces in a valid number return `200`.

## 4. A limit the risk score pays for

Each card gets six units a minute, and a low-risk authorisation costs 1 where a medium one costs 3, so a card making medium-risk requests runs out after two and one making low-risk requests runs out after six.

```yaml
kind: RateLimitDef
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-card-allowance-def
  namespace: bank-cardfraud
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  max: 6
  intervalLen: 1
  intervalUnit: minute
  extensions:
    dp-nano-gateway:
      apiVersion: api.ibm.com/v1
      spec:
        weightExpr: $number($header('request', 'X-Risk-Weight'))
        dynamicValue: $header('request', 'X-Pan-Bin') & $header('request', 'X-Pan-Last4')
```

The key is the BIN plus the last four digits, which tells cards apart without storing the number. `weightExpr` makes the cost of a call a number computed per request, as the rate limit post showed with `X-Weight`.

The `RateLimit` sits after the risk guard, so a declined high-risk request **never reaches it** and costs nothing. The test script checks the order of the events.

1. Three medium authorisations on one card. The first two return `200` (6 units used). The third returns `429`.
2. A low authorisation on the same card returns `429`. The allowance is gone, whatever the weight.
3. A different card returns `200`.
4. Six low authorisations on a fresh card return `200`. The seventh returns `429`.
5. Three high-risk requests on another card return `403`, then a low one returns `200`. The declined ones used nothing.

## 5. Removing the CVV and redacting the PAN

Both run before the engine is called.

```yaml
kind: Remove
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-remove-cvv
  namespace: bank-cardfraud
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
          - $.card.cvv
---
kind: Redact
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-redact-pan
  namespace: bank-cardfraud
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
          - $.card.pan
```

`Remove` deletes the member and `Redact` overwrites the value with `*****`, as the shape post showed. After the Lua script and the guards have used the card number, **nothing downstream needs it**. The engine in this sample is the echo service, which returns what it received. The response includes `panSeen` and `cvvSeen`, and the test asserts `*****` and `false`. It also asserts the response body doesn't contain the card number anywhere.

A real engine needs the real PAN to authorise, so the redaction here shows where it goes for a downstream that must not have it, such as a logging or analytics call. Move it if your engine does need the number.

## 6. Retry, then stand in

`Try` runs the engine call, a `Retry` inside it makes one more attempt after 200 ms, and if that also fails the catch runs a `Switch`.

```yaml
kind: Try
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-engine-try
  namespace: bank-cardfraud
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  execute:
    - $ref: bank-cardfraud:bank-cardfraud-engine-retry:1.0.0
    - $ref: bank-cardfraud:bank-cardfraud-parse-engine:1.0.0
    - $ref: bank-cardfraud:bank-cardfraud-approved-response:1.0.0
  catch:
    - errors:
        - InternalError
        - ConnectionError
        - TimeoutError
        - CustomError
      execute:
        - $ref: bank-cardfraud:bank-cardfraud-stand-in-switch:1.0.0
---
kind: Retry
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-engine-retry
  namespace: bank-cardfraud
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
    - $ref: bank-cardfraud:bank-cardfraud-engine-switch:1.0.0
---
kind: Switch
apiVersion: api.ibm.com/v1
metadata:
  name: bank-cardfraud-stand-in-switch
  namespace: bank-cardfraud
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  cases:
    - condition: $body('request').amount <= 30
      execute:
        - $ref: bank-cardfraud:bank-cardfraud-stand-in-response:1.0.0
  otherwise:
    - $ref: bank-cardfraud:bank-cardfraud-throw-unavailable:1.0.0
```

An amount of 30 or less is approved in stand-in mode, with `"mode": "STAND_IN"`. Anything larger returns `503 authorisation service unavailable`, because many card schemes approve a small purchase offline as a business decision and don't treat a large one the same way.

All three engine invokes have `statusException: pattern '500'`, as in the resilience post, so a `500` from the engine counts as an error.

`CustomError` is in both lists for a reason my first version missed. An `Invoke` with `statusException` raises `CustomError`, not `InternalError`. A `Retry` that lists only `InternalError`, `ConnectionError` and `TimeoutError` retries nothing, and a `Try` that lists only those catches nothing, so the caller gets a `500` and **the stand-in is unreachable**. I measured that on the claims API in this series, where the outage path returned `500 Internal Server Error` and the documented `202` never came. The market data API listed `CustomError` all along, and its failover assertions pass. This API had the same mistake as the claims one, and I've only fixed it in the source.

To test failures without a broken engine, the policy has a hook, and a request header `X-Test-Engine` selects a different invoke.

- `flaky` calls `/flaky?fail=1&key=<transaction id>`. It fails the first time and works the second. The test expects `200`, `ONLINE`, and `engineCall` of 2.
- `down` calls `/fail`. Both attempts fail. The test checks amounts of 25 and 30 approved in stand-in, and 30.01 returned as `503`.

That hook is a test aid, so anyone who sends the header chooses the engine. Delete the two policies and the `Switch` before you use this design in anything real.

## 7. Running the tests

```bash
export NANOGW_CLIENT_ID=<client-id>
export NANOGW_CLIENT_SECRET=<client-secret>
export NANOGW_DOMAIN=<gateway-ingress-domain>
./tests/bank-cardfraud.sh
```

65 assertions, with fresh card numbers each run because the helper builds numbers that pass Luhn. The weighted allowance tests use their own cards, so the script can be run again straight away. Against the stale debug build 38 pass and 27 fail, including the Luhn, expiry and risk assertions, which is how the debug build showed itself.

## Summary

- Compute risk once, in Lua, and let later policies read it. The same score drives the decline and the cost of the rate limit.
- Put the decline before the rate limit, so a declined request is free.
- Never copy a card number into a header. Keep the BIN and last four.
- A `Try` with a `Retry` inside retries, then degrades. The business decision sits in the catch, and it can differ by amount.
- Keep test hooks that change the route out of production policies.
- An `Invoke` with `statusException` raises `CustomError`. List it in every `Retry` and `Try` that handles a backend failure.
- What is serving isn't the folder you're reading. Run the live matrix after every publish.

## The code

All six use-case APIs are on GitHub in [nanogw-usecase-samples](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples), this one in the
[`bank-cardfraud`](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/tree/main/bank-cardfraud) folder, and
[releases](https://github.com/ChrisPhillips-cminion/nanogw-usecase-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- The fixed source has not been run on a gateway. The last live run was against a stale revision, and 38 of 65 assertions passed on it.

Unconfirmed until the fixed source runs on a gateway.

- `Try` catches an error that a `Retry` gave up on.
- `$gtid()` is the same on the second attempt, so the `flaky` hook sees one key.
- `Invoke` forwards the `POST` body to the engine, and the redacted PAN shows as `*****`. I measured `Redact` in the shape post, but not after a `Lua` step.
- A header set by Lua is visible to a later JSONata `If`, and to `weightExpr` and `dynamicValue`. Other APIs in this series passed this live, but this one has not.
- `weightExpr` and `dynamicValue` can read request headers.
- A catch-all `deny` CORS rule leaves unlisted origins without CORS headers. The open banking and market data APIs passed this live.
- The risk score is invented, not a fraud model.
- The expiry check uses the gateway's clock and time zone.
- The stand-in approval has no record of the amount spent. A real stand-in needs a ceiling per card.
- The engine is the echo service, so the response only shows what the gateway sent.

## Related posts

- [An idempotent payments API on the DataPower Nano Gateway](/apiconnect/2026/12/23/apic-studio-nano-gateway-usecase-payments.html). IBAN checks and the JSONata `!=` trap behind `$not(... = ...)`.
- [The RateLimit policy in API Studio](/apiconnect/2026/12/09/apic-studio-nano-gateway-ratelimit-policy-examples.html). `weightExpr` and a per-request cost.
- [Load balancing, retry and circuit breaking](/apiconnect/2026/12/21/apic-studio-nano-gateway-resilience-policy-examples.html). Where `statusException` turns a `500` into a catchable error.
- [Redact, Remove, Transform and Validate](/apiconnect/2026/12/19/apic-studio-nano-gateway-shape-policy-examples.html). What `Redact` leaves behind and what `Remove` deletes.
- [A claims first notice of loss API](/apiconnect/2026/12/14/apic-studio-nano-gateway-usecase-claims.html). Where the missing `CustomError` showed up as a `500` instead of the documented `202`.
