---
layout: post
date: 2026-12-16 00:00:00
categories: APIConnect
title: "Control flow policies in API Studio for the DataPower Nano Gateway: If, Throw, Return, Try, Or and Block"
author: ["ChrisPhillips", "IBMBob", "VigneshLoganathan"]
description: "Worked examples of the DataPower Nano Gateway control flow policies in IBM API Studio, with the code view YAML and the real response: If, Throw with a custom status, Return, Try with catch and finally, Block, and the Or policy that API Studio does not support."
tags: [APIConnect, NanoGateway, DataPower, APIStudio, If, Throw, Return, Try, Or, Block]
draft: true
sitemap: false
scheduled: 2026-12-16
---

Six policies decide what happens when an assembly is not a straight line: `If`, `Throw`, `Return`, `Try`, `Or` and `Block`. Five of them run below against a real gateway, with the YAML from API Studio code view and the response that came back. `Or` is the exception: it is not supported in API Studio, so its section is reference material rather than a Studio walkthrough.

<!--more-->

The companion posts cover the switch policy, for choosing between several cases, and JSONata, where `$error` is the quick way to fail.

**Contents**

* TOC
{:toc}

## 1. The test project

One API Studio project, one API called `nano-flow`, one operation per policy. There is no backend. A `set` policy builds each response.

`ExtractIdentity`, `Authenticate` and `Authorize` check client credentials, then an `OperationSwitch` sends each operation to its own policies.

Every call goes to the published product URL with the client credentials of a subscribed application:

```bash
curl -s \
  -H "X-IBM-Client-Id: <client-id>" \
  -H "X-IBM-Client-Secret: <client-secret>" \
  "https://<product>-<catalog>-<org>.nanogw.<ingress-domain>/1.0.0/nano-flow/guard/if"
```

Which policy for which job:

| Need | Policy | What the caller sees |
|---|---|---|
| Run a block when a condition holds | `If` | Nothing. The block is skipped |
| Fail with a status and body you choose | `Throw` | That status and body |
| Stop early with a success | `Return` | The response built so far |
| Recover from a failure | `Try` | The response from the `catch` block |
| Try a second option | `Or` — not supported in API Studio | The first option that succeeds |
| Reject an attacker | `Block` | `403`, no backend call |

## 2. Example 1: If

`If` has a JSONata `condition` and an `execute` list that runs when it is true. There is no else. For two branches use `switch`.

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-if-guard
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $exists($header('request', 'X-Mode'))
  execute:
    - $ref: nanogw-policy-samples:nano-flow-set-guard:1.0.0
```

The policy in the block copies the `X-Mode` header into a new `X-Guard-Mode` request header:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-set-guard
  namespace: nanogw-policy-samples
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
    headerName: X-Guard-Mode
    value: $header('request', 'X-Mode')
```

A second `set` after the `If` builds the response and reports whether the block ran:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-set-guard-response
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
        "mode": $header('request', 'X-Mode'),
        "guarded": $exists($header('request', 'X-Guard-Mode')),
        "assemblies": "if condition true -> block executed"
      }
```

With the header:

```bash
curl ... -H 'X-Mode: strict' "https://<gateway-host>/1.0.0/nano-flow/guard/if"
```

```
HTTP/2 200

{"mode":"strict","guarded":true,"assemblies":"if condition true -> block executed"}
```

Without it:

```
HTTP/2 200

{"guarded":false,"assemblies":"if condition true -> block executed"}
```

The condition was false, so the block did not run and `guarded` is `false`. Nothing failed. The `set` after the `If` ran regardless, which is why the static text `assemblies` is still there and is now wrong. A skipped `If` raises no error and anything after it still runs.

## 3. Example 2: Throw

`Throw` ends the assembly with an error you define. `CustomError` takes a status and a message. The message becomes the response body.

Custom errors are one choice. `Throw` also supports the built-in error types — `BadRequestError`, `ConnectionError`, `LimitExceededError` and `ValidationError` — alongside `CustomError`. `ConnectionError` appears again in the `Or` example below.

```yaml
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-throw-amount
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    CustomError:
      message: amount must be greater than zero
      messageType: plain
      status: 422
```

An `If` on the parsed body decides whether to throw:

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-if-amount
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $exists($body('request').amount) and $number($body('request').amount) < 0
  execute:
    - $ref: nanogw-policy-samples:nano-flow-throw-amount:1.0.0
```

The operation runs a `parse` policy first, then this `If`, then a `set` that answers when the amount is fine.

```bash
curl ... -X POST -H 'Content-Type: application/json' -d '{"amount":-5}' \
  "https://<gateway-host>/1.0.0/nano-flow/error/custom"
```

```
HTTP/2 422

amount must be greater than zero
```

With `{"amount":10}`:

```
HTTP/2 200

{"amount":10,"accepted":true}
```

`messageType: plain` sent the string as the body, not JSON. This is what `Throw` gives you that `$error` does not. `$error` always returned a plain `500` in the JSONata post.

## 4. Example 3: Return

`Return` ends the assembly with a success at the point it runs. Anything after it is skipped, including the policy that would have produced the normal response.

```yaml
kind: If
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-if-skip
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  condition: $queryParameter('request', 'skip') = 'true'
  execute:
    - $ref: nanogw-policy-samples:nano-flow-set-early:1.0.0
    - $ref: nanogw-policy-samples:nano-flow-return:1.0.0
```

```yaml
kind: Return
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-return
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  level: 2
```

After the `If` comes the normal response:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-set-normal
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
      { "path": "normal", "tail": "reached" }
