---
layout: post
date: 2026-12-13 00:00:00
categories: APIConnect
title: "Setting SSL Cipher Priority Order in API Connect"
author: [ "ChrisPhillips","PankajGirdhar","NickCoble"]
description: "Configure SSL/TLS cipher priority order in IBM API Connect using gateway extensions. Control cipher suite preferences, enforce security standards, and optimize TLS handshakes."
tags: [APIConnect, SSL, TLS, Security, Ciphers, DataPower, Gateway Extension, Cryptography]
draft: true
sitemap: false
scheduled: 2026-12-13
---

Configuring the SSL cipher priority order is a critical security requirement when API Connect needs to enforce specific cryptographic standards for TLS connections. This allows you to control which cipher suites are preferred during SSL/TLS handshakes with downstream services.

<!--more-->

This requires a gateway extension to configure, regardless of the form factor of your API Gateway. 

A Gateway extension is made up of a manifest, and the files needed for the config work. In this case it is a single gwd_extension json file. The `gwd_extension` type was introduced in API Connect 10.5.0.5 and 10.5.4, and lets you customize the DataPower objects created by the API Connect Gateway Service using the same object names you see in API Manager. Each customization is just an array of standard DataPower CLI commands. For a full explanation of how these extensions and their scoping rules work, see Charles Coble's post [What is a gwd_extension?](https://community.ibm.com/community/user/blogs/charles-coble/2025/01/14/what-is-a-gwd-extension).

## Understanding SSL Cipher Priority

The SSL cipher priority order determines which cipher suites are offered and preferred during TLS negotiation. By setting a specific priority order, you can:

- Enforce stronger encryption algorithms
- Disable weak or deprecated ciphers
- Comply with security policies and standards (PCI-DSS, FIPS, etc.)
- Optimize performance by prioritizing faster cipher suites
- Ensure compatibility with specific downstream systems

## Configuration Steps

### Step 1: Create the Gateway Extension File

**gwd.ssl-cipher.json**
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

### Understanding the Configuration

**Important:** The `"_global"` scope applies these settings to **ALL TLS client profiles** in the API Gateway. To target specific TLS client profiles instead, there are two options depending on your goal:

| Scope | Applies to |
|-------|------------|
| `"_global"` | All TLS client profiles in the Gateway Service |
| `"_global"` → `"_instance"` | A **global instance**: every TLS profile with a matching name and version, regardless of which org or catalog it is in |
| `"_instance"` | A single TLS profile instance, in a specific provider organization and catalog |

Customizations are applied from least specific to most specific scope, and the profile is always identified by its name and version as shown in API Manager (e.g. `my-tls-profileV1.0.0`).

**Example for a global instance** - overrides every instance of the `x2020_x2020_tlsp-analytics-ingestion-defaultV1.0.0` profile (matched by name and version), regardless of which org or catalog it is used in:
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

**Example for a single instance** - overrides only the `my-tls-profileV1.0.0` profile in the `my-org` provider organization and `my-catalog` catalog:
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

There are additional scopes available for `tls-client` objects (such as `_organization._instance` and `_catalog`), as well as an `@exclusive` attribute that stops a scope from inheriting customizations from broader scopes. See [What is a gwd_extension?](https://community.ibm.com/community/user/blogs/charles-coble/2025/01/14/what-is-a-gwd-extension) for the full details.

In the Step 1 sample we are overriding the SSL client configuration for every TLS client profile in the API Gateway. The configuration sets:

- **Protocols**: Both TLS 1.2 and TLS 1.3 are enabled
- **Cipher Priority Order**: The ciphers are listed in **strict priority order**. The gateway will:
  1. **Only offer the ciphers listed** (no other ciphers will be available)
  2. **Prefer ciphers in the order specified** (top to bottom)
  3. First cipher listed (AES_256_GCM_SHA384) has highest priority
  4. Last cipher listed (AES_128_CCM_8_SHA256) has lowest priority
- **Elliptic Curve Configuration**: Disables auto-negotiation and explicitly sets secp256r1 and secp384r1 curves in priority order

**Key Behavior:**
- `"no ciphers"` - Clears all existing cipher configurations
- `"ciphers AES_256_GCM_SHA384"` - Adds this cipher with highest priority
- Each subsequent `"ciphers"` line adds the cipher in descending priority order
- **Only the 4 ciphers listed will be available** - all others are disabled

### Step 2: Create the Manifest File

**manifest.json**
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

The sample manifest simply references the other file that we need in this sample. The `deploy` property can be set to `immediate` or `deferred`; deferred customizations are only applied when the apic-gw-service is restarted. If you are doing anything more complex then you may need to add additional properties here. It is recommended that you build on the existing one if you are already using one.

### Step 3: Package and Deploy

Then put both files into a zip and you have your gateway extension. This can be loaded via the Cloud Manager into an API Gateway service.

![](/images/gwx.png)
### Step 4: Verify Configuration

Now if you check in the DataPower you can see the SSL client cipher configuration is correctly set.   

You can verify the configuration by:

1. **Checking DataPower Configuration**:
   - Navigate to the API Gateway domain
   - Check the SSL Client Profile settings
   - Verify the cipher string matches your configuration

2. **Testing with OpenSSL**:
   ```bash
   openssl s_client -connect your-api-endpoint:443 -tls1_2 -cipher 'ECDHE-RSA-AES256-GCM-SHA384'
   ```

3. **Reviewing Connection Logs**:
   - Check DataPower logs for SSL handshake details
   - Verify the negotiated cipher suite matches your priority order


## Additional Resources

- [What is a gwd_extension? (Charles Coble, IBM Community)](https://community.ibm.com/community/user/blogs/charles-coble/2025/01/14/what-is-a-gwd-extension)
- [DataPower SSL Configuration Guide](https://www.ibm.com/docs/en/datapower-gateway)
- [OpenSSL Cipher Suite Names](https://www.openssl.org/docs/man1.1.1/man1/ciphers.html)

