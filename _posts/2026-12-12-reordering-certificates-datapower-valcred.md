---
layout: post
date: 2026-12-12 00:00:00
categories: DataPower
title: "Reordering certificates in a DataPower valcred"
author: ["ChrisPhillips"]
description: "The WebGUI won't reorder certificates inside a truststore, so you edit the domain config file, restart the domain and check the order survived. Also the CLI equivalent, and the ways this goes wrong after a restart."
tags: [DataPower, SSL, TLS, Certificates, ValCred, Truststore, Configuration, Security, Certificate Management]
---

The WebGUI will let you look at the certificates in a Validation Credentials object. It won't let you reorder them. That order lives in the domain config file, so changing it means editing that file and restarting the domain.

<!--more-->

## 1. What a valcred is

A Validation Credentials object, valcred for short, is a truststore that holds the certificates DataPower trusts when it validates a TLS peer. In the WebGUI it appears as "Truststore (validation credentials)" under Objects / Crypto configuration. IBM's crypto reference for the object is [here](https://www.ibm.com/docs/en/datapower-gateway/10.0.x?topic=configuration-crypto), and the certificate management pages are [here](https://www.ibm.com/docs/en/datapower-gateway/10.0.x?topic=certificates-managing).

## 2. When the order actually matters

The list is searched in order, and the first certificate that matches wins. If two entries could validate the same chain, the order decides which one does the validating.

I can't give you a rule for when that happens on your gateway, because it depends on whether your truststore holds more than one intermediate for the same subject. A valcred with a single chain in it has nothing to reorder, which is why most of them never need this. If yours does, the procedure below is the one I'd use.

## 3. Look at the current order

Start in the WebGUI so you have something to compare against later, then go to Objects / Crypto configuration, search for Truststore (validation credentials), and open the valcred. The path is the same in every version and it's in the [gateway documentation](https://www.ibm.com/docs/en/datapower-gateway).

![Searching for Truststore](/images/2026-03-24-valcred-search.png)
*Figure 1: Searching for Truststore (validation credentials) in the WebGUI*

![Truststore List](/images/2026-03-24-truststore-list.png)
*Figure 2: List of available truststore objects*

The Certificates section shows the entries and their order.

![ValCred Certificate List in WebGUI](/images/2026-03-24-valcred-webgui-before.png)
*Figure 3: Current certificate order in the valcred WebGUI*

Write the order down, because the example below is the one used through the rest of this post.

```
gwd_ca
gwd_cert
peering_ca
tls-server-profile-default_idcred_cert
```

## 4. Find the object in the config file

Go to Administration / Main, open File management, and browse to the config: directory. Your domain has a config file named after the domain, so `mydomain.cfg` for a domain called mydomain.

![File Management](/images/2026-03-24-file-management.png)
*Figure 4: Navigating to the config directory in File Management*

Open it and search for the valcred name, which gets you a block like this one, and the `certificate` lines are the ones that matter, in the order they appear.

```
valcred "test"
  certificate gwd_ca
  certificate gwd_cert
  certificate peering_ca
  certificate tls-server-profile-default_idcred_cert
  cert-validation-mode legacy
  use-crl
  no require-crl
  crldp ignore
  initial-policy-set "2.5.29.32.0"
  no explicit-policy
  check-dates
exit
```

![Config File Before](/images/2026-03-24-valcred-config-before.png)
*Figure 5: Original certificate order in the configuration file*

## 5. Reorder, restart, verify

Move the `certificate` lines into the sequence you want. Everything else in the block stays where it is. To put the idcred certificate first:

```
valcred "test"
  certificate tls-server-profile-default_idcred_cert
  certificate gwd_ca
  certificate gwd_cert
  certificate peering_ca
  cert-validation-mode legacy
  use-crl
  no require-crl
  crldp ignore
  initial-policy-set "2.5.29.32.0"
  no explicit-policy
  check-dates
exit
```

![Config File After](/images/2026-03-24-valcred-config-after.png)
*Figure 6: Reordered certificate configuration*

Save the file, then restart the domain. **The restart is the part that costs you**, because it drops every connection through that domain, so it goes in a maintenance window. The running configuration doesn't pick this up any other way.

Wait for the domain to come back, then go back to Objects / Crypto configuration, open the same valcred, and check the order.

![ValCred After Reorder](/images/2026-03-24-valcred-webgui-after.png)
*Figure 7: Verified new certificate order in the WebGUI*

What you should see:

```
tls-server-profile-default_idcred_cert
gwd_ca
gwd_cert
peering_ca
```

## 6. The same thing from the CLI

The CLI does it without the file manager, which is easier if you're already in a terminal. Remove the certificates first, then add them back in the order you want.

```bash
# Enter configuration mode
configure terminal

# Enter the domain
domain [domain-name]

# Modify the valcred
valcred "test"
  # Remove all certificates first
  no certificate gwd_ca
  no certificate gwd_cert
  no certificate peering_ca
  no certificate tls-server-profile-default_idcred_cert
  
  # Add them back in the desired order
  certificate tls-server-profile-default_idcred_cert
  certificate gwd_ca
  certificate gwd_cert
  certificate peering_ca
exit

# Save configuration
write memory

# Restart domain
restart domain [domain-name]
```

## 7. When the order comes back wrong

Four things cause it, and three of them look identical from the WebGUI.

The config was saved to a different domain than the one you restarted, and since DataPower keeps a config file per domain, editing the wrong one changes nothing.

The file has a syntax error in the block. The domain falls back to its last good configuration on restart, so the old order comes back and the log is the only place that tells you why.

The restart didn't finish, so check for configuration errors in the domain log before you conclude the edit failed.

The object is a different valcred than you think it is, usually an object with the same name in another domain. `valcred "test"` exists in every domain that defines one.

## Related posts

- [Global disabling of Certificate Expiry validation](/datapower/2022/10/19/DataPowerCertValidation.html). What happens to a gateway when individual certificates expire, which is the other certificate problem people hit in the same week.
- [DataPower webgui ssl server profile gives 'certificate unknown'](/apiconnect/2019/09/11/DPSSLERROR.html). A valcred in the wrong order looks a lot like this error, and this post is how I'd rule that out.
- [Configuring TLS Client Profiles in DataPower CLI](/datapower/2026/03/10/datapower-tls-client-profile-cli.html). The other half of a TLS profile, and the same CLI shape.
- [Setting SSL Cipher Priority Order in API Connect](/datapower/2026/12/13/setting-ssl-cipher-priority.html). Same idea one layer up, ordering what gets negotiated rather than what gets trusted.