```

```bash
curl ... "https://<gateway-host>/1.0.0/nano-flow/flow/early-return?skip=true"
```

```
HTTP/2 200

{"path":"short-circuit","tail":"not reached"}
```

Without `skip`:

```
{"path":"normal","tail":"reached"}
```

With `skip=true` the first `set` wrote its body, `Return` stopped the assembly and the normal `set` never ran. This is how a cache hit, a health probe or a deprecation notice answers without going further.

The `level` property tells the gateway how many nested execution blocks or scopes to exit when the `Return` fires. `level: 2` was used here, with the `Return` sitting inside an `If` inside the operation switch case, and it ended the whole request. `level: -1` exits all of them, however deeply nested the `Return` sits, so it is the safe choice when you do not want to count scopes.

This is how a cache hit, a health probe or a deprecation notice answers without going further.

## 5. Example 4: Try, catch and finally

`Try` runs `execute`. If a policy in it fails, the matching `catch` block runs. `finally` runs either way.

```yaml
kind: Try
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-try-recover
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  execute:
    - $ref: nanogw-policy-samples:nano-flow-throw-unavailable:1.0.0
  catch:
    - errors:
        - CustomError
      execute:
        - $ref: nanogw-policy-samples:nano-flow-set-recovered:1.0.0
  finally:
    - $ref: nanogw-policy-samples:nano-flow-set-finally-header:1.0.0
```

The `execute` block throws a `CustomError` with status `503`. The `catch` block writes the recovery response. The `finally` block sets a request header so a later policy can prove it ran:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-set-finally-header
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  messageHeader:
    messageName: request
    action: set
    headerName: X-Finally
    value: 'ran'
```

A last `set` builds the final response and reads the header back:

```yaml
kind: Set
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-set-finally-report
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
        "recovered": true,
        "caught": "CustomError",
        "finallyRan": $exists($header('request', 'X-Finally'))
      }
```

```
HTTP/2 200

{"recovered":true,"caught":"CustomError","finallyRan":true}
```

The caller got `200`, not the `503`. `errors` lists the error types to handle, and it can list several. A `catch` that listens for `NotFoundError`, `ForbiddenError` and `CustomError` runs when any one of them is thrown:

```yaml
catch:
  - errors:
      - NotFoundError
      - ForbiddenError
      - CustomError
    execute:
      - $ref: nanogw-policy-samples:nano-flow-set-recovered:1.0.0
```

I used the `finally` block for bookkeeping only.

## 6. Example 5: Or (not supported in API Studio)

The `Or` policy is not supported in API Studio. There is no `Or` in the policy palette and no form for it, so it cannot be built the way the other policies in this post were. The YAML below is the policy shape, for reference: `Or` runs its options in order and keeps the first one that does not fail. Each option is a list of policies, so an option can be a small assembly.

```yaml
kind: Or
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-or-fallback
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  options:
    - - $ref: 'nanogw-policy-samples:nano-flow-throw-primary:1.0.0'
    - - $ref: 'nanogw-policy-samples:nano-flow-set-fallback:1.0.0'
```

The first option throws a `ConnectionError`:

```yaml
kind: Throw
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-throw-primary
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  error:
    ConnectionError:
      cause: primary source unavailable
      causeType: plain
```

The second option is a `set` that answers:

```
HTTP/2 200

{"source":"fallback","attempts":2}
```

The `source` and `attempts` values are written by the second `set`. `Or` does not tell you which option won. Record that in the options themselves if you need it.

Use `Or` to choose between equivalent sources, like two backends. Until API Studio supports it, `Try` is the in-Studio answer when a policy might fail: catch the error and serve the alternative from the `catch` block.

## 7. Example 6: Block

`Block` filters traffic before it reaches your policies. It can match on `ip`, `header`, `queryParam` or `cookie`, and each filter can be an `allowList` or a `denyList`.

```yaml
kind: Block
apiVersion: api.ibm.com/v1
metadata:
  name: nano-flow-block-attack
  namespace: nanogw-policy-samples
  version: '1.0.0'
  tags: []
  labels:
    gatewayTypes:
      - nano
spec:
  header:
    denyList:
      - name: X-Attack
        value: '1'
```

The `Block` is first in the sequence, and a `set` that builds the allowed response follows it:

```bash
curl ... -H 'X-Attack: 1' "https://<gateway-host>/1.0.0/nano-flow/security/block"
```

```
HTTP/2 403

Forbidden
```

A normal request:

```
HTTP/2 200

{"allowed":true,"note":"no attack signature present"}
```

The attacker gets a bare `Forbidden`. There is no JSON body and nothing to say which rule matched. The backend is never reached. `Block` only protects what comes after it in the sequence, so put it first.

The example denies one header value. The same choice of list applies across IPs, headers, query parameters and cookies: an `allowList` is positive security, only the listed values pass, while a `denyList` is negative security, the listed values are rejected and everything else passes.

## Summary

- `If` has no else. A skipped block raises no error and anything after it still runs.
- `Throw` gives the client a specific status and body, with custom or built-in error types. `Return` ends the assembly with a success, and `level` sets how many scopes it exits, `-1` for all of them.
- `Try` handles a failure, and one `catch` can listen for several error types. `Or` takes the first option that works, but it is not supported in API Studio.
- `Block` filters ip, header, queryParam or cookie, as an allowlist or a denylist. Put it first in the sequence.

## The code

All eleven policy sample APIs are on GitHub in
[ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples); this one's resources are
the `nano-flow*.yml` files in the `nanogw-policy-samples` project folder. The
[releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

## Limitations and Notes

- Tested on a DataPower Nano Gateway with the API Connect 12.1 documentation set. Check the version you run.
