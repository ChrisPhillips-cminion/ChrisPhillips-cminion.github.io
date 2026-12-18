---
layout: post
date: 2026-12-29 00:00:00
categories: APIConnect
title: "30 minutes to 600ms: the DataPower v11 JSON Schema compiler, and the line that switches it on"
author: ["ChrisPhillips", "AdityaPhatak"]
description: "DataPower v11 ships a new JSON Schema compiler, and on an API whose schemas took 30 minutes to compile we measured the new compiler at 600 milliseconds. That removes the publish outage and the restart penalty in one move. It is switched on by the API definition rather than by gateway configuration: move the API to OpenAPI 3.1 and set jsonSchemaDialect to the JSON Schema 2020-12 URI. The IBM documentation tells you to use http:// in that URI and warns that https:// fails validation; that note is wrong — https:// is the form that works."
tags: [APIConnect, DataPower, DataPowerv11, OpenAPI, OpenAPI31, JSONSchema, Schema, Validate, Performance, DR]
draft: true
sitemap: false
scheduled: 2026-12-29
---

In [Publishing an API with a 15-minute schema compile]({% post_url 2026-12-05-apic-large-schema-replace-migration %}) we described living with an API whose schemas take so long to compile on DataPower that publishing costs you an outage, and a pod restart costs you another one. That article ended with two workarounds: publish alongside and cut over with `products:replace`, and give the API its own gateway service so the blast radius stays small.

Those workarounds still work. But there is now a better answer. DataPower v11 ships a new JSON Schema compiler, and on an API we have been running, it took the compile from 30 minutes down to 600 milliseconds.

That is not a tuning improvement. That is three orders of magnitude, and it changes which of your design decisions still matter.

<!--more-->

## Recap: what the compile was costing you

The gateway compiles the schemas before the API can serve a single request. The compiled artifact lives in the DataPower cache, and that cache is wiped whenever a pod or an appliance restarts. With a 30-minute compile that gives you two separate problems:

| Problem | When it happens | Old workaround |
|---|---|---|
| Outage when publishing a schema change | Every schema change | Publish alongside, then `products:replace` |
| Slow recovery, wider blast radius | Pod restart, appliance restart, DR failover | Dedicated gateway service for the large API |

Both workarounds exist only because the compile is slow. Make the compile fast and both problems stop being problems.

## The new compiler

DataPower v11 includes a new compiler for JSON Schema 2020-12. Two things about how you get it are worth being clear about:

1. It is not a gateway configuration setting. There is no box to tick in the domain config and no knob in the API Connect CRs. The compiler is selected by the API definition itself.
2. It applies to JSON Schema 2020-12. Schemas in the older dialects — the draft 4 world that OpenAPI 3.0 uses — keep the old compile path. You do not get the new compiler by upgrading the gateway alone; you get it by moving the API to OpenAPI 3.1 with the right schema dialect.

That second point is why this article exists. The switch is one line in the OpenAPI document.

## The line that switches it on

The API needs to be OpenAPI 3.1, and it needs the `jsonSchemaDialect` property set to the JSON Schema 2020-12 URI, at the top level of the document:

```yaml
openapi: 3.1.0
info:
  title: My API
  version: 1.0.0
jsonSchemaDialect: https://json-schema.org/draft/2020-12/schema
```

The DataPower API Gateway honours the `jsonSchemaDialect` property automatically when it is specified in the OpenAPI definition. No gateway-side change, no republish of anything else, no new policy configuration.

***The IBM documentation is wrong about this URI.*** The OpenAPI 3.1 support page tells you to use `http://` in the `jsonSchemaDialect` URL and warns that validation fails if `https://` is used. That is not what happens: we ran the dialect as `https://json-schema.org/draft/2020-12/schema`, the gateway honoured it, and the new compiler did its work. `https://` is also the canonical form of the URI in the JSON Schema specification itself. Use `https://`, and if a validation error ever points you at the dialect line, do not start by hunting for a one-character typo — start by doubting the note in the docs.

