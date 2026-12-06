---
layout: post
date: 2026-12-19 00:00:00
categories: APIConnect
title: "The SetAuthorization policy in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob"]
description: "The tested modes of the DataPower Nano Gateway SetAuthorization policy in IBM API Studio, with the code view YAML and the headers the backend really received: static and minted Basic credentials, forwarded Basic, JWT and OAuth tokens, and stripping the header."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, SetAuthorization]
draft: true
sitemap: false
scheduled: 2026-12-19
---

SetAuthorization decides what the backend sees in the `Authorization` header. This post runs each mode against a backend that echoes back the headers it received.

<!--more-->

The companion posts cover the invoke policy and the switch policy.

**Contents**

* TOC
{:toc}

## The test project

One API Studio project, one API called `nano-authz`, one operation per mode. Every operation calls the same backend. Its `/echo` path returns the request headers it received as JSON.

`ExtractIdentity`, `Authenticate` and `Authorize` check the caller's client credentials first. Then a `SetAuthorization` policy runs, then an `invoke`.

Every call goes to the published product URL with the client credentials of a subscribed application:

```bash
curl -s \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-authz/basic/static"
```

I trimmed the echo responses to the `authorization` header. The rest of each response is the backend's own header list.

The policy takes one of four options: `basic`, `oauth`, `jwt` or `anonymous`. `message` says which message gets the header. I used `request`, so the invoke sent it to the backend.

## Example 1: Basic credentials from literals

The gateway holds the upstream credential and the caller never sees it. In API Studio code view `basic.static` takes a `username` and a `password`, with `valueType: jsonata` next to it. The `username` is a JSONata expression. The `password` is a `$(svcPortalPassword)` reference to a user-defined property in the catalog settings, because publish validation rejects a literal password. The policy builds and encodes the pair.

```yaml
kind: SetAuthorization
apiVersion: api.ibm.com/v1
metadata:
  name: nano-authz-probe-setbasic
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message: request
  basic:
    static:
      username: "'svc-portal'"
      password: $(svcPortalPassword)
    valueType: jsonata
```

The inner single quotes are part of the value.

The backend received:

```
"authorization": "Basic <base64 of svc-portal:<upstream-password>>"
```

## Example 2: derive the credential from the caller

The caller sends an API key. The gateway turns it into the Basic credential a legacy backend insists on:

```yaml
kind: SetAuthorization
apiVersion: api.ibm.com/v1
metadata:
  name: nano-authz-set-basic-mint
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message: request
  basic:
    static:
      username: "$header('request', 'X-Api-Key')"
      password: $(svcPortalPassword)
    valueType: jsonata
```

```bash
curl ... -H 'X-Api-Key: team-42' "https://<gateway-host>/1.0.0/nano-authz/basic/mint"
```

The backend received:

```
"authorization": "Basic <base64 of team-42:<upstream-password>>"
"x-api-key": "team-42"
```

I decoded the header to check it. The username is `team-42` and the password is the literal from the policy. The caller's `X-Api-Key` was passed through too.

The same call with no `X-Api-Key` returned a server error:

```
HTTP/2 500

Internal Server Error
```

## Example 3: forward the caller's Basic credential

`useIncoming` copies the caller's `Authorization` header onto the message.

```yaml
kind: SetAuthorization
apiVersion: api.ibm.com/v1
metadata:
  name: nano-authz-set-basic-incoming
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message: request
  basic:
    useIncoming: {}
```

The empty map is the whole option.

```bash
curl ... -H 'Authorization: Basic Y2FsbGVyOnBhc3M=' "https://<gateway-host>/1.0.0/nano-authz/basic/pass-through"
```

```
"authorization": "Basic Y2FsbGVyOnBhc3M="
```

This mode is strict about the scheme:

| The caller sends | Result |
|---|---|
| `Authorization: Basic ...` | forwarded unchanged, `200` |
| `Authorization: Bearer ...` | `400 Bad Request` |
| no `Authorization` header | `500 Internal Server Error` |

## Example 4: forward a JWT

`jwt.useIncoming` forwards a JSON Web Token and checks that it has the shape of one:

```yaml
kind: SetAuthorization
apiVersion: api.ibm.com/v1
metadata:
  name: nano-authz-set-jwt-incoming
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message: request
  jwt:
    useIncoming: {}
```

```bash
curl ... -H 'Authorization: Bearer eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJhbGljZSIsInNjb3BlIjoicmVhZCJ9.' \
  "https://<gateway-host>/1.0.0/nano-authz/bearer/jwt"
```

```
"authorization": "Bearer eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJhbGljZSIsInNjb3BlIjoicmVhZCJ9."
```

The token came through unchanged.

Now an opaque token on the same operation:

```bash
curl ... -H 'Authorization: Bearer opaque-token-123' "https://<gateway-host>/1.0.0/nano-authz/bearer/jwt"
```

```
HTTP/2 400

Bad Request
```

## Example 5: forward an opaque OAuth token

`oAuth2.useIncoming` is the same forward without the shape check:

```yaml
kind: SetAuthorization
apiVersion: api.ibm.com/v1
metadata:
  name: nano-authz-set-oauth-incoming
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message: request
  oAuth2:
    useIncoming: {}
```

```bash
curl ... -H 'Authorization: Bearer opaque-token-123' "https://<gateway-host>/1.0.0/nano-authz/bearer/oauth"
```

```
"authorization": "Bearer opaque-token-123"
```

A `Basic` header sent to this operation returned `400`.

## Example 6: strip the header

`anonymous` removes the header. The caller authenticated with a Basic credential. The backend gets nothing:

```yaml
kind: SetAuthorization
apiVersion: api.ibm.com/v1
metadata:
  name: nano-authz-set-anonymous
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  message: request
  anonymous: {}
```

```bash
curl ... -H 'Authorization: Basic Y2FsbGVyOnBhc3M=' "https://<gateway-host>/1.0.0/nano-authz/strip"
```

The echo's header list had no `authorization` key at all.

`ExtractIdentity`, `Authenticate` and `Authorize` ran before `anonymous`. The policy only changed what the backend was sent.

## Summary

- `useIncoming` forwarded the caller's header unchanged under `basic`, `jwt` and `oAuth2`.
- `basic` built a Basic credential from literals, and from a caller's `X-Api-Key` header.
- `jwt.useIncoming` rejected an opaque token with `400`. `oAuth2.useIncoming` forwarded it.
- `anonymous` removed the header from what the backend received.
- With the source header missing, `basic` and `basic.useIncoming` returned `500`.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-authz*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway with the API Connect 12.1 documentation set. Check the version you run.
