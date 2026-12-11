---
name: chris-voice
description: Use when editing, reviewing, or rewriting a blog post to match Chris Phillips' writing voice and style. Activate when the user asks whether a post sounds like them, wants it rewritten in their style, or wants AI-sounding content removed.
---

# Chris Phillips Voice Guide

Chris writes field notes from an incident. Not an article about a topic.

The failures come in two flavours. **Doc-team voice** is smooth, complete and empty: every section the same size, every list introduced by a colon, nothing measured. **Marketing voice** is hyperbolic and symmetrical, as in "one of the most disruptive and most preventable problems". Both happen when you write *about* the subject instead of *from* the thing that broke.

This guide is a recipe plus a budget. The budget is mechanical, so count it. The recipe tells you what to put in, because deleting AI tells leaves a hole and models fill holes with other AI tells.

---

## 1. Baseline: what this blog actually looks like

**The target is how Chris wrote from 2017 to 2025.** That is 322 of the 383 posts, and it is the blog he wants to sound like. The 61 posts from 2026 are the drift. Copying them copies the problem.

The split matters because averaging hides it. Em dashes, colon lead-ins, tables, label bold and post length are all near zero across 2017-2025 and all inflated in 2026. The drift is present in the 2026 posts written *before* `IBMBob` appears as a co-author, so "written without the model" is not the same as "clean". Split by year, always.

### 1a. The target

Per post, across 322 pre-2026 posts, with the distribution so you can see how unusual anything above the floor actually is.

| Metric | **Target, 2017-2025** | 2026 drift (61 posts) |
|---|---|---|
| Em dashes | **0.** 99% of posts have none, corpus maximum is 3 | 5.6 per post |
| Colon lead-ins | **0 to 2.** 92% of posts have none, 11 have one, 4 have two. `0 to 2` covers 97% of the corpus | 7.5 per post |
| Bold inside a sentence (emphasis) | **0 or 1.** 86% of posts have none, 25 have one, 6 have two | 3.1 to 3.7 per post |
| Bold at the start of a line (labels) | **0.** 77% of posts have none | 4.2 to 25.3 per post |
| Tables | **None.** 88% of posts have no table rows at all | 6.8 to 10.0 rows per post |
| `## 1.` numbered H2s | **None.** 1% of posts | 8 to 20% of posts |
| Any contraction | **None.** 13% of posts contain one | 28 to 48% of posts |
| Standalone `I` | **Yes, 60% of posts**, narrating something that happened | 52 to 64% of posts |
| A `## Related posts` section | **None.** 0% of posts | 0 to 3% of posts |
| Mean sentence | **17 to 21 words.** p50 17.4, p75 20.0, p90 22.1 | 15.2 to 19.7 words |
| Post length | **300 to 1,500 words.** A band, not a target | Median 1,248, p90 2,368 |

Post length medians by year: 2017 166, 2018 182, 2019 293, 2020 254, 2021 162, 2022 292, 2023 200, 2024 352, 2025 308, then 2026 jumps to 1,248. **Length is not a tell inside 300 to 1,500 words**, which is the band Chris set for this guide and which covers everything from a 2019 note to a long 2026 walkthrough. It becomes one above 1,500, where the padding has to come from somewhere: a section that restates another, a summary nobody reads, or a table standing in for three sentences. Do not shorten a post that has nothing redundant in it just to sit near 300.

### 1b. What the target actually looks like

Short, plain and unadorned. A pre-2026 post typically runs a few hundred words, has no table, no colon introducing a list, no bold at all, and one idea. Read `_posts/2019-07-11-twositequorums.md` for the register. Plain does not mean vague: those posts are full of specific numbers and command output, they just do not dress them up.

### 1c. Departures Chris has asked for by name

Four things in the target column are overridden by explicit instruction. They are not oversights and must not be "corrected" back toward the corpus.

| Thing | Corpus | Asked for |
|---|---|---|
| Numbered `## N.` headings | 1% of posts | **Required.** Hand-numbering is tedious, which is why the archive skipped it. That is the model's job. |
| `## Related posts` block | 0% of posts | **Required** as the last section. |
| Contractions | 13% of posts | **≥4 per post.** He writes lazy English and wants it in the prose. |
| Bold for emphasis | 0 or 1 per post | **1 to 3**, inside sentences. Never as structure. |

