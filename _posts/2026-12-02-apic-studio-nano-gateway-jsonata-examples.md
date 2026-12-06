---
layout: post
date: 2026-12-04 00:00:00
categories: APIConnect
title: "JSONata in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "Eleven worked JSONata examples for the DataPower Nano Gateway in IBM API Studio, with the code view YAML and the real response: correlation IDs, consumer identity, bearer tokens, field mapping, pricing rules, query and path parameters, base64, assembly variables and the two ways an expression fails."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, JSONata]
---

This post runs eleven JSONata patterns on the DataPower Nano Gateway, with the YAML from API Studio code view and the response the gateway returned.

<!--more-->

The companion post covers [the Lua Script policy]({% post_url 2026-12-04-apic-studio-nano-gateway-luascript-policy-examples %}).

**Contents**

* TOC
{:toc}

## The test project

One API Studio project, one API called `nano-jsonata`, one operation per pattern. There is no backend. Every response is built by a `set` policy.

`ExtractIdentity`, `Authenticate` and `Authorize` enforce client credentials, then an `OperationSwitch` sends each operation to its own policies. The `POST` operations run a `parse` policy with `documentType: json` first. The `GET` operations read the live request and need no parsing.

![](/images/jsonata.png)

Every call goes to the published product URL with the client credentials of a subscribed application:

```bash
curl -s \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-jsonata/identity"
```

Without credentials the same call returns `401 Unauthorized`.

## How the response is built

Every operation ends with one `set` policy. With `valueType: jsonata` it evaluates the expression and writes the result as the `response` message, so no backend is needed:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-example-set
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
      { "correlationId": $variable('correlationId') }
```

`valueType` sits directly under `spec`, next to `messageBody` or `variable`. Its default is `variable`: the string is variable resolution, not evaluation, so `$(myVar)` is replaced and everything else is emitted literally. You must set `valueType: jsonata` to evaluate an expression as JSONata.

An expression runs against its own message, not the request. A bare `orderId` in an expression that writes to `response` is nothing. Request data comes through the context functions: `$body('request').orderId`, `$header('request', 'X-Foo')`, `$queryParameter('request', 'q')`.

An expression that calls `$body` six times makes six copies of the message. The published samples call the context function for each field they need, which is straightforward and matches the responses below; if an operation is hot, bind the message once instead.

## What the runtime supports

The samples on this page were run on a Nano Gateway **1.0.1** runtime. Its JSONata is a subset of the language. An expression that calls a function the runtime does not implement does not fail at request time: it stops the API's runtime from starting at all (`503`, pod `CrashLoopBackOff`, `[T1006] Unrecognized Function <name>`). Copying a function name from the JSONata documentation is exactly how an API goes down.

| Family | Functions |
|---|---|
| String | `$string` `$length` `$substring` `$substringBefore` `$substringAfter` `$uppercase` `$lowercase` `$contains` |
| Encoding | `$base64encode` `$base64decode` |
| Numeric | `$number` `$floor` `$min` `$max` |
| Boolean | `$boolean` `$not` `$exists` |
| Error | `$error` |
| Assembly context | `$body` `$bodyType` `$header` `$headers` `$httpMethod` `$path` `$pathParameter` `$pathParameters` `$queryParameter` `$queryParameters` `$relativeUrl` `$statusCode` `$statusMessage` `$requestProperty` `$variable` `$gtid` `$tid` `$telemetry` |

**Not available in 1.0.1** (the common surprises): `$trim` `$split` `$join` `$replace` `$pad` `$match` `$map` `$filter` `$reduce` `$sort` `$distinct` `$append` `$reverse` `$count` `$sum` `$average` `$round` `$abs` `$power` `$sqrt` `$formatNumber` `$keys` `$lookup` `$merge` `$spread` `$each` `$sift` `$type` `$now` `$millis`.

`$split` and the rest of that list are JSONata 1.2 additions; on the 1.0.1 runtime used here, using one of them takes the whole API down as described above. That is why Example 3 isolates JWT segments with `$substringBefore`/`$substringAfter` instead of `$split`.

Three constructs that the JSONata documentation presents as core language are also missing, and unlike an unknown function they fail at parse time as `Invalid Token`:

| Construct | Example | Use instead |
|---|---|---|
| ternary | `cond ? a : b` | a `switch` policy with `cases` / `otherwise` |
| lambda / higher-order | `$map(a, function($x){$x})` | one expression per element, or Lua |
| block / assignment | `($x := 1; $x + 1)` | a `set` policy variable, or Lua |

So there is no `$map`/`$filter`/`$reduce`, no date or time function, and no string trimming or splitting. Numbers above the signed 64-bit range are rejected at parse time too.

Nano also adds its own functions on top of JSONata:

| Group | Functions |
|---|---|
| Message | `$body(message)` `$bodyType(message)` `$header(message, name)` `$headers(message)` `$httpMethod(message)` `$pathAndQuery([message])` `$queryParameter(message, name)` `$queryParameters(message)` `$statusCode([message])` `$statusMessage([message])` |
| Transaction and context | `$gtid()` `$tid()` `$groupId()` `$variable(name)` `$requestProperty(name)` `$telemetry(key[, spanId[, spanName]])` |
| API mode only | `$apiName()` `$extractIdentityTypes([namespace])` `$openApiSecurityInfo()` `$path()` `$pathParameter(name)` `$pathParameters()` `$relativeUrl(message)` |
| MCP server mode only | `$primitiveName()` `$primitiveType()` `$sessionId()` |

When you leave `message` out, `$pathAndQuery` uses the request, and `$statusCode` and `$statusMessage` use the response. `$requestProperty` accepts `uri_scheme`, `client_addr`, `remote_addr`, `local_addr` and `host`. `$telemetry` scopes the lookup to the `policySpan` or `httpSpan` span when you pass `spanId`, optionally filtered by `spanName`, and raises an error when telemetry is not enabled for the transaction.

## Example 1: correlation IDs

Reuse the caller's `X-Correlation-Id`, or make one. I made the choice with a `switch` policy:

```yaml
kind: Switch
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-switch-correlation
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  cases:
    - condition: $exists($header('request', 'X-Correlation-Id'))
      execute:
        - $ref: nanogw-policy-samples:nano-jsonata-set-correlation:1.0.0
  otherwise:
    - $ref: nanogw-policy-samples:nano-jsonata-set-correlation-fallback:1.0.0
