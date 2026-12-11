---
layout: post
date: 2026-12-18 00:00:00
categories: APIConnect
title: "Parse, Set and Handlebars in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "Worked examples of the DataPower Nano Gateway Parse, Set and HandlebarsTemplate policies in IBM API Studio, with the code view YAML and the real response: parsing JSON, detecting the content type, binary bodies, rewriting the method and URI, literal values and rendering text."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, Parse, Set, Handlebars]
draft: true
sitemap: false
scheduled: 2026-12-18
---

This post runs the Nano Gateway `Parse`, `Set` and `HandlebarsTemplate` policies against a real gateway, with the YAML from API Studio code view and the response that came back.

<!--more-->

The JSONata post already uses `set` with `valueType: jsonata` in every example. This one covers the parts that post does not: `Parse`, the method and URI targets, literal bodies without `valueType: jsonata`, and Handlebars.

**Contents**

* TOC
{:toc}

## 1. The test project

One API Studio project, one API called `nano-message`, one operation per example. There is no backend. A `set` or Handlebars policy builds each response.

`ExtractIdentity`, `Authenticate` and `Authorize` check client credentials, then an `OperationSwitch` sends each operation to its own policies.

Every call goes to the published product URL with the client credentials of a subscribed application:

```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  -d '{"order":{"id":"ORD-1001","customer":"ada lovelace","total":37.5}}' \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-message/parse/json"
```

## 2. Example 1: parse JSON

Without a `parse`, every JSONata expression sees the body as an opaque value. This is the first policy in almost every `POST` assembly:

```yaml
kind: Parse
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-parse-json
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  documentType:
    json: {}
```

`input` names the message to parse. With no `output` set, the parsed document replaces the body of that message, so `$body('request')` is the document from then on.

A `set` then uses real types: a string function on a string and arithmetic on a number.

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-set-parse-json-response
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
        "orderId": $body('request').order.id,
        "customer": $uppercase($body('request').order.customer),
        "doubled": $body('request').order.total * 2
      }
```

Request body:

```json
{ "order": { "id": "ORD-1001", "customer": "ada lovelace", "total": 37.5, "lines": [1, 2, 3] } }
```

```
HTTP/2 200

{"orderId":"ORD-1001","customer":"ADA LOVELACE","doubled":75}
```

A body that is not JSON fails at the `parse`:

```
HTTP/2 400

Bad Request
```

## 3. Example 2: choose the parser from the Content-Type

`detectByContentType` picks the parser from the message's `Content-Type` header:

```yaml
kind: Parse
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-parse-detect
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  documentType:
    detectByContentType: {}
```

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"probe":"value","n":7}' \
  "https://<gateway-host>/1.0.0/nano-message/parse/detect"
```

```
HTTP/2 200

{"contentType":"application/json","probe":"value","parsedAs":"json"}
```

`parsedAs` is a fixed string in my `set` policy, so it proves nothing. The useful part is that `probe` was read from the body. Now the same operation with `Content-Type: text/plain` and the body `hello`:

```
HTTP/2 200

{"contentType":"text/plain; charset=UTF-8","parsedAs":"json"}
```

There was no error. `probe` is missing, because the body was not parsed into an object. The response was a `200`, not a `415`.

## 4. Example 3: binary bodies

`documentType: binary` tells the runtime not to interpret the body:

```yaml
kind: Parse
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-parse-binary
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input: request
  documentType:
    binary:
      maxDocumentSize: 1048576
```

A Lua script can read it, because `body:read()` returns a `Buffer`:

```yaml
kind: LuaScript
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-read-binary
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  source: |
    -- Gateway pattern: read an opaque (binary) message body.
    -- `Parse(binary)` deliberately does not interpret the payload, so JSONata
    -- cannot see it at all ($body() raises T0410 "Must be a string"); Lua gets a
    -- Buffer object instead. `#buf` is the byte length and `buf:tostring()` the
    -- contents - only call that when the payload really is text.
    local req = context:get_message('request')
    local resp = context:create_message('response')
    
    local buf = req.body:read()
    
    resp.body:write({
      bodyType = 'binary',
      bytes = #buf,
      text = buf:tostring(),
    })
```

```bash
curl ... -X POST -H 'Content-Type: application/octet-stream' \
  -d '{"note":"binary documents arrive as a base64 string"}' \
  "https://<gateway-host>/1.0.0/nano-message/parse/binary"