You can validate the converted definition locally before you publish it:

```bash
apic validate --server local my-api.yaml
```

## Which policies benefit

The JSON schema version affects the policies that handle schemas: `gatewayscript`, `set-variable`, `switch`, `json-to-xml`, `xml-to-json`, `parse`, `xslt`, `map` and `validate`. If your 30 minutes was spent in a `validate` policy chewing through a large request or response schema — as ours was — that is exactly the path the new compiler replaces.

## What 600 milliseconds changes

Measure your own APIs rather than taking our numbers as a promise, but on the API we tested, the same schema that took 30 minutes to compile on the old path took 600 ms on the new one. Working through the two problems from the recap:

| Old workaround | Why it existed | With the new compiler |
|---|---|---|
| Publish alongside, then `products:replace` | The compile during publish was a 30-minute outage window | No longer needed for compile time. Still useful when you want a gradual consumer migration |
| Dedicated gateway service for the large API | A restart turned into a 30-minute wait for every API on the gateway service | No longer needed for compile time |
| Restart pods one at a time | Keep a compiled copy serving while its sibling pays the compile | Still good practice, but the penalty being avoided is now measured in milliseconds |

A 600 ms compile does not need a workaround. It does not need a deployment strategy built around it, and it does not need its own gateway pods. It is fast enough that the publish, the restart and the DR failover all stop being events you design around.

That last one is worth dwelling on. A DR failover to a cold gateway used to mean 30 minutes before the large API could serve a request, which for some recovery objectives is the difference between meeting the objective and not. With the new compiler, the cold-start compile is effectively free.

## Before you convert: check the OpenAPI 3.1 limitations

OpenAPI 3.1 support in API Connect comes with limitations, and you should check your API against them before converting. The ones most likely to bite an existing large-schema API:

* The `servers` array cannot contain more than one server, and the `url` entry cannot contain `variables`.
* External references (`$ref` pointing to other files) are not supported. If your giant schema is currently spread across files that get bundled at build time, make sure the bundled definition is what you publish.
* There is no support for callbacks or links, and APIs containing them will not be published.
* The OpenID Connect (OIDC) security scheme is not supported, and cookies in an API key are not supported.
* `allowEmptyValue` and `allowReserved` are not supported.
* Path items defined in `components.pathItems` will not work if the product plan sets limits on the API path or operation.
* Converting a WSDL-defined SOAP service into an OpenAPI 3.1 API is not supported.

Some of the gateway-enforced limitations can be suppressed so the API will publish, by setting a property under `x-ibm-configuration`:

```yaml
x-ibm-configuration:
  compatibility:
    suppress-limitation-errors: true
```

Note what that does and does not do: it disables the error messages so the API can be published. It does not make the underlying construct work. Use it only when you know the limitation does not affect your traffic.

The user interface has its own gaps: some parts of OpenAPI 3.1 are not supported in the API editor and need the source view, and referencing a request body component from an operation needs to be done in the source directly. Validation errors found locally appear in the editor header almost immediately; errors that only the API Manager backend can find appear when you save.

You do not have to convert everything at once. A Product can contain any combination of OpenAPI 2.0, 3.0 and 3.1 APIs, so convert the API with the 30-minute compile first and leave the rest alone until you need them.

## Gateway support

| Gateway type | OpenAPI 3.1 | Notes |
|---|---|---|
| DataPower API Gateway | Yes | JSON Schema 2020-12 via `jsonSchemaDialect`. Honoured automatically. |
| DataPower Gateway (v5 compatible) | No | No OpenAPI 3.1 support at all. |
| DataPower Nano Gateway | Partial | Publishes OpenAPI 3.1 APIs with JSON Schema 2020-12, but the `jsonSchemaDialect` property itself is not supported, and `$dynamicAnchor` and `$dynamicRef` are not supported. Only the API key security scheme is supported. |