```

Each branch stores the result in the same assembly variable. The caller's header:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-set-correlation
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  valueType: jsonata
  variable:
    name: correlationId
    value: $header('request', 'X-Correlation-Id')
```

The fallback:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-set-correlation-fallback
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  valueType: jsonata
  variable:
    name: correlationId
    value: $gtid()
```

A later `set` reads the variable and builds the response:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-correlation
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
        "correlationId": $variable('correlationId'),
        "transactionId": $tid(),
        "method": $httpMethod('request'),
        "path": $path(),
        "route": $relativeUrl('request'),
        "bodyType": $bodyType('request'),
        "orderId": $body('request').orderId
      }
```

With the header:

```bash
curl ... -X POST -H 'Content-Type: application/json' -H 'X-Correlation-Id: caller-supplied-42' \
  -d '{"orderId":"ORD-1001","action":"ship"}' \
  "https://<gateway-host>/1.0.0/nano-jsonata/correlation"
```

```
HTTP/2 200
content-type: application/json

{"correlationId":"caller-supplied-42","transactionId":38,"method":"POST","path":"/correlation","route":"/correlation","bodyType":"Parsed_JSON","orderId":"ORD-1001"}
```

Without it:

```
{"correlationId":"70977ae4-b7f5-4110-8e92-267c54ed3c3f","transactionId":39,"method":"POST","path":"/correlation","route":"/correlation","bodyType":"Parsed_JSON","orderId":"ORD-1001"}
```

`$gtid()` is the global transaction ID. A third call showed the minted value is the same one the gateway returns in the `x-global-transaction-id` response header. `$tid()` is an integer, not a UUID. My calls returned 38, 39 and later 3, so do not treat it as a sequence.

## Example 2: who am I

The security triple has already resolved the consumer by the time this operation runs. `$telemetry` exposes the result, and `$requestProperty` exposes read-only connection facts:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-identity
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
        "clientId": $telemetry('client_id'),
        "appName": $telemetry('app_name'),
        "planName": $telemetry('plan_name'),
        "apiName": $telemetry('api_name'),
        "catalogName": $telemetry('catalog_name'),
        "clientAddr": $requestProperty('client_addr'),
        "host": $header('request', 'Host'),
        "userAgent": $header('request', 'User-Agent'),
        "queryParameters": $queryParameters('request')
      }