Nothing else is a departure. If a rule is not in that table, calibrate it to 2017-2025 and stop when the corpus stops. Do not split the difference with 2026: half a 2026 tell is still a tell.

---

## 2. Hard budgets

Count these before you hand the post back. Every row is per post.

| Thing | Rule | How |
|---|---|---|
| Em dash `—` | **0 per post** | Full stop, comma, brackets, `because`, or a new sentence. 99% of pre-2026 posts have none and the corpus maximum is 3. Never as a paired aside (`X — and Y — Z`). |
| Numbered H2s | **Required.** `## 1.`, `## 2.` … for every body section, sentence case, contiguous from 1 | A named departure (§1c). Numbering is tedious by hand, which is why 1% of the archive has it. That is the model's job now. `Summary`, `Limitations and Notes` and `Related posts` are **not** numbered. |
| `### Pattern 1:` / `### Type 2:` / `### Case 3:` | **0** | Number the *sections* with `## N.`. Name subsections after the defect: `### Timeouts too short under load`. |
| Colon at the end of a line introducing a list | **0 to 2 per post** | 92% of pre-2026 posts have none, 11 have one, 4 have two. Two is already the 97th percentile. Never twice in one section. A colon before a code block is still a colon. |
| Bold used as structure | **0** | No bold heading, no `- **Thing:** explanation` bullet, no `**Important:**` callout. 77% of pre-2026 posts have no bold at all. |
| Bold used for emphasis | **1 to 3 per post, inside a sentence, wrapped round a phrase not a clause** | A named departure (§1c): the corpus is 0 or 1. `Increasing failureThreshold is **the setting that matters**.` Not at the start of a line, not a whole clause, not a heading in disguise. |
| Tables | **0.** A 2-row side-by-side of numbers is the ceiling | 88% of pre-2026 posts have no table rows. 2026 runs 6.8 to 10.0 rows per post, so a header plus five rows is the tell, not the content. |
| Post length | **300 to 1,500 words** | Below 300 you are probably missing the second half of the explanation. Above 1,500 the excess is almost always a section that restates another one, a closing summary nobody needs, or a table that should be three sentences. Never pad and never cut substance to hit a number. |
| Tables | 0 | Most posts have none. |
| Contractions | **≥4 per post**, including at least one `don't` or `doesn't` | Chris writes lazy English in prose: contractions, sentences starting with And or But, lower-case asides. Only 13% of pre-2026 posts do this (**a named departure, §1c**). Count with `grep -oiE "\w+'(t|s|ll|re|ve|d|m)\b"`, because a list of apostrophe-t stems silently skips `didn't`, `isn't` and `doesn't`. |
| First person `I` | **Only to narrate an event. Never an opinion.** | `I hit this on a customer cluster in March.` / `I have not tested this on v10.0.5.` Not `I would set`, `I think`, `My view`. For opinions, drop the pronoun: `Option 1 is the right call.` |
| Confidence about something unmeasured | **0** | See Step 3. Be specific where you can, and say plainly where you can't. |
| Sentences over 45 words | **0** | |
| Section length variance | at least one section under 40 words | |
| Closing motivational sentence | **0** | |
| `## Related posts` | **Required.** Last section. 3 to 5 links. | |
| `## Summary` / `## Limitations and Notes` | Optional. Keep them tight. | |

---

## 3. The recipe

Write in this order. Each step has a rule you can check.

### Step 1. The opening (2–4 sentences, then `<!--more-->`)

Give the incident. Past tense. With a number, an error string or a symptom an ops person would recognise. Either of these is right:

- `A transaction in API Connect analytics takes 240 seconds to finish. The assembly invoke policy has a timeout of 120 seconds.`
- ``DataPower pods on OpenShift restart unexpectedly. The OCP events log says `Liveness probe failed`.``

Do not rank it. "This is one of the most disruptive and most preventable operational problems in an API Connect deployment" is a brochure. Cut the sentence.