```

```
HTTP/2 200

{"bodyType":"binary","bytes":53,"text":"{\"note\":\"binary documents arrive as a base64 string\"}"}
```

`#buf` is the byte count. `buf:tostring()` copies the payload into a Lua string. The Lua post covers the rest of the Lua surface.

## 5. Example 4: rewrite the method and URI

`set` also rewrites the method and URI. `messageMethod` and `messageUri` change the request that the rest of the assembly sees. Later policies, `invoke` and the backend see the change. The route was already matched, so the caller's URL does not change.

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-set-method
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  messageMethod:
    messageName: request
    method: PUT
```

A `set` carries one target only: `messageBody`, `messageHeader`, `messageMethod`, `messageUri` or `variable`. Rewriting both the method and the URI takes two policies:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-set-uri
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  messageUri:
    messageName: request
    nameType: plain
    path: /set/method
    queryParams:
      - name: rewritten
        value: 'yes'
```

`path` plus a list of `queryParams` replaces the query parameters as a set. A third `set` reads the result back:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-set-rewrite-response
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
        "method": $httpMethod('request'),
        "rewrittenParam": $queryParameter('request', 'rewritten')
      }
```

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"orderId":"ORD-1001"}' \
  "https://<gateway-host>/1.0.0/nano-message/set/method"
```

```
HTTP/2 200

{"method":"PUT","rewrittenParam":"yes"}
```

The caller sent a `POST` and the assembly saw a `PUT`. There was no `rewritten` parameter on the incoming call.

## 6. Example 5: a literal body

A body written without `valueType: jsonata` is sent as text and not evaluated:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-set-literal
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  messageBody:
    messageName: response
    value: '{"note": "this text was NOT evaluated: $uppercase(''x'')", "literal": true}'
```

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"anything":true}' \
  "https://<gateway-host>/1.0.0/nano-message/set/literal"
```

```
HTTP/2 200

{"note": "this text was NOT evaluated: $uppercase('x')", "literal": true}
```

The `$uppercase('x')` came back as written. Without `valueType: jsonata` under `spec`, the value is sent as text rather than evaluated as an expression. The default `valueType` is variable resolution. It replaces `$(myVar)` in the string and evaluates nothing else. The default is not in the documentation.

## 7. Example 6: Handlebars

`HandlebarsTemplate` renders a template into a message body or a variable. Use it to answer with text, HTML or CSV.

{% raw %}
```yaml
kind: HandlebarsTemplate
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-handlebars
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  input:
    - message: request
  template: 'Order {{message.body.order.id}} for {{message.body.order.customer}} totals {{message.body.order.total}} ({{message.method}} {{message.uri}})'
  destination:
    messageBody:
      message: response
```

`input` is a list of objects. `message: request` exposes `{{message.body}}`, `{{message.headers}}`, `{{message.method}}` and `{{message.uri}}`.

`{{message.body.order.id}}` only works because a `parse` ran first. A `set` adds a `Content-Type`, because the template does not set one:
{% endraw %}

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-message-set-handlebars-header
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  messageHeader:
    action: set
    headerName: Content-Type
    messageName: response
    value: 'text/plain'
```

```bash
curl ... -X POST -H 'Content-Type: application/json' \
  -d '{"order":{"id":"ORD-1001","customer":"ada lovelace","total":37.5}}' \
  "https://<gateway-host>/1.0.0/nano-message/handlebars/render"
```

```
HTTP/2 200
content-type: text/plain

Order ORD-1001 for ada lovelace totals 37.5 (POST /1.0.0/nano-message/handlebars/render)
```

`message.uri` is the full path as the gateway sees it, including the version and API base path.

A missing field is not an error. Send `{"x":1}` and the template renders blanks:

```
HTTP/2 200
content-type: text/plain

Order  for  totals  (POST /1.0.0/nano-message/handlebars/render)
```

## Summary

- Put a `parse` in front of anything that reads the body. A body that fails to parse is a `400`.
- Without `valueType: jsonata` under `spec`, `set` sends the body as text without evaluating it. The default is variable resolution, so `$(myVar)` is replaced. Check the body, not the status.
- One `set` carries one target, so a method rewrite and a URI rewrite are two policies.
- Handlebars renders blanks for anything it cannot find. Test the missing-field case.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-message*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway with the API Connect 12.1 documentation set. Check the version you run.
