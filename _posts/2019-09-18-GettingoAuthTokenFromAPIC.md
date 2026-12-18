---
layout: post
date: 2019-09-18 01:00:00
categories: APIConnect
title: "Getting an OAuth Token to invoke the API Connect Rest interface"  
author: ["ChrisPhillips","sachinkj"]
---
When using the API Connect REST interface  you need to identify yourself with a bearer token. This guide quickly walks through the commands needed.


<!--more-->


### What do you needed
In order to get an access token you require the realm (identity provider) and a set of user credentials with the required permissions. This article assumes that you have a user with the correct permissions.



### Getting the realm (Identity Provider)

In order to programatically get the realm you need to do a GET on `/api/cloud/provider/identity-providers` or `/api/cloud/admin/identity-providers`. If you are wanting to run operations on the Cloud Manager you need use `admin` if you want to use the API Manager use `provider`.

*Curl Sample to get the provider Realms*

```bash
curl -k -H "Accept: application/json" https://<APIMHOST>/api/cloud/provider/identity-providers
```
This returns something similar to the below.
```json
{
    "total_results": 1,
    "results": [
        {
            "name": "default-idp-2",
            "title": "API Manager User Registry",
            "default": true,
            "registry_type": "lur"
        }
    ]
  }
```


*Please note that this only needs to be run once as the value will not change, unless you change the user registry.*

### Getting access token

To request a token you generate the following payload.
```json
{
  "username": "<username>",
  "password": "<password>",
  "realm": "<admin/provider>/<realm>",
  "client_id": "<client_id>",
  "client_secret": "<client_secret>",
  "grant_type": "password"
}
````
The `username` and `password` are the credentials for the user. The realm value is made up of the `realm` name prefixed with `provider` or `admin`. The `client_id` and the `client_secret` are at this time hard coded to a fixed value.
e.g.
```json
{
  "username": "chrisp",
  "password": "password",
  "realm": "provider/default-idp-2",
  "client_id": "<client_id>",
  "client_secret": "<client_secret>",
  "grant_type": "password"
}
```


This Payload is POSTed to `https://<APIMHOST>/api/token`

*Curl Sample to get the provider Realms*
```bash
curl  -k -X POST -d '{"username": "<userid>", "password": "<pwd>", "realm": "<admin/provider>/<realm>", "client_id": "<client_id>", "client_secret": "<client_secret>", "grant_type": "password"}' -H 'Content-Type: application/json' -H 'Accept: application/json' https://<APIMHOST>/api/token
```

*Sample response*
```json
{
    "access_token": "<access_token>",
    "token_type": "Bearer",
    "expires_in": 28800
}
```