```

```
HTTP/2 200
content-type: application/json

{"clientId":"<client-id>","appName":"nanogw-policy-tester","planName":"nano-jsonata-plan","apiName":"nano-jsonata","catalogName":"sandbox","clientAddr":"10.129.3.148","host":"<product>-<catalog>-<org>.nanogw.<ingress-domain>","userAgent":"curl/8.7.1"}
```

Hit this with your own credentials to see which app, plan and catalog the gateway thinks you are. `queryParameters` is absent from the output because the call had no query string.

`$telemetry('catalog_name')` returned `sandbox` on my gateway.

## Example 3: inspect a bearer token

The gateway has no `$split`; isolate the JWT segments with `$substringBefore`/`$substringAfter`, reading the header with `$header('request', 'Authorization')`:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-bearer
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
        "scheme": $substringBefore($header('request', 'Authorization'), ' '),
        "isBearer": $contains($header('request', 'Authorization'), 'Bearer '),
        "tokenLength": $length($substringAfter($header('request', 'Authorization'), 'Bearer ')),
        "jwtHeaderSegment": $substringBefore(
          $substringAfter($header('request', 'Authorization'), 'Bearer '), '.'),
        "jwtPayloadSegment": $substringBefore(
          $substringAfter($substringAfter($header('request', 'Authorization'), 'Bearer '), '.'),
          '.')
      }
```

The output below is from this expression.

```bash
curl ... -X POST -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhZGEifQ.sig' \
  -d '{"note":"inspect, do not trust"}' \
  "https://<gateway-host>/1.0.0/nano-jsonata/auth/bearer"
```

```
HTTP/2 200

{"scheme":"Bearer","isBearer":true,"tokenLength":43,"jwtHeaderSegment":"eyJhbGciOiJIUzI1NiJ9","jwtPayloadSegment":"eyJzdWIiOiJhZGEifQ"}
```

This reads the token segments. It does not validate the token.

## Example 4: map one contract to another

A legacy upstream sends `snake_case` with numbers as strings. A partner contract wants `camelCase` and real numbers.

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-facade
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
        "orderId": $substringAfter($body('request').order_id, 'ORD-'),
        "customerName": $uppercase($body('request').customer_name),
        "quantity": $number($body('request').qty),
        "unitPrice": $number($body('request').unit_price),
        "total": $number($body('request').qty) * $number($body('request').unit_price),
        "totalWholeUnits": $floor($number($body('request').qty) * $number($body('request').unit_price)),
        "currency": $uppercase($body('request').currency),
        "isPaid": $body('request').status = 'paid',
        "display": $string($number($body('request').qty)) & ' x '
          & $string($number($body('request').unit_price)) & ' '
          & $uppercase($body('request').currency)
      }
```

Request body:

```json
{
  "order_id": "ORD-1001",
  "customer_name": "ada lovelace",
  "qty": "3",
  "unit_price": "12.50",
  "currency": "usd",
  "status": "paid"
}
```

```
HTTP/2 200

{"orderId":"1001","customerName":"ADA LOVELACE","quantity":3,"unitPrice":12.5,"total":37.5,"totalWholeUnits":37,"currency":"USD","isPaid":true,"display":"3 x 12.5 USD"}
```

`$number()` coerces to a number and `$string()` goes back. `&` joins strings, not `+`. `status = 'paid'` gives a real JSON boolean. `unit_price` went in as `"12.50"` and came out as `12.5`. A missing field drops the property from the output and does not fail.

## Example 5: a pricing rule

Clamp a quantity to 1..100 and price it. `$min` and `$max` take an array, not two arguments:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-pricing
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
        "requestedQty": $number($body('request').qty),
        "effectiveQty": $max([$min([$number($body('request').qty), 100]), 1]),
        "clamped": $max([$min([$number($body('request').qty), 100]), 1]) != $number($body('request').qty),
        "segment": $uppercase($body('request').segment),
        "gross": $max([$min([$number($body('request').qty), 100]), 1]) * $number($body('request').unitPrice),
        "grossRounded": $floor($max([$min([$number($body('request').qty), 100]), 1])
          * $number($body('request').unitPrice) * 100 + 0.5) / 100,
        "floorExample": $floor(9.999)
      }
```

Request body:

```json
{ "qty": 250, "unitPrice": 9.99, "segment": "gold" }
```

