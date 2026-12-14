---
layout: post
date: 2026-12-09 00:00:00
categories: APIConnect
title: "The SetAuthorization policy in API Studio for the DataPower Nano Gateway: worked examples"
author: ["ChrisPhillips", "IBMBob", "VigneshLoganathan"]
description: "The modes of the DataPower Nano Gateway SetAuthorization policy in IBM API Studio, with the code view YAML and the headers the backend really received: Basic from literals, a request header, an assembly variable or a catalog property, Basic from a Kubernetes Secret, forwarded Basic, JWT and OAuth tokens, and stripping the header."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, SetAuthorization]
---

SetAuthorization decides what the backend sees in the `Authorization` header. This post runs each mode against a backend that echoes back the headers it received.

<!--more-->

The companion posts cover the invoke policy and the switch policy.

**Contents**

* TOC
{:toc}

## The test project

One API Studio project, one API called `nano-authz`, one operation per captured mode. Every operation calls the same backend. Its `/echo` path returns the request headers it received as JSON.

`ExtractIdentity`, `Authenticate` and `Authorize` check the caller's client credentials first. Then a `SetAuthorization` policy runs, then an `invoke`.

Every call goes to the published product URL with the client credentials of a subscribed application.

```bash
curl -s \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-authz/basic/static"
```

I trimmed the echo responses to the `authorization` header. The rest of each response is the backend's own header list.

## The options

There are four modes, and three of them carry a method. These are the labels API Studio prints in the Authorization Method list, with the key each one writes into the code view.

- `basic` offers Custom Credentials (`static`), Use Incoming Credentials (`useIncoming`) and Secret key (`secret`)
- `oAuth2` offers Use Incoming Token (`useIncoming`) and Secret key (`secret`)
- `jwt` offers Use Incoming Token (`useIncoming`) and Secret key (`secret`)
- `anonymous` offers no method, because it sets nothing

Secret key is the one that gets skipped. It names a Kubernetes Secret instead of carrying a credential in the policy, and this post covers it under the Secret key method below.

The code view key for OAuth is `oAuth2`. The gateway runtime calls the same mode `oauth`, and the two shapes are not interchangeable, so a policy copied out of a published product looks wrong to `apic lint`.

`message` says which message gets the header. I used `request`, so the invoke sent it to the backend. `message: response` writes the header onto the reply to the caller, which is a different idea.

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

The inner single quotes are part of the value. Without them the code view reads `svc-portal` as a JSONata path rather than a string, resolves it to nothing, and the policy encodes a credential for a user of `undefined`. The call still returns 200, so check the base64 rather than the status code.

The backend received:

```
"authorization": "Basic <base64 of svc-portal:<upstream-password>>"
```

## Example 2: derive the credential from the caller

The caller sends an API key. The gateway turns it into the Basic credential a legacy backend insists on.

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

The same call with no `X-Api-Key` returned a server error.

```
HTTP/2 500

Internal Server Error
```

A missing header is a client mistake reported as a server error. Guard it with a Switch or an If if you want a 400.

## The other sources a static credential can read

`username` and `password` are JSONata expressions, so the value does not have to be a literal. Example 2 read a request header. Two more sources cover the rest of what people ask for, and the expression syntax is the only difference.

A value from the request. `$header('request', 'X-Api-Key')` is the header form. `$queryParameter`, `$pathParameter` and `$body` work the same way and all name the message explicitly, because an expression cannot see the request implicitly.

A variable from the assembly. A Set policy earlier in the sequence writes it, and SetAuthorization reads it.

```yaml
spec:
  valueType: jsonata
  variable:
    name: upstreamUser
    value: $lowercase($body('request').tenant)
```

```yaml
spec:
  message: request
  basic:
    static:
      username: $variable('upstreamUser')
      password: $(svcPortalPassword)
    valueType: jsonata
```

A catalog property, which is the `$(...)` form used for the password in every example here. This one is not JSONata. `$(svcPortalPassword)` is replaced with the value of a user-defined property of that name from the catalog settings, and the substitution happens when the API is published. That is why the password uses it and the username does not. Publish validation refuses a literal password, so the property is the way round it.

`$(name)` is a publish-time substitution and `$variable('name')` is a runtime lookup on the assembly context. They are not interchangeable, and swapping them fails without saying why.

Only the literal and the request header are captured in this post. The other two are the expressions the runtime implements, checked against the supported function list rather than against a running gateway.

## The Secret key method

Secret key names a Kubernetes Secret instead of carrying the credential in the policy. For Basic it reads the data keys `username` and `password`, and the reference marks the password as optional. Neither appears in the API definition or in a catalog property.

```yaml
spec:
  message: request
  basic:
    secret: nano-upstream-basic
```

There is no `valueType` with it. The Secret holds the finished values, so there is nothing left to evaluate.

The documentation adds two constraints. The Secret lives in the gateway runtime's own namespace, and it resolves when the API starts rather than per call, so a missing or misnamed Secret fails the whole API instead of one request. Deployment failure, not caller failure. It is still the better production answer for the mint case in Example 2, because the credential is out of the API definition and out of the catalog property store.

`jwt` and `oAuth2` list Secret key as well, written `jwt.secret: <name>` and `oAuth2.secret: <name>`. The API Studio reference says which data keys `basic.secret` reads and says nothing about the other two, so treat those as undocumented until you have checked them on your own gateway.

I did not publish the Secret key method, so none of the above is a capture.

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

This mode is strict about the scheme.

| The caller sends | Result |
|---|---|
| `Authorization: Basic ...` | forwarded unchanged, `200` |
| `Authorization: Bearer ...` | `400 Bad Request` |
| no `Authorization` header | `500 Internal Server Error` |

## Example 4: forward a JWT

`jwt.useIncoming` forwards a JSON Web Token and checks that it has the shape of one.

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

Use Incoming Token and Secret key are the whole list for `jwt`. There is no static form, so a token the caller did not bring has to come from a Secret.
Now an opaque token on the same operation.

```bash
curl ... -H 'Authorization: Bearer opaque-token-123' "https://<gateway-host>/1.0.0/nano-authz/bearer/jwt"
```

```
HTTP/2 400

Bad Request
```

## Example 5: forward an opaque OAuth token

`oAuth2.useIncoming` is the same forward without the shape check.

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

The API Studio reference shows a third OAuth form, `oAuth2: token: <literal>`, which the Authorization Method list does not offer for the Nano Gateway. Use Incoming Token and Secret key are what you can pick.

## Example 6: strip the header

`anonymous` removes the header. The caller authenticated with a Basic credential, and the backend gets nothing.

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

- Each of `basic`, `oAuth2` and `jwt` offers Use Incoming and Secret key. `basic` adds Custom Credentials.
- `useIncoming` forwarded the caller's header unchanged under `basic`, `jwt` and `oAuth2`.
- `basic` built a Basic credential from a literal, from a caller's `X-Api-Key` header, and from any other expression the assembly could evaluate, including `$variable`.
- The password came from a catalog property written `$(svcPortalPassword)`, because publish validation rejects a literal one.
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
- The Secret key method is documented here from the reference and the API Studio form, not from a publish. I did not run it, so the data keys it reads and the namespace it needs are unverified on my side.
- The `$variable` and catalog property forms in the static credential section are checked against the supported function list, not against a capture. Only the literal and the request header were run end to end.