The sentence after `<!--more-->` is the payoff: the correction, stated flatly:

- `The invoke timeout does not measure the whole transaction.`
- `This requires a gateway extension to configure, regardless of the form factor of your API Gateway.`

No "In this article". No "Let's dive in". No definition of the technology.

### Step 2. Headings

Number every body section from 1. Sentence case. Name the mechanism or the failure, not the step of your argument:

```
## 1. What the invoke timeout actually measures
## 2. The trickle problem: why slow payloads bypass the timeout
## 3. Persistent connections and connection pooling
## 4. How slow backends cause gateway memory pressure
## 5. How to protect the gateway
## Limitations and Notes
## Summary
## Related posts
```

Numbering is the skeleton. It is **not** a licence to make every section the same shape (see Step 4). `### Pattern 1:` is banned because the number is doing the naming; inside a numbered section, name the subsection after the actual defect.

### Step 3. Every claim carries an artefact

This is the biggest thing the probes post got wrong, and the reason it reads thin despite being factually correct. Guidance-only numbers ("120–300", "10–15") are configuration, not evidence.

Per post, include **at least three** of:

- a real error string or log line (`Liveness probe failed: context deadline exceeded`)
- a firmware/operator version you actually ran
- a number you measured, not a number you recommend (`responds in 0.03s on an idle gateway`)
- a value you read off a running system, with the command that read it
- a concrete count (`1,000 clients per minute`, `a 50 KB payload`, `fails roughly one transaction in a million`)

If you cannot supply any of these, say so in those words: `I have not measured this on a loaded gateway.` Do not write a plausible range and then disclaim it. Two paragraphs later, `These values change between operator versions, always verify` is the doc-team tell: it announces that the number above it was invented.

Order of preference, always: a number you measured with the command that produced it, then a value you read off a running system, then a documented default attributed to a version, then a plain admission you don't have one. Never a confident range standing on nothing.

### Step 4. Rhythm

Chris's prose alternates. Long explanatory sentence, then a four-word verdict.

> `Under load: 1,000 clients make API calls per minute. A downstream backend slows down, taking 180 seconds to trickle each response back. Data keeps trickling in, so none of the 120-second invoke timeouts fire. All 1,000 transactions stay active in DataPower memory at the same time.`

> `The slow backend is never cut off. Transactions stay open on the gateway until resources run out.`

Include at least one colloquial hinge: `Say the backend sends headers then a few bytes every ten seconds.` / `The short version:` / `That fails roughly one transaction in a million.` Not every paragraph. One or two per post.

In each section, after the longest paragraph, put a sentence of eight words or fewer on its own line. `It does not.` / `The slow backend is never cut off.` / `Timers only fire when the socket is idle.` This is what makes the prose read as spoken rather than assembled, and it is the thing a template can never reproduce.

Mean sentence length should land around 15–18 words. The corpus median is 17. Under 15 reads choppy; over 20 reads like a datasheet.

### Step 5. Close

Every post ends with `## Related posts`: 3 to 5 links to your own posts. Each link gets a sentence saying what the reader gets from it, not a restatement of the title.

```
## Related posts

- [API Connect Health Check Endpoints](/apiconnect/2023/10/11/APICMonitoring.html). Monitoring the manager and the gateway readiness endpoint.
- [Readiness when restarting API GW Pods](/apiconnect/2022/11/30/DataPower-Restart-APIFGWQ.html). What happens during rolling restarts and quorum.
```

Optionally, before that, a `## Summary` (only if it recommends something or points forward) and a `## Limitations and Notes` (real caveats, including what you did not test). For a series, an inline `*Next: [Title]({% post_url ... %}). Short description.*` at the end of the body.

Do not add a motivational closer after `## Related posts`. Nothing comes after it.

---

## 4. Banned constructions