```
HTTP/2 200

{"requestedQty":250,"effectiveQty":100,"clamped":true,"segment":"GOLD","gross":999,"grossRounded":999,"floorExample":9}
```

I rounded to cents with `$floor(x * 100 + 0.5) / 100`, and wrote the clamp out each time it was needed.

## Example 6: normalise query parameters

Read each field with `$queryParameter('request', name)`. The whole map from `$queryParameters` is included as-is in the output:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-search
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
        "q": $lowercase($queryParameter('request', 'q')),
        "qLength": $length($queryParameter('request', 'q')),
        "limit": $max([$min([$number($queryParameter('request', 'limit')), 50]), 1]),
        "exact": $boolean($queryParameter('request', 'exact')),
        "page": $number($queryParameter('request', 'page')),
        "hasPage": $exists($queryParameter('request', 'page')),
        "pageSuppliedAs": $queryParameter('request', 'page'),
        "queryParameters": $queryParameters('request')
      }
```

The outputs below are from this expression.

```bash
curl ... "https://<gateway-host>/1.0.0/nano-jsonata/search?q=Ada%20Lovelace&limit=500&exact=true"
```

```
HTTP/2 200

{"q":"ada%20lovelace","qLength":14,"limit":50,"exact":true,"hasPage":false,"queryParameters":[{"q":"Ada%20Lovelace"},{"limit":"500"},{"exact":"true"}]}
```

Four things to read from that:

- `limit=500` became `50`. `$number` coerced it and `$min`/`$max` clamped it.
- `page` was not sent, so `page` and `pageSuppliedAs` are missing from the output. Object construction drops anything that is nothing. `hasPage` shows it.
- `$queryParameter` does not URL-decode. `Ada%20Lovelace` stays `ada%20lovelace` and the length is 14, not 12. A `+` stays a `+`.
- `$queryParameters` returns an array of single-key objects. With one parameter it returned a plain object instead: `"queryParameters":{"q":"a"}`. Code that reads it needs to cope with both shapes.

`$boolean` applies JSONata truthiness to the string, so `exact=false` is also `true`:

```bash
curl ... "https://<gateway-host>/1.0.0/nano-jsonata/search?q=Ada+Lovelace&limit=500&exact=false"
```

```
{"q":"ada+lovelace","qLength":12,"limit":50,"exact":true,"hasPage":false,"queryParameters":[{"q":"Ada+Lovelace"},{"limit":"500"},{"exact":"false"}]}
```

Leave parameters out and the behaviour is uneven. With only `q=a`, `limit` came back as `50`, because the clamp turned a missing number into the maximum, and `exact` was dropped. With no `q`, the call returned:

```
HTTP/2 500

Internal Server Error
```

A missing `q` fails the whole operation, even though the other fields would have been fine.

## Example 7: path parameters

`$pathParameter(name)` returns one template variable; `$pathParameters()` returns the whole map. Read the fields you need with `$pathParameter`:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-tenant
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
        "tenant": $pathParameter('tenant'),
        "normalized": $lowercase($pathParameter('tenant')),
        "region": $substringAfter($pathParameter('tenant'), '-'),
        "isEu": $lowercase($substringAfter($pathParameter('tenant'), '-')) = 'eu',
        "routeKey": 'tenant-' & $lowercase($pathParameter('tenant')),
        "method": $httpMethod('request'),
        "pathParameters": $pathParameters()
      }
```

The output below is from this expression.

```bash
curl ... "https://<gateway-host>/1.0.0/nano-jsonata/tenant/acme-eu/config"
```

```
HTTP/2 200

{"tenant":"acme-eu","normalized":"acme-eu","region":"eu","isEu":true,"routeKey":"tenant-acme-eu","method":"GET","pathParameters":{"tenant":"acme-eu"}}
```

Like query parameters, path parameters are not URL-decoded. A call to `/tenant/ACME%2Deu/config` returned:

```
{"tenant":"ACME%2Deu","normalized":"acme%2deu","region":"ACME%2Deu","isEu":false,"routeKey":"tenant-acme%2deu","method":"GET","pathParameters":{"tenant":"ACME%2Deu"}}
```

`$substringAfter` found no `-`, so `region` is the whole string and `isEu` is wrong.

## Example 8: base64

