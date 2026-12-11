---
layout: post
date: 2026-12-20 00:00:00
categories: APIConnect
title: "QuickNote: a page of publish errors, and the setting that wasn't the problem"
author: ["ChrisPhillips", "RickyMoorhouse", "IBMBob"]
description: "We imported the Nano Gateway RateLimit sample on API Connect 12.1.1.4, hit Publish, and got a page of errors. The common thread looked like customPolicySchema_validation, which turned out to be a catalog setting rather than a policy. A quick note on reading publish errors all the way to the end."
tags: [APIConnect, NanoGateway, APIStudio, RateLimit, Troubleshooting]
draft: true
sitemap: false
scheduled: 2026-12-20
---

We have been working through my Nano Gateway policy samples on an API Connect 12.1.1.4 stack. We imported the RateLimit sample project, hit Publish, and got a page of errors back.

Full disclosure on my side: when I published that sample on my own stack, I checked it published. I didn't check it worked. So when the publish threw a wall of red, the sample was suspect number one.

We did the sensible things. Published again, watching the errors this time. Published with just the ratelimit product selected. Still a page of errors. And in amongst all of it, one token kept repeating: `customPolicySchema_validation`.

That looks exactly like a policy. It looks like something the sample might be dragging along with it. So the working theory became: there's a bug somewhere that's trying to publish `customPolicySchema_validation` every time.

Except, as we eventually noticed, it isn't mentioned anywhere in the project. Not in the sample, not in anything of ours. Something odd was going on.

<!--more-->

## 1. The penny drops

A little while later, we read the error message properly:

> We had misread the error. customPolicySchema_validation is where you turn off validation in the catalog settings. The actual complaint is operationSwitch does not conform to schema for policy operationSwitch:10.0.0. Which is what we got when adding an operation switch in the api through the UI.

There's a lot packed into that.

`customPolicySchema_validation` is a **catalog setting**, not a policy. It appears in the error text because the error is helpfully telling you where you could go to switch validation off. When every error on the page ends with the same helpful footer, the footer starts to look like the culprit.

The actual complaint was an `operationSwitch` that didn't conform to its schema (policy `operationSwitch:10.0.0`), and it came from an operation switch added through the API Studio UI, not from anything in the RateLimit sample.

The sample was innocent the whole time.

Read as written, the error told the complete story. It took a human to misread it. Once we went back and looked at what we'd actually configured, it was a quick fix. A very lazy rate limit policy later, we had exactly what we needed.

## 2. The lessons

1. Read the whole error. The setting name in the "you can disable this validation at…" footer isn't the complaint, it's the escape hatch.
2. Repetition isn't causation. When you skim a page of errors, whatever token repeats most looks like the common cause, and often it's just boilerplate appended to every line.
3. Believe the error when it names something that isn't there. The moment we established `customPolicySchema_validation` wasn't mentioned anywhere in the project was the moment the theory broke. That's not "something odd going on", that's the clue.

## 3. The samples

If you want to try the same thing on your own stack, the sample that started all this is in [ChrisPhillips-cminion/nanogw-policy-samples](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples), where the ratelimit resources are the `nano-ratelimit*.yml` files, and the [releases](https://github.com/ChrisPhillips-cminion/nanogw-policy-samples/releases) carry a ready-to-publish `apic build` archive.

The full set of RateLimit variations is in [the RateLimit worked examples]({% post_url 2026-12-09-apic-studio-nano-gateway-ratelimit-policy-examples %}), and if you're adding operation switches, [the switch policy worked examples]({% post_url 2026-12-17-apic-studio-nano-gateway-switch-policy-examples %}) show the YAML that the code view gives you.

And if you ever get a page of publish errors in API Studio: read past the footer. The complaint is in there.

## Related posts

- [The RateLimit policy in API Studio](/apiconnect/2026/12/09/apic-studio-nano-gateway-ratelimit-policy-examples.html). The sample that started this, and the variations it ships with.
- [A claims first notice of loss API on the Nano Gateway](/apiconnect/2026/12/14/apic-studio-nano-gateway-usecase-claims.html). A sample project that publishes cleanly, if you want a baseline to compare against.
- [A market data API on the Nano Gateway](/apiconnect/2026/12/10/apic-studio-nano-gateway-usecase-market-data.html). The other use case in this series, and the one whose failover assertions pass.