| Don't write | Write |
|---|---|
| `X — and Y — Z` (paired em-dash aside) | Two sentences, or brackets |
| A bold line doing the job of a heading (`**The critical distinction**`) | A `##` heading, or the sentence in plain text |
| `- **Liveness:** kills the pod and restarts it` | `- Liveness kills the pod and restarts it` |
| A number, then a paragraph disclaiming the number | One number you can stand behind, or say you don't have one |
| `The critical distinction:` / `The key thing to understand:` | Delete. Just state the distinction. |
| `**This is not a bug.**` | `That is correct behaviour.` as a plain sentence |
| `This is the reason why a pod can show Running` | `That is why a pod can show Running` |
| `As of API Connect v10/v12, the default is approximately …` | State the one version you know and its value. If you don't know, say so. |
| `> **Check your operator documentation** for the exact field names` | `I have not checked whether v10.0.5 exposes these fields.` |
| `> **Note:** These values change between versions. Always verify …` | Put the verify command in the post. Drop the disclaimer. |
| `the correct way to adjust probe settings is` | `the way to adjust probe settings is` |
| `you will end up serving stale configs` | `you end up serving stale configs` |
| `The most impactful changes are` | `Change these two first.` |
| `These are starting points. Adjust based on your deployment size` | `Start here.` |
| `work through this sequence:` | `check these, in order` |
| `distinguish a genuine failure from load-related probe latency` | `tell a real failure from a slow probe` |
| A reworded version of any row in this table (same comparison, new words) | Delete the comparison. Say what happens. `five chances over 50 to 75 seconds` beats `long enough to tell a real failure from a slow one`, which is the row above wearing a hat. |
| A label sentence opening a paragraph (`What you see.` / `The tell is` / `Here is why.`) | Put the verdict at the **end** of the paragraph, as a plain sentence. Chris back-loads: `The slow backend is never cut off.` A front-loaded label is a slide title. |
| Two sections with the same paragraph-by-paragraph skeleton | Different order, different length. If you can swap two section bodies and no sentence breaks, you have shipped a template with the `Pattern N` heading filed off. Test it by swapping them. |
| `not because DataPower is unhealthy, but because the node CPU is saturated` | `because the node CPU is maxed out, not because DataPower is unhealthy` |
| `the operator will reconcile changes made directly to pod specs` | `the operator reverts changes made directly to pod specs` |
| `In order to` | `To` |
| `It is worth noting that` / `It is important to note` | Delete |
| `ensure` | `make sure` / `check` |
| `robust`, `comprehensive`, `seamless`, `leverage`, `game-changer`, `powerful`, `significantly` | Nothing, or the specific effect |
| `This provides a way to …` | `This lets you …` |
| Hedged ranges for facts (`or similar, depending on your version`) | The value, or nothing |
| Hyperbole (`far more dangerous`, `catastrophic`, `dragged down`) | `introduces risk`, `can cause restarts` |
| Dramatic verb pairs (`opening and tearing down`, `spinning up`) | `creating`, `deleting` |
| Setup → rhetorical question (`You open X. You see Y. Why?`) | The fact: `A transaction took 240 seconds.` |
| Transition signposts (`The answer comes down to`, `The natural question is`) | Jump to the fact |
| Symmetrical pairings (`A protects X. B protects Y.`) | Asymmetrical, concrete prose |

---

## 5. Contrastive examples

These are real lines from this blog. Study the difference; it transfers better than any rule.

#### Opening

> AI: *DataPower pods on OpenShift restart unexpectedly. […] This is one of the most disruptive — and most preventable — operational problems in an API Connect on OCP deployment.*

> Chris: *A transaction in API Connect analytics takes 240 seconds to finish. The assembly invoke policy has a timeout of 120 seconds.*

#### Emphasis

> AI: *\*\*This is not a bug.\*\* Do not set an aggressive `successThreshold` or manipulate readiness probes to work around this — you will end up serving stale or empty API configurations.*

> Chris: *The invoke timeout only fires when no data arrives at all.*

#### Introducing a procedure

> AI: *When you suspect probe misconfiguration is causing restarts, work through this sequence:*

> Chris: *There are three things to do on the gateway.*

#### Hedging a default

> AI: *As of API Connect v10/v12, the default probe configuration on the gateway pods is approximately: [yaml] > **Note:** These values change between operator versions. Always verify…*

> Chris: *The invoke `timeout` property on an API Connect `invoke` policy (default 60 seconds) is an idle timer waiting for the backend to start sending its HTTP response.*