The v5 compatible line matters: if you are still publishing to a v5 compatible gateway, this whole article does not apply to you, because the OpenAPI 3.1 document will not publish there in the first place.

## Schema changes to expect going to 2020-12

Converting from OpenAPI 3.0 to 3.1 is mostly mechanical, but the schema objects are where the real changes are, because OpenAPI 3.1 aligns with JSON Schema 2020-12:

* `type` can be an array. The `nullable: true` keyword from 3.0 becomes `type: [string, null]`.
* Definitions live in `$defs` rather than `definitions`, and the 2020-12 vocabulary applies throughout.

The tooling you use to build the API definition needs to understand 3.1. `apic validate` does, and it is the cheapest way to find out what breaks before the gateway does.

## What this does not fix

Two honest caveats, both from the same root: the new compiler is for JSON Schema 2020-12.

1. **XSD is unchanged.** The API from the earlier article had JSON *and* XSD schemas, and if yours does too, the XSD part still compiles on the old path. If most of your 30 minutes is XSD rather than JSON Schema, this change fixes only part of it. Measure which part is which before you assume the whole problem is gone.
2. **Old dialects keep the old compiler.** An OpenAPI 3.0 API on a DataPower v11 gateway still compiles its schemas the slow way. The gateway being new is necessary but not sufficient; the API definition has to move too.

## Measure it yourself

The numbers in this article are from one API on one gateway. Yours will differ. Two measurements tell you everything:

1. **Publish time.** Time a republish of the API with the schema unchanged, before and after conversion. Ours went from just over 30 minutes to under a second.
2. **Cold start.** Restart a gateway pod and measure the time from pod ready to first successful request through the API. That gap is your compile, and it is the number your DR plan actually depends on.

If the before numbers on your API look like ours did, the conversion work is a afternoon well spent. If your compile is already a second, the conversion buys you correctness and the 2020-12 vocabulary, but not a dramatic speedup, and you should do it for those reasons instead.

## Summary

DataPower v11 ships a new JSON Schema compiler for JSON Schema 2020-12, and it is selected by the API definition rather than by gateway configuration: `openapi: 3.1.0` plus `jsonSchemaDialect: https://json-schema.org/draft/2020-12/schema` — `https://`, whatever the IBM doc page says about it. On our API the compile went from 30 minutes to 600 ms, which retires both workarounds from the earlier article: no more publish-alongside-and-replace dance for compile-time reasons, and no need for a dedicated gateway service to contain the restart blast radius. Check the OpenAPI 3.1 limitations first, remember that XSD and old dialects keep the old path, and measure your own before and after.

## References

* [OpenAPI 3.1 support in IBM API Connect](https://www.ibm.com/docs/en/api-connect/software/12.1.1?topic=cli-openapi-31-support-in-api-connect) — gateway support, the `jsonSchemaDialect` property, and the full limitations list. Note its instruction to use `http://` in the dialect URL: we found that `https://` works, and the docs' warning about `https://` failing validation does not hold.
* [Publishing an API with a 15-minute schema compile]({% post_url 2026-12-05-apic-large-schema-replace-migration %}) — the earlier article with the two workarounds this post retires.
* [JSON Schema 2020-12](https://json-schema.org/draft/2020-12/schema) — the specification the new dialect aligns to, and the source of the canonical `https://` dialect URI.

## Related posts

- [Publishing an API with a 15-minute schema compile]({% post_url 2026-12-05-apic-large-schema-replace-migration %}). The two workarounds — publish alongside and replace, and the dedicated gateway service — written when the compile was a problem you could only manage.
- [Kubernetes health probes: what they actually mean to API Connect and DataPower]({% post_url 2026-12-11-datapower-ocp-health-probes %}). The restart behaviour that used to turn a compile into an outage, and the probe defaults that make restarts more likely than they should be.