Read the body with `$body('request')` and decode the `envelope` field:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-decode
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
        "decoded": $base64decode($body('request').envelope),
        "decodedLength": $length($base64decode($body('request').envelope)),
        "reencoded": $base64encode($base64decode($body('request').envelope)),
        "roundTrips": $base64encode($base64decode($body('request').envelope)) = $body('request').envelope,
        "contentType": $bodyType('request'),
        "prefix": $substring($base64decode($body('request').envelope), 0, 7)
      }
```

The output below is from this expression.

Request body:

```json
{ "envelope": "eyJvcmRlcklkIjoiT1JELTEwMDEifQ==", "encoding": "base64" }
```

```
HTTP/2 200

{"decoded":"{\"orderId\":\"ORD-1001\"}","decodedLength":22,"reencoded":"eyJvcmRlcklkIjoiT1JELTEwMDEifQ==","roundTrips":true,"contentType":"Parsed_JSON","prefix":"{\"order"}
```

`decoded` is a string. `roundTrips` is `true` because encoding the decoded value gave the original back.

## Example 9: pass a value between policies

A `set` policy stores a variable once. Every later policy reads it with `$variable`.

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-set-tenant
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  valueType: jsonata
  variable:
    name: tenant
    value: $lowercase($body('request').tenant)
```

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-state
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
        "tenant": $variable('tenant'),
        "greeting": 'hello ' & $uppercase($variable('tenant')),
        "requestedBy": $body('request').user,
        "isEu": $substringAfter($variable('tenant'), '-') = 'eu'
      }
```

Request body:

```json
{ "tenant": "ACME-EU", "user": "ada" }
```

```
HTTP/2 200

{"tenant":"acme-eu","greeting":"hello ACME-EU","requestedBy":"ada","isEu":true}
```

The first policy lowercased `ACME-EU`, the second read it back.

## Example 10: raise an error from a guard

`$error` raises a policy error, and the backend is never called. The guard is a `switch` case with a JSONata condition. The case runs a `set` whose whole expression is `$error(...)`:

```yaml
kind: Switch
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-switch-guard
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  cases:
    - condition: $exists($body('request').amount) and $number($body('request').amount) < 0
      execute:
        - $ref: nanogw-policy-samples:nano-jsonata-error-amount:1.0.0
```

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-error-amount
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
    value: $error('amount must be greater than zero')
```

When the case does not match, the normal `set` runs:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-guard-pass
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
        "amount": $number($body('request').amount),
        "accepted": true,
        "message": 'amount accepted'
      }
```

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"amount":-5}' "https://<gateway-host>/1.0.0/nano-jsonata/errors/policy"
```

```
HTTP/2 500

Internal Server Error
```

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"amount":10}' "https://<gateway-host>/1.0.0/nano-jsonata/errors/policy"
```

```
HTTP/2 200
content-type: application/json

{"amount":10,"accepted":true,"message":"amount accepted"}
```

The caller sees a plain `500` and the canonical text. The message you passed to `$error` is not in the response.

## Example 11: a path that matches nothing

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-jsonata-no-match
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
      $body('request').customer.id
```

The request body is `{"present": 1}`. There is no `customer`, so the expression has no result:

```
HTTP/2 500

Internal Server Error
```

A bare path that selects nothing fails the whole operation.

## Summary

- `valueType: jsonata` goes on the `set` policy, not on the variable or the message. Without it the default is variable resolution, so `$(name)` is substituted and the rest is literal.
- Request data came through `$body('request')` and friends. A bare field name read the message the expression writes to.
- Query and path parameters arrived as sent, with no URL decoding.
- The runtime's function set is smaller than the JSONata documentation. An unimplemented function (`$split` on 1.0.1, for example) stops the whole API from loading, so this page uses `$substringBefore`/`$substringAfter`.
- A path that selects nothing returned a `500`.
- `$error` returned a plain `500` with no message.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-jsonata*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway **1.0.1** runtime with the API Connect 12.1 documentation set. JSONata 1.2 adds functions, notably `$split`; the samples here use only 1.0.1 functions so they also load on 1.2.
- The function lists above are for the 1.0.1 runtime. Check them against the version you run.
- An expression that calls a function the runtime does not implement stops the API's runtime from starting (`503`, `CrashLoopBackOff`, `[T1006]`). It does not fail per request.
- The expressions shown are the ones in the published policy samples (`nano-jsonata-*.yml`), so they are the ones that produced the responses above.