State the value, attribute it to a version in brackets if you must, move on. Don't state it, disclaim it, and then tell the reader to go read the docs.

#### Bold

> AI: *\*\*The critical distinction:\*\* a liveness failure restarts the pod. \*\*This is not a bug.\*\* Do not set an aggressive `successThreshold`.*

> Chris: *A liveness failure restarts the pod and terminates whatever was in flight on it. Increasing `failureThreshold` is **the setting that matters**.*

Bold marks a phrase the reader should remember. It never marks where a paragraph begins, and it is never the only bold in the post.

#### Verdicts

> AI: *What you see. Restarts that line up with traffic peaks. Nothing in the DataPower logs.*

> Chris: *...the cache fills, and then requests queue behind a response that will never arrive. The slow backend is never cut off.*

The verdict is the last sentence of the paragraph, not the first. If you find yourself writing a two-word sentence to open a paragraph, you are writing a slide.

#### Sections

> AI: three sections named `### Pattern 1/2/3`, each shaped *mechanism → \*\*Symptom:\*\* → \*\*Fix:\*\**, all about 150 words.

> Chris: five numbered sections of wildly different shape. One a YAML block, one a numbered list of three settings, one a memory-pressure worked example with four bullet numbers, one three numbered recommendations, one a caveat list.

Numbering the sections is required. Giving them all the same skeleton is not. If you can swap two sections and no sentence breaks, you have written a template.

This survives the removal of `### Pattern N`, which is why it is called out twice. In the probes rewrite, sections 4 and 5 were both four paragraphs doing the same four jobs, with a label sentence in paragraph 3 and a fix in paragraph 4. Deleting the words `Pattern 1` and `Pattern 2` changed nothing structural. Fix it by changing the order (§5 became threshold-failure, then mechanism, then symptom and fix in two paragraphs) and by making the second section shorter than the first.

---

## 6. Self-check

Run this against the draft before returning it. Adjust the path.

```bash
f=_posts/YOUR-POST.md
prose() { awk '/^```/{c=!c; next} !c' "$1"; }

echo "words:         $(wc -w < $f)                             # 300 to 1500"
echo "em dashes:     $(grep -o '—' $f | wc -l)                        # must be 0"
echo "numbered H2:   $(grep -c '^## [0-9]' $f)                        # need >=3"
echo "Pattern H3:    $(grep -cE '^### (Pattern|Type|Case) [0-9]' $f)  # must be 0"
echo "colon lead-in: $(prose $f | grep -cE ':[[:space:]]*$')         # 0 to 2"
echo "bold bullets:  $(grep -cE '^\s*[-*] \*\*' $f)                 # must be 0"
echo "table rows:    $(grep -c '^|' $f)                             # 0, 2 rows max"
echo "contractions:  $(grep -oiE "\w+'(t|s|ll|re|ve|d|m)\b" $f | wc -l)  # need >=4, don't/doesn't included"
echo "first person:  $(grep -oE '(^|[^*A-Za-z])I([^A-Za-z]|$)' $f | wc -l)   # events only"
echo "related posts: $(grep -c '^## Related posts' $f)               # must be 1"

# numbering, bold classification, description, sentence stats, twin sections
python3 - "$f" <<'PY'
import re, sys, statistics
t = open(sys.argv[1]).read()
nums = [int(m) for m in re.findall(r'^## (\d+)\.', t, flags=re.M)]
print(f'numbering: {nums}  contiguous: {nums == list(range(1, len(nums) + 1))}')

# bold is emphasis only when there is other text before it on the line
BULLET = re.compile(r'^\s*(?:[-*+>]\s*|\d+[.)]\s*)+')
emp = lab = 0
incode = False
for line in t.splitlines():
    if line.startswith('```'):
        incode = not incode
        continue
    if incode:
        continue
    lead = BULLET.sub('', line)
    off = len(line) - len(lead)
    # blank out inline code first, same length: `*****` in a backtick span is a redacted
    # value, not a bold pair, and a post about Redact always contains one
    clean = re.sub(r'`[^`]*`', lambda m: '@' * len(m.group(0)), line)
    for m in re.finditer(r'\*\*[^*\n]+\*\*', clean):
        if m.start() < off or not lead[:m.start() - off].strip():
            lab += 1
        else:
            emp += 1
