---
layout: post
date: 2026-12-19 00:00:00
categories: APIConnect
title: "Redact, Remove, Transform and Validate in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "Worked examples of the DataPower Nano Gateway Redact, Remove, Transform and ValidateAPISpecification policies in IBM API Studio, with the code view YAML and the real response: masking body fields, headers and query parameters, deleting members, rewriting headers and rejecting a bad request."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, Redact, Remove, Transform, Validate]
draft: true
sitemap: false
scheduled: 2026-12-19
---

`Redact` masks values, `Remove` deletes members, `Transform` rewrites headers and `ValidateAPISpecification` rejects a request that does not match the API's own schema. This post runs each against a real gateway, with the YAML from API Studio code view and the response that came back.

<!--more-->

The message post covers `Parse`, which all the body examples below depend on.

**Contents**

* TOC
{:toc}

## 1. The test project

One API Studio project, one API called `nano-shape`, one operation per example. There is no backend. The response is either the message after the policy ran, or a `set` that reads values back.

`ExtractIdentity`, `Authenticate` and `Authorize` check client credentials, then an `OperationSwitch` sends each operation to its own policies. The body operations run a `parse` first.

Every call goes to the published product URL with the client credentials of a subscribed application:

```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  -d '{"id":"CUST-77","customer":{"email":"ada@example.com"}}' \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-shape/redact/body"
```

The test document for the body examples:

```json
{
  "id": "CUST-77",
  "name": "Ada Lovelace",
  "customer": { "email": "ada@example.com", "phone": "+44 20 7946 0958" },
  "internal": { "score": 812, "segment": "gold" },
  "debug": { "traceId": "abc-123" },
  "lines": [ { "sku": "A-1", "qty": 2 } ]
}
```

## 2. Example 1: redact body fields

`Redact` overwrites values and keeps the structure. Each capture is a JSONata path relative to the body. I parsed the body first:

```yaml
kind: Redact
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-redact-body
  namespace: nanogw-policy-samples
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
          - $.customer.email
          - $.customer.phone
```

A `set` after it returns the body, so the result is visible:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-echo-body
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
    value: $body('request')
```

```
HTTP/2 200

{"id":"CUST-77","name":"Ada Lovelace","customer":{"email":"*****","phone":"*****"},"internal":{"score":812,"segment":"gold"},"debug":{"traceId":"abc-123"},"lines":[{"sku":"A-1","qty":2}]}
```

The two values became `*****`, five asterisks. `customer.email` still exists.

The policy changed the message in place.

## 3. Example 2: redact headers and query parameters

The same policy covers the envelope. `headers` and `queryParameters` are lists of names:

```yaml
kind: Redact
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-redact-envelope
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message:
    messageName: request
    headers:
      - Authorization
    queryParameters:
      - token
```

A `set` reads the values back, the way the next policy or the backend would see them:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-read-envelope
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
        "authPresent": $exists($header('request', 'Authorization')),
        "authValue": $header('request', 'Authorization'),
        "tokenPresent": $exists($queryParameter('request', 'token')),
        "tokenValue": $queryParameter('request', 'token'),
        "tenant": $header('request', 'X-Tenant')
      }
```

```bash
curl ... -X POST -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer secret-token' -H 'X-Tenant: acme' \
  -d '{"note":"x"}' \
  "https://<gateway-host>/1.0.0/nano-shape/redact/headers?token=s3cr3t"
```

```
HTTP/2 200

{"authPresent":true,"authValue":"*****","tokenPresent":true,"tokenValue":"%2A%2A%2A%2A%2A","tenant":"acme"}
```

The header is still there with a masked value. It was not deleted. The masked query parameter is URL-encoded, so `*****` reads back as `%2A%2A%2A%2A%2A`.

Without `?token=`:

```
{"authPresent":true,"authValue":"*****","tokenPresent":false,"tenant":"acme"}
```

`$exists` separates "masked" from "never sent". The `Authorization` header here is the caller's, not the one used to authenticate to the gateway. `X-Tenant` was left alone.

## 4. Example 3: remove members

`Remove` deletes members instead of masking them:

```yaml
kind: Remove
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-remove-body
  namespace: nanogw-policy-samples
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
          - $.internal
          - $.debug
```

```
HTTP/2 200

{"id":"CUST-77","name":"Ada Lovelace","customer":{"email":"ada@example.com","phone":"+44 20 7946 0958"},"lines":[{"sku":"A-1","qty":2}]}
```

`internal` and `debug` are gone. The document is smaller.

Both policies took JSONata paths rooted at `$`.

I sent `{"id":"CUST-77"}` to both `redact/body` and `remove/body`:

```
HTTP/2 200

{"id":"CUST-77"}
```

Neither failed. A path that does not exist was skipped.

## 5. Example 4: transform a header

`Transform` rewrites a header with a JSONata expression:

```yaml
kind: Transform
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-transform-header
  namespace: nanogw-policy-samples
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
          - X-Tenant
        transform: $uppercase($header('request', 'X-Tenant'))
      - headerNames:
          - X-Request-Id
        transform: $uppercase($header('request', 'X-Request-Id'))
```

```bash
curl ... -X POST -H 'Content-Type: application/json' \
  -H 'X-Tenant: acme' -H 'X-Request-Id: req-9f2c41' -d '{"orderId":"ORD-1001"}' \
  "https://<gateway-host>/1.0.0/nano-shape/transform/header"
```

```
HTTP/2 200

{"tenant":"ACME","requestId":"REQ-9F2C41"}
```

Both headers were upper-cased in place.

Now the same call with no `X-Request-Id`:

```
HTTP/2 200

{"tenant":"ACME"}
```

No error. The transform for the missing header was skipped and nothing was created.

## 6. Example 5: validate the request

`ValidateAPISpecification` enforces the schema in the published OpenAPI document:

```yaml
kind: ValidateAPISpecification
apiVersion: api.ibm.com/v1
metadata:
  name: nano-shape-validate-request
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  validate:
    request:
      schema:
        validate: true
```

The request body schema for this operation:

```yaml
type: object
required: [orderId, quantity]
properties:
  orderId:
    type: string
  quantity:
    type: integer
    minimum: 1
```

A valid request:

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"orderId":"ORD-1001","quantity":2}' \
  "https://<gateway-host>/1.0.0/nano-shape/validate/request"
```

```
HTTP/2 200

{"validated":true,"orderId":"ORD-1001"}
```

Three bad ones, all rejected:

| Body | Status |
|---|---|
| `{"orderId":"ORD-1001","quantity":0}` (below the minimum) | 400 |
| `{"orderId":"ORD-1001"}` (missing `quantity`) | 400 |
| `{"orderId":"ORD-1001","quantity":"two"}` (wrong type) | 400 |

All three returned:

```
HTTP/2 400

Bad Request
```

On my gateway the caller was not told which rule failed. The body was only `Bad Request`.

## Summary

- `Redact` keeps the field and masks the value. `Remove` deletes it. Neither complained about a path that was not there.
- Redacted query parameters read back URL-encoded.
- `Transform` rewrote the headers that existed and skipped the one that did not.
- A failed `Validate` returned a plain `400`.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-shape*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway with the API Connect 12.1 documentation set. Check the version you run.
