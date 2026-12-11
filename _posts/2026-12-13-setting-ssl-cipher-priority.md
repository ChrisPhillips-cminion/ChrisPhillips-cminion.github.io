---
layout: post
date: 2026-12-13 00:00:00
categories: APIConnect
title: "Setting SSL Cipher Priority Order in API Connect"
author: [ "ChrisPhillips","PankajGirdhar","NickCoble"]
description: "There's no field for cipher order in API Manager, so it goes in a gateway extension. One JSON file plus a manifest, the three scopes that decide what it hits, and how to prove the gateway took it."
tags: [APIConnect, SSL, TLS, Security, Ciphers, DataPower, Gateway Extension, Cryptography]
---

There's no field for cipher order in API Manager, so the order has to go in a gateway extension, and the one I use is a single JSON file plus a manifest.

<!--more-->

A Gateway extension is made up of a manifest, and the files needed for the config work, which in this case is a single gwd_extension json file. The `gwd_extension` type was introduced in API Connect 10.5.0.5 and 10.5.4, and lets you customize the DataPower objects created by the API Connect Gateway Service using the same object names you see in API Manager. Each customization is just an array of standard DataPower CLI commands. For a full explanation of how these extensions and their scoping rules work, see Charles Coble's post [What is a gwd_extension?](https://community.ibm.com/community/user/blogs/charles-coble/2025/01/14/what-is-a-gwd-extension).

## 1. What the cipher order controls

The order decides which suites the gateway offers first. Whether that settles the negotiation depends on the peer, because anything with its own preference can pick a suite further down your list. What the order does guarantee is that nothing outside your list gets offered at all, and that's the part the compliance questions are actually about.

Keeping the list short is the point of doing this. Four suites you can name beat a default set you can't.

## 2. Write the extension file

The extension is one file, `gwd.ssl-cipher.json`, and it looks like this.

```json
{
   "tls-client":{
      "_global":{
         "profile":[
            "no ciphers",
            "no curves",
            "protocols TLSv1d2+TLSv1d3",
            "ciphers AES_256_GCM_SHA384",
            "ciphers AES_128_GCM_SHA256",
            "ciphers AES_128_CCM_SHA256",
            "ciphers AES_128_CCM_8_SHA256",
            "disable-renegotiation off",
            "curves secp256r1",
            "curves secp384r1"
         ]
      }
   }
}

```

## 3. Choose the scope

`"_global"` is the widest scope, and it's the one above. It applies the profile to every TLS client profile in the gateway service. Two narrower scopes exist, and both identify a profile by the name and version API Manager shows you, so `my-tls-profileV1.0.0` rather than the object's internal name.

| Scope | Applies to |
|-------|------------|
| `"_global"` | All TLS client profiles in the Gateway Service |
| `"_global"` → `"_instance"` | A **global instance**: every TLS profile with a matching name and version, regardless of which org or catalog it is in |
| `"_instance"` | A single TLS profile instance, in a specific provider organization and catalog |

Customizations are applied from least specific to most specific scope.

A global instance overrides every copy of a profile with that name and version, wherever it's used, whether that's in one org or twenty.

```json
{
   "tls-client":{
      "_global":{
         "_instance":{
            "x2020_x2020_tlsp-analytics-ingestion-defaultV1.0.0":{
               "profile":[
                  "no ciphers",
                  "ciphers AES_256_GCM_SHA384",
                  "ciphers AES_128_GCM_SHA256"
               ]
            }
         }
      }
   }
}
```

A single instance touches one profile in one org and one catalog, and nothing else.

```json
{
   "tls-client":{
      "_instance":{
         "my-org":{
            "my-catalog":{
               "my-tls-profileV1.0.0":{
                  "profile":[
                     "no ciphers",
                     "ciphers AES_256_GCM_SHA384",
                     "ciphers AES_128_GCM_SHA256"
                  ]
               }
            }
         }
      }
   }
}
```

That isn't the whole set, because `tls-client` objects also take `_organization._instance` and `_catalog`, plus an `@exclusive` attribute that stops a scope inheriting customizations from the broader ones. Charles Coble's post [What is a gwd_extension?](https://community.ibm.com/community/user/blogs/charles-coble/2025/01/14/what-is-a-gwd-extension) has the full list.

## 4. Read the profile lines

The lines run in order, and the first one resets the object. `"no ciphers"` drops whatever the gateway service configured, then each `ciphers` line adds one suite, and the order you add them in is the order they're offered. `"no curves"` does the same job for the elliptic curves before `secp256r1` and `secp384r1` go back in.

So the four suites in the sample are the only four this gateway will offer. AES_256_GCM_SHA384 is first and AES_128_CCM_8_SHA256 is last, and the rest sit between them in the order written. `protocols TLSv1d2+TLSv1d3` holds it to TLS 1.2 and 1.3, and `disable-renegotiation off` leaves renegotiation available. The profile object itself is documented [here](https://www.ibm.com/docs/en/datapower-gateway).

## 5. Write the manifest

The manifest names the file and tells API Connect what to do with it.

```json
{
	"extension": {
		"files": [
			{
				"filename": "gwd.ssl-cipher.json",
				"type": "gwd_extension",
				"deploy": "immediate"
			}
		]
	}
}
```

`deploy` is either `immediate` or `deferred`. Deferred waits for a restart of apic-gw-service, immediate applies when the extension loads. Anything more complex than one file needs more properties here, so if you already have a manifest, build on it rather than writing a second one.

## 6. Zip it and deploy

Put both files in one zip, which is your gateway extension, then load it through Cloud Manager against the API Gateway service.

![](/images/gwx.png)

## 7. Check that it took

Open the gateway domain in DataPower and look at the SSL client profile. The cipher list should match the extension, in the same order, with nothing added.

From outside, ask the endpoint what it can negotiate.

```bash
openssl s_client -connect your-api-endpoint:443 -tls1_2 -cipher 'ECDHE-RSA-AES256-GCM-SHA384'
```

If that handshake fails, the suite isn't in the list, which is the quickest proof that the extension applied. It fails for other reasons too, so read the handshake detail in the domain log before changing the file. The cipher names in the extension are DataPower's and the ones on the command line are OpenSSL's, which are listed [here](https://www.openssl.org/docs/man1.1.1/man1/ciphers.html), and they don't always look the same.

## Related posts

- [Reordering certificates in a DataPower valcred](/datapower/2026/12/12/reordering-certificates-datapower-valcred.html). The same ordering problem one layer down, where the truststore decides what's trusted rather than what's negotiated.
- [Configuring TLS Client Profiles in DataPower CLI](/datapower/2026/03/10/datapower-tls-client-profile-cli.html). The object these extension lines write to, done by hand.
- [Debugging SSL Connection Problems](/apiconnect/2019/09/25/APIConnectSSL.html). What to do when the handshake fails and the log isn't telling you why.
- [Global disabling of Certificate Expiry validation](/datapower/2022/10/19/DataPowerCertValidation.html). Certificates rather than ciphers, but the same short list of things that break a TLS connection.