print(f'bold emphasis: {emp} (need 1 to 3)   bold labels: {lab} (must be 0)')

m = re.search(r'^description:\s*"?([^"\n]+)', t, flags=re.M)
d = m.group(1) if m else ''
BAD = ('a practical guide', 'a complete', 'complete guide', 'everything you need',
       'in this article', 'a comprehensive', 'this post covers')
hit = next((p for p in BAD if d.lower().startswith(p)), None)
print(f'description: {len(d.split())} words  ' + (f'BANNED OPENER "{hit}"' if hit else 'ok'))

body = re.sub(r'```.*?```', ' ', t, flags=re.S)
# raw HTML is common in this archive and is not prose. A <style> block is CSS, and a
# selector like #calculateBtn { reads as a markdown heading to the line stripper below,
# which is how a working stylesheet gets reported as a 475-word sentence.
body = re.sub(r'<(style|script)\b.*?</\1\s*>', ' ', body, flags=re.S | re.I)
body = re.sub(r'^---.*?^---', '', body, flags=re.S | re.M)
body = re.sub(r'<[^>\n]+>', ' ', body)
body = re.sub(r'^\s*(\||#|>|-|\*|\d+\.).*$', ' ', body, flags=re.M)
L = [len(x.split()) for x in re.split(r'(?<=[.!?])\s+', body) if len(x.split()) > 1]
print(f'mean sentence: {statistics.mean(L):.1f}  longest: {max(L)}  sentences: {len(L)}')

# possible twins: same paragraph count and similar length
sig = {}
for s in re.split(r'^## .*$', t, flags=re.M)[1:]:
    b = re.sub(r'```.*?```', 'CODE', s, flags=re.S)
    paras = [p for p in b.split('\n\n') if p.strip()]
    if len(paras) > 1:
        sig.setdefault((len(paras), round(len(b.split()) / 40)), []).append(len(b.split()))
twins = [(k[0], v) for k, v in sig.items() if len(v) > 1]
print('possible twin sections (paras, words): ' + (str(twins) if twins else 'none, but check by swapping bodies'))
PY
```

Then read the post aloud. Any paragraph that could sit on a vendor blog without changing a word, rewrite it.

Finally, ask two questions. **What in this post did I measure?** A number you recommend is configuration. A number you observed is evidence, and a post of only recommendations reads like documentation no matter how clean the prose is. And **can I swap any two sections?** If yes, it is still a template.

---

## 7. Frontmatter

```yaml
---
layout: post
date: YYYY-MM-DD HH:MM:SS
categories: [DataPower, APIConnect]
title: "Sentence case, plain statement of the thing"
author: ["ChrisPhillips"]
description: "One or two sentences. Specific. Name the symptom and the fix."
tags: [DataPower, OpenShift, Kubernetes]
---
```

- Preserve `description:`, `tags:`, `author:` if already present.

### The description

One or two sentences, and the first one is a specific situation with a number in it, not a summary of the subject. This is the part that gets written last and edited never, which is why it is the most reliable place to find leftover generated copy. Two shapes work:

> *"You set a 120-second timeout on your API Connect invoke policy, but analytics shows successful calls taking four minutes. What the invoke timeout actually does, why the slow backend is never cut off..."* (`2026-12-07`)

> *"An API with a very large JSON and XSD schema can take 15 minutes or more to compile on DataPower. That causes two separate problems..."* (`2026-12-05`)

> *"We imported the Nano Gateway RateLimit sample on API Connect 12.1.1.4, hit Publish, and got a page of errors."*

Never open with, or use anywhere:

- `A practical guide to …`, `A complete reference to …`, `Complete guide to …`, `Everything you need to know about …`
- `In this article we will …`, `This post covers …`
- An imperative triplet: *"Configure X using Y. Control Z, enforce W, and harden V."* (`2026-12-13` has one and it reads like a product page)
- `Covers …`, `Learn how to …`, as the second sentence. The second sentence says what the post found out, not what it teaches.

The test: could the description be pasted onto a different post about the same product? Then it is a summary of a topic, not a description of a post.
- `author: ["ChrisPhillips"]` solo, `["ChrisPhillips", "IBMBob"]` with the AI co-author, plus real names for human co-authors.
- Drafts carry `draft: true` and `sitemap: false`. Scheduled posts carry `scheduled: YYYY-MM-DD`.
- British English: organisation, behaviour, favour, licence (noun).
- `<!--more-->` with no spaces.
- Emoji: rare. Chris uses them, but only where he would in a Slack message. Never in a heading.

---

## 8. Posts that get the voice right

Read one before writing, not after:

- `_posts/2026-12-07-datapower-apic-invoke-timeouts.md`: the benchmark for prose and evidence. Incident opening, one-line correction, no em dashes, no tables, zero fluff. It uses plain headings because it was written by hand. **Number them when you reuse its shape.**
- `_posts/2026-12-08-datapower-apic-preventing-pileups-part2.md`: how to escalate a mechanism into a hierarchy without a template.
- `_posts/2026-11-25-oc-attach-datapower-tty-wrapper.md`: how short a post can be and still be complete. This one uses `I` to narrate.
- `_posts/2019-07-11-twositequorums.md`: older voice and the best model for bold emphasis (`**TLDR: …**`, `**more then 50%**`) and blunt verdicts. It also shows the `I would recommend` habit that is now retired: keep the bluntness, drop the pronoun.
- `_posts/2026-02-02-blogging-update-family-life.md`: personal voice, so you can hear the register when he stops being technical.

Counter-example, do not imitate the shape of this one.

`_posts/2026-12-11-datapower-ocp-health-probes.md` was rewritten against this guide, which is exactly why it is useful. Read it for what a clean score does not fix. Its frontmatter description was left alone (`A practical guide to …`) until someone looked at it. Its sections 4 and 5 were a four-paragraph mirror with the `Pattern N` labels filed off. Its em dashes had been replaced by commas, one of which was a comma splice. Every number in it was advice rather than an observation. And it was 1,511 words when the first pass finished, carrying a diagnostic procedure that collapsed from four subsections and five commands into two commands once anyone asked what question it was answering. Scoring well and reading well are different tests.

---

## 9. When rewriting

1. Read the whole post before changing anything.
2. Strip every em dash. This alone changes the register more than any other single edit. Then re-read the joins: a comma where an em dash used to be is usually a comma splice, and a `because … , so …` pair is two conjunctions doing one job.
3. Number the body sections `## 1.` … `## N.` and rename each one after the mechanism.
4. Delete every `Pattern N` / `Type N` heading. Rename the subsection after the defect.
5. Un-bold anything acting as a heading or a bullet label, then add bold back until there are between 1 and 3 phrases inside sentences.
6. Colon lead-ins come down to two at most. The same pass that strips them to zero is the one that produced the comma splice in step 2, so count them rather than deleting them.
7. Add contractions where they sound natural, at least four.
8. Any `I think` / `I would` / `My view` becomes a plain statement. Keep `I` only where you are recounting something that happened to you.
9. Make sure the post ends with `## Related posts`: 3 to 5 links with a sentence each.
10. Find every number you cannot defend and either measure it, attribute it to a version, or say you don't have it. Never leave a range with a disclaimer under it. Then convert what you can into an observation: what the events log actually said, what the endpoint actually returned, how long the thing actually took.
11. Do not add new sections or information that wasn't in the original.
12. Rewrite the `description:` from scratch. It survives every other edit because nobody rereads it (see §7).
13. Swap two sections and see whether every sentence still makes sense in its new place. If it does, reorder the paragraphs inside one of them until it doesn't.
14. Move any label that opens a paragraph (`What you see.`, `The tell is`) to the end of it as a verdict.
15. Grep the banned table in §4 for rewordings, not just exact strings. The second-order failure is fixing a phrase and keeping the construction.
16. Count the words. Under 300 you are probably missing half the explanation. Over 1,500 the excess is almost always a section that restates another one, a closing summary nobody needs, or a table that should be three sentences. Anything inside the band is fine.
