---
layout: post
date: 2026-12-28 00:00:00
categories: OpenShift
title: "Read-only users in OpenShift: htpasswd, a tailored ClusterRole, and proof they can't break anything"
author: ["ChrisPhillips"]
description: "How to give app support teams look-but-don't-touch access to an OpenShift cluster: the quick cluster-reader way, a tailored app-support ClusterRole bound to a group, creating the user in an htpasswd identity provider without wiping out existing users, and a verification script that proves exactly what the user can and cannot do."
tags: [OpenShift, OCP, RBAC, Security, htpasswd, ClusterRole, oc, authentication]
draft: true
sitemap: false
scheduled: 2026-12-28
---

You've got an app support team that needs to *look* at your OpenShift cluster: check pod status, tail logs, see what routes point where, read events when something's misbehaving. What they absolutely must not do is create, delete, `exec` into anything, or read your Secrets. You need a read-only user, and — more importantly — you need to be able to *prove* to yourself (and to whoever signs off the access) that the user really is read-only.

<!--more-->

* TOC
{:toc}

This post covers the whole thing on a self-managed OCP 4.x cluster: what read-only actually means in RBAC terms, the quick built-in way, a tailored ClusterRole for the app support use case, binding it via a group, creating the user in an htpasswd identity provider, and verifying the lot — including the error messages you get when you try to step over the line. There's a copy-paste script at the end that does all of it and runs a 14-point verification. Everything in this post was tested on OCP 4.20.

## What "read-only" actually means

Before touching a cluster, it's worth being precise. Kubernetes RBAC is verbs × resources. "Read-only" means the verbs `get`, `list` and `watch` — and nothing else. Every mutation — `create`, `update`, `patch`, `delete` — is off the table.

Two details that catch people out:

**`oc logs` is a subresource, not magic.** Reading logs is `get` on `pods/log`. A role can allow `get pods` but not `get pods/log`, and then `oc get pods` works while `oc logs` doesn't. If your support team needs logs (they do), check for the subresource explicitly.

**`oc exec` and `oc port-forward` are *writes*.** Both are implemented as the `create` verb on subresources — `pods/exec` and `pods/portforward`. This is the important one for a read-only user: exec'ing into a pod lets you run arbitrary code in it, and port-forwarding can expose a service that was never meant to leave the cluster. For a look-but-don't-touch user, both must fail:

```
$ oc exec cert-manager-66757b44b6-rfnrl -n cert-manager -- ls
Error from server (Forbidden): pods "cert-manager-66757b44b6-rfnrl" is forbidden: User "appsupport-test" cannot create resource "pods/exec" in API group "" in the namespace "cert-manager"

$ oc port-forward pod/cert-manager-66757b44b6-rfnrl 9999:8080 -n cert-manager
error: error upgrading connection: pods "cert-manager-66757b44b6-rfnrl" is forbidden: User "appsupport-test" cannot create resource "pods/portforward" in API group "" in the namespace "cert-manager"
```

Note the verb in both errors: `cannot create`. That's your read-only boundary doing its job.

## The quick way: cluster-reader

OpenShift ships a built-in `cluster-reader` ClusterRole that's close to what we want. One line grants it:

```bash
oc adm policy add-cluster-role-to-user cluster-reader appsupport
```

(Behind the scenes that creates a ClusterRoleBinding — `oc adm policy` is just a friendly wrapper around RBAC objects.)

What that gets the user, verified on OCP 4.20:

| Can do | Cannot do |
|---|---|
| `get`/`list` pods, deployments, services, routes, events, configmaps — in every namespace | read Secrets |
| `oc logs` (`pods/log` is included) | `oc exec`, `oc port-forward` |
| `oc get projects`, `oc get nodes`, `oc adm top pods` | create, update or delete anything |
| view operators, ClusterServiceVersions, SCCs, PersistentVolumes | read Secrets |

The one thing to understand about `cluster-reader` is that it's *broad*. It's a superset of the Kubernetes `view` role: the user can see nodes, PersistentVolumes, operator subscriptions, SecurityContextConstraints — the whole cluster, not just application namespaces. It cannot read Secrets (deliberately), and it can't write anything. If "can see everything except Secrets" is acceptable to you, stop here — this single line is a perfectly good answer.

For an app support team, though, there's a case for something tighter: they need to see *their* applications, not the infrastructure. That's where a custom ClusterRole earns its keep.

## The tailored way: a custom ClusterRole

Rather than granting read on everything OpenShift knows about, define what app support actually looks at:

- Workloads: pods (with status and logs), deployments, replicasets, statefulsets, daemonsets, jobs, cronjobs, DeploymentConfigs, builds and build logs
- Networking: services, endpoints, routes, ingresses, network policies
- Supporting objects: configmaps, events, PVCs, quotas, limit ranges, service accounts, HPA, PodDisruptionBudgets
- Just enough cluster context to navigate: namespaces and projects (so `oc get projects` works and the web console can list them)
- Metrics for `oc adm top pods`

Deliberately **out**: Secrets, `pods/exec`, `pods/portforward`, and the cluster-scoped infrastructure — nodes, PersistentVolumes, SCCs, operators. A support engineer debugging "why is my pod pending" mostly needs `oc describe pod` (which reads the pod *and* events), not `oc get nodes`. If you disagree, it's one stanza to add later.

Here's the role:

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: app-support-viewer
rules:
  # Core workload and network visibility
  - apiGroups: [""]
    resources:
      - pods
      - pods/status
      - pods/log
      - services
      - endpoints
      - configmaps
      - events
      - persistentvolumeclaims
      - replicationcontrollers
      - resourcequotas
      - limitranges
      - serviceaccounts
      - namespaces
    verbs: ["get", "list", "watch"]
  # Controllers (Deployments, StatefulSets, etc.)
  - apiGroups: ["apps"]
    resources:
      - deployments
      - replicasets
      - statefulsets
      - daemonsets
      - controllerrevisions
    verbs: ["get", "list", "watch"]
  # Batch
  - apiGroups: ["batch"]
    resources: ["jobs", "cronjobs"]
    verbs: ["get", "list", "watch"]
  # Autoscaling
  - apiGroups: ["autoscaling"]
    resources: ["horizontalpodautoscalers"]
    verbs: ["get", "list", "watch"]
  # Networking
  - apiGroups: ["networking.k8s.io"]
    resources: ["ingresses", "networkpolicies"]
    verbs: ["get", "list", "watch"]
  # OpenShift routes
  - apiGroups: ["route.openshift.io"]
    resources: ["routes"]
    verbs: ["get", "list", "watch"]
  # OpenShift DeploymentConfigs and builds
  - apiGroups: ["apps.openshift.io"]
    resources: ["deploymentconfigs", "deploymentconfigs/log", "deploymentconfigs/status"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["build.openshift.io"]
    resources: ["builds", "builds/log"]
    verbs: ["get", "list", "watch"]
  # ImageStreams
  - apiGroups: ["image.openshift.io"]
    resources: ["imagestreams", "imagestreamtags", "imagestreamimages"]
    verbs: ["get", "list", "watch"]
  # Events (events.k8s.io API group)
  - apiGroups: ["events.k8s.io"]
    resources: ["events"]
    verbs: ["get", "list", "watch"]
  # Projects (for `oc get projects`)
  - apiGroups: ["project.openshift.io"]
    resources: ["projects"]
    verbs: ["get", "list", "watch"]
  # PodDisruptionBudgets
  - apiGroups: ["policy"]
    resources: ["poddisruptionbudgets"]
    verbs: ["get", "list", "watch"]
  # Metrics for `oc adm top pods`
  - apiGroups: ["metrics.k8s.io"]
    resources: ["pods"]
    verbs: ["get", "list"]
```

Everything is `get`/`list`/`watch`. Because all of these resources are namespaced, the role contains nothing cluster-scoped at all — bind it cluster-wide and the user can still only see objects *inside* namespaces.

If you want them to see node status too, add:

```yaml
  - apiGroups: [""]
    resources: ["nodes"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["metrics.k8s.io"]
    resources: ["nodes"]
    verbs: ["get", "list"]   # for `oc adm top nodes`
```

## Bind it to a group, not a user

You *could* bind the role straight to the user:

```bash
oc adm policy add-cluster-role-to-user app-support-viewer appsupport
```

Don't, if you can help it. Bind to a **group** instead:

```bash
oc adm groups new app-support
oc adm policy add-cluster-role-to-group app-support-viewer app-support
```

Now adding the next support engineer is a one-liner that doesn't touch RBAC at all:

```bash
oc adm groups add-users app-support jsmith
```

and removing leavers is just as cheap. The role binding stays stable while the membership churns. Two things I learned testing this:

**Group membership is by name, and the User object doesn't need to exist yet.** You can add a user to the group before they've ever logged in — when they do log in for the first time, the membership just works. That's handy for pre-provisioning access.

**`oc adm groups new app-support "App Support"` does not set a description.** The positional argument after the group name is a *user*, and I've seen a group sprout a member called "App Support" exactly this way. Create the group bare:

```bash
$ oc adm groups new app-support
group.user.openshift.io/app-support created
```

## Creating the user: htpasswd, without wiping anyone out

On a self-managed cluster the simplest identity provider is htpasswd. First check what you already have — the OAuth config is a single cluster-scoped object:

```bash
$ oc get oauth cluster -o jsonpath='{.spec.identityProviders[*].name}'
w3id
```

If `htpasswd` is already in that list, all you need to do is add the user to the **secret** the IdP points at, in `openshift-config`. The critical part is extracting the existing file first so you *merge* rather than replace — blow the secret away with a fresh file and you've just deleted every other htpasswd user on the cluster:

```bash
# pull the current user file out of the secret
oc get secret htpasswd-secret -n openshift-config \
  -o jsonpath='{.data.htpasswd}' | base64 -d > users.htpasswd

# add (or update) our user — -B for bcrypt
htpasswd -bB users.htpasswd appreader 'S3curePassw0rd!'

# push it back
oc create secret generic htpasswd-secret -n openshift-config \
  --from-file=htpasswd=users.htpasswd --dry-run=client -o yaml | oc apply -f -
```

The `--dry-run=client -o yaml | oc apply` dance is the idempotent way to update an existing secret.

If there's no htpasswd IdP at all — say a fresh cluster where you've only got `kubeadmin` — you create the secret and point the OAuth config at it:

```bash
htpasswd -cB -b users.htpasswd appreader 'S3curePassw0rd!'
oc create secret generic htpasswd-secret -n openshift-config \
  --from-file=htpasswd=users.htpasswd

oc patch oauth cluster --type merge -p '{"spec":{"identityProviders":[{"name":"htpasswd","mappingMethod":"claim","type":"HTPasswd","htpasswd":{"fileData":{"name":"htpasswd-secret"}}}]}}'
```

**Careful with that patch.** `identityProviders` is an array, and a merge patch *replaces the whole array*. On a cluster that already has other IdPs — LDAP, OIDC, GitHub — that one-liner removes them all and locks everybody out. On an empty cluster it's fine; on anything else, edit `oc get oauth cluster -o yaml` output and append your IdP to the list instead. The script below refuses to run the patch if it sees foreign IdPs, for exactly this reason.

After changing the secret, new logins work within a minute or two (the cluster-authentication operator updates the pods that validate logins). `htpasswd` itself comes from `httpd-tools` on RHEL-family systems or `apache2-utils` on Debian-family.

## Verify it — as the admin, without the password

Here's the bit most posts skip: proving the access is what you think it is, *before* you hand out credentials. If you're cluster-admin you can impersonate the user:

```bash
$ oc get pods -n cert-manager --as=appreader --as-group=app-support
NAME                                       READY   STATUS    RESTARTS   AGE
cert-manager-66757b44b6-rfnrl              1/1     Running   0           3d5h
cert-manager-cainjector-5fc6dd958b-p9j5l   1/1     Running   0           3d5h
cert-manager-webhook-5fcd57d877-9sbm9      1/1     Running   0           3d5h

$ oc get secrets -n cert-manager --as=appreader --as-group=app-support
Error from server (Forbidden): secrets is forbidden: User "appreader" cannot list resource "secrets" in API group "" in the namespace "cert-manager"
```

The commands run with the impersonated user's permissions, so this is exactly what they'll see (minus needing their password).

One gotcha that cost me ten minutes: **`--as` does not pick up the user's group memberships.** Impersonation passes the user name and whatever groups you explicitly give it. If you bind your role to a group and then test with only `--as=appreader`, everything comes back forbidden and you'll wrongly conclude the binding is broken:

```bash
$ oc auth can-i get pods --as=appreader
no

$ oc auth can-i get pods --as=appreader --as-group=app-support
yes
```

A logged-in user gets their groups automatically; an impersonated one gets only what you pass. When testing group-based bindings, always add `--as-group`.

For quick questions, `oc auth can-i` with `--as` is the tool — a whole matrix in one loop:

```bash
$ for check in "get pods" "get pods/log" "get secrets" "create pods" "create pods/exec"; do
    printf '%-25s %s\n' "$check" "$(oc auth can-i $check --as=appreader --as-group=app-support)"
  done
get pods                  yes
get pods/log              yes
get secrets               no
create pods               no
create pods/exec          no
```

## Verify it — as the user

Once the user logs in for real (`oc login <api-url> -u appreader`), two things are worth showing them.

`oc auth can-i --list` prints everything they're allowed to do — their own permissions, self-inspected:

```bash
$ oc auth can-i --list
Resources                 Non-Resource URLs   Resource Names   Verbs
configmaps                []                  []               [get list watch]
endpoints                 []                  []               [get list watch]
events                    []                  []               [get list watch]
pods/log                  []                  []               [get list watch]
...
```

And when they inevitably try something they shouldn't, the API server tells them exactly what's missing — which makes support conversations short:

```bash
$ oc run hack --image=busybox -n cert-manager
Error from server (Forbidden): pods is forbidden: User "appreader" cannot create resource "pods" in API group "" in the namespace "cert-manager"
```

The web console works too: they'll see every project in the Project dropdown (Developer perspective) and the Administrator perspective in read-only form — every page shows what they can `get`, and edit buttons are absent rather than greyed out. No special console permissions needed; it's all the same RBAC.

## The whole thing as a script

Everything above, assembled: `create-readonly-user.sh`. It creates the htpasswd user (merging into an existing secret, or setting up the IdP on a fresh cluster, or refusing to touch OAuth if it finds foreign IdPs), applies the ClusterRole, creates the group, binds, and then runs a 14-point verification via impersonation — failing loudly if anything doesn't match expectations:

```bash
#!/usr/bin/env bash
#
# create-readonly-user.sh — create a read-only (app support) user on a
# self-managed OpenShift 4.x cluster and verify what they can and can't do.
#
# Usage:
#   ./create-readonly-user.sh              # full mode: htpasswd user + role + group + verify
#   ./create-readonly-user.sh rbac-only    # skip IdP work, just role/group/binding for an existing user
#
# Requires: oc (logged in as cluster-admin), htpasswd (httpd-tools / apache2-utils), openssl
#
set -euo pipefail

# ---------------------------------------------------------------------------
# Configuration — edit these
# ---------------------------------------------------------------------------
MODE="${1:-htpasswd}"              # htpasswd | rbac-only
OC_USER="${OC_USER:-appreader}"
OC_PASS="${OC_PASS:-$(openssl rand -base64 12)}"   # generated unless you set one
IDP_NAME="${IDP_NAME:-htpasswd}"   # name of the htpasswd IdP in the OAuth CR
IDP_SECRET="${IDP_SECRET:-htpasswd-secret}"        # secret in openshift-config
GROUP_NAME="${GROUP_NAME:-app-support}"
ROLE_NAME="${ROLE_NAME:-app-support-viewer}"
HTPASSWD_FILE="$(mktemp)"

trap 'rm -f "$HTPASSWD_FILE"' EXIT

# ---------------------------------------------------------------------------
# Sanity checks
# ---------------------------------------------------------------------------
command -v oc >/dev/null || { echo "ERROR: oc not found"; exit 1; }
oc auth can-i create clusterroles >/dev/null 2>&1 || {
  echo "ERROR: you need cluster-admin for this script"; exit 1; }

# ---------------------------------------------------------------------------
# 1. User identity (htpasswd IdP)
# ---------------------------------------------------------------------------
if [ "$MODE" = "htpasswd" ]; then
  echo ">>> Configuring htpasswd identity for user '${OC_USER}'"

  IDPS=$(oc get oauth cluster -o jsonpath='{.spec.identityProviders[*].name}')
  if echo "$IDPS" | grep -qw "$IDP_NAME"; then
    # IdP exists: merge our user into the existing htpasswd file so we
    # don't wipe out anyone already in there
    echo ">>> htpasswd IdP found — merging user into existing secret"
    oc get secret "$IDP_SECRET" -n openshift-config \
      -o jsonpath='{.data.htpasswd}' | base64 -d > "$HTPASSWD_FILE"
    htpasswd -bB "$HTPASSWD_FILE" "$OC_USER" "$OC_PASS"
    oc create secret generic "$IDP_SECRET" -n openshift-config \
      --from-file=htpasswd="$HTPASSWD_FILE" --dry-run=client -o yaml | oc apply -f -
  elif [ -z "$IDPS" ]; then
    # Fresh cluster, no IdPs configured: safe to set ours
    echo ">>> No identity providers configured — creating htpasswd IdP"
    htpasswd -cB -b "$HTPASSWD_FILE" "$OC_USER" "$OC_PASS"
    oc create secret generic "$IDP_SECRET" -n openshift-config \
      --from-file=htpasswd="$HTPASSWD_FILE"
    oc patch oauth cluster --type merge -p "{\"spec\":{\"identityProviders\":[{\"name\":\"${IDP_NAME}\",\"mappingMethod\":\"claim\",\"type\":\"HTPasswd\",\"htpasswd\":{\"fileData\":{\"name\":\"${IDP_SECRET}\"}}}]}}"
    echo ">>> NOTE: this changes cluster auth config. It can take a few minutes"
    echo ">>> for the new login to work (the oauth pods roll)."
  else
    echo "ERROR: this cluster already has other identity providers: ${IDPS}"
    echo "       This script won't touch OAuth clusters with foreign IdPs."
    echo "       Add the htpasswd IdP manually, or run:"
    echo "           $0 rbac-only"
    exit 1
  fi
fi

# ---------------------------------------------------------------------------
# 2. The tailored read-only ClusterRole
# ---------------------------------------------------------------------------
echo ">>> Applying ClusterRole ${ROLE_NAME}"
oc apply -f - <<'EOF'
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: app-support-viewer
rules:
  # Core workload and network visibility
  - apiGroups: [""]
    resources:
      - pods
      - pods/status
      - pods/log
      - services
      - endpoints
      - configmaps
      - events
      - persistentvolumeclaims
      - replicationcontrollers
      - resourcequotas
      - limitranges
      - serviceaccounts
      - namespaces
    verbs: ["get", "list", "watch"]
  # Controllers (Deployments, StatefulSets, etc.)
  - apiGroups: ["apps"]
    resources:
      - deployments
      - replicasets
      - statefulsets
      - daemonsets
      - controllerrevisions
    verbs: ["get", "list", "watch"]
  # Batch
  - apiGroups: ["batch"]
    resources: ["jobs", "cronjobs"]
    verbs: ["get", "list", "watch"]
  # Autoscaling
  - apiGroups: ["autoscaling"]
    resources: ["horizontalpodautoscalers"]
    verbs: ["get", "list", "watch"]
  # Networking
  - apiGroups: ["networking.k8s.io"]
    resources: ["ingresses", "networkpolicies"]
    verbs: ["get", "list", "watch"]
  # OpenShift routes
  - apiGroups: ["route.openshift.io"]
    resources: ["routes"]
    verbs: ["get", "list", "watch"]
  # OpenShift DeploymentConfigs and builds
  - apiGroups: ["apps.openshift.io"]
    resources: ["deploymentconfigs", "deploymentconfigs/log", "deploymentconfigs/status"]
    verbs: ["get", "list", "watch"]
  - apiGroups: ["build.openshift.io"]
    resources: ["builds", "builds/log"]
    verbs: ["get", "list", "watch"]
  # ImageStreams
  - apiGroups: ["image.openshift.io"]
    resources: ["imagestreams", "imagestreamtags", "imagestreamimages"]
    verbs: ["get", "list", "watch"]
  # Events (events.k8s.io API group)
  - apiGroups: ["events.k8s.io"]
    resources: ["events"]
    verbs: ["get", "list", "watch"]
  # Projects (for `oc get projects`)
  - apiGroups: ["project.openshift.io"]
    resources: ["projects"]
    verbs: ["get", "list", "watch"]
  # PodDisruptionBudgets
  - apiGroups: ["policy"]
    resources: ["poddisruptionbudgets"]
    verbs: ["get", "list", "watch"]
  # Metrics for `oc adm top pods`
  - apiGroups: ["metrics.k8s.io"]
    resources: ["pods"]
    verbs: ["get", "list"]
EOF

# ---------------------------------------------------------------------------
# 3. Group + membership + cluster-wide binding
# ---------------------------------------------------------------------------
echo ">>> Creating group ${GROUP_NAME} and binding ${ROLE_NAME} to it"
oc adm groups new "$GROUP_NAME" 2>/dev/null \
  || oc get group "$GROUP_NAME" >/dev/null    # idempotent
oc adm groups add-users "$GROUP_NAME" "$OC_USER"
oc adm policy add-cluster-role-to-group "$ROLE_NAME" "$GROUP_NAME"

# ---------------------------------------------------------------------------
# 4. Verify — from the admin side, via impersonation
# ---------------------------------------------------------------------------
echo
echo ">>> Verification: what ${OC_USER} can do (impersonated):"
PASS_COUNT=0; FAIL_COUNT=0
check() {  # check <expected yes|no> <description> <args...>
  local expected="$1" desc="$2"; shift 2
  local result
  result=$(oc auth can-i "$@" --as="$OC_USER" --as-group="$GROUP_NAME" 2>/dev/null || true)
  if [ "$result" = "$expected" ]; then
    printf '  [OK]   %-55s %s\n' "$desc" "$result"
    PASS_COUNT=$((PASS_COUNT+1))
  else
    printf '  [FAIL] %-55s expected %s, got %s\n' "$desc" "$expected" "${result:-error}"
    FAIL_COUNT=$((FAIL_COUNT+1))
  fi
}
check yes "get pods (any namespace)"               get pods
check yes "read pod logs"                          get pods/log
check yes "get deployments"                        get deployments
check yes "get routes"                             get routes
check yes "get events"                             get events
check yes "list projects"                          get projects
check yes "get configmaps"                         get configmaps
check no  "get secrets"                            get secrets
check no  "create pods"                            create pods
check no  "delete pods"                            delete pods
check no  "oc exec into pods"                      create pods/exec
check no  "port-forward to pods"                   create pods/portforward
check no  "get nodes (excluded by design)"         get nodes
check no  "get persistentvolumes (excluded)"       get persistentvolumes

echo
if [ "$FAIL_COUNT" -eq 0 ]; then
  echo ">>> All ${PASS_COUNT} checks passed."
else
  echo ">>> ${FAIL_COUNT} check(s) FAILED — do not hand out these credentials yet."
  exit 1
fi

# ---------------------------------------------------------------------------
# 5. Hand-off
# ---------------------------------------------------------------------------
echo
echo ">>> Done. Login details for the read-only user:"
echo "        oc login <api-url> -u ${OC_USER}"
if [ "$MODE" = "htpasswd" ]; then
  echo "    password: ${OC_PASS}"
  echo "    (generated with openssl rand — set OC_PASS to choose your own)"
fi
echo
echo ">>> The user can check their own permissions any time with:"
echo "        oc auth can-i --list"
```

What a clean run looks like:

```
$ ./create-readonly-user.sh rbac-only
>>> Applying ClusterRole app-support-viewer
clusterrole.rbac.authorization.k8s.io/app-support-viewer created
>>> Creating group app-support and binding app-support-viewer to it
group.user.openshift.io/app-support created
group.user.openshift.io/app-support added: "appreader"
clusterrole.rbac.authorization.k8s.io/app-support-viewer added: "app-support"

>>> Verification: what appreader can do (impersonated):
  [OK]   get pods (any namespace)                                yes
  [OK]   read pod logs                                           yes
  [OK]   get deployments                                         yes
  [OK]   get routes                                              yes
  [OK]   get events                                              yes
  [OK]   list projects                                           yes
  [OK]   get configmaps                                          yes
  [OK]   get secrets                                             no
  [OK]   create pods                                             no
  [OK]   delete pods                                             no
  [OK]   oc exec into pods                                       no
  [OK]   port-forward to pods                                    no
  [OK]   get nodes (excluded by design)                          no
  [OK]   get persistentvolumes (excluded)                        no

>>> All 14 checks passed.
```

Run `rbac-only` mode when your users come from LDAP or OIDC and you only want the role, group and binding — the user name doesn't even need to exist yet, since group membership is resolved when they first log in.

## Cleaning it all up

If you want to remove the access afterwards:

```bash
oc adm policy remove-cluster-role-from-group app-support-viewer app-support
oc delete group app-support
oc delete clusterrole app-support-viewer
```

To remove the user identity, delete them from the htpasswd secret (same extract-edit-push loop as adding them, minus the `htpasswd` line for that user) and, if they've logged in at least once, clean up the objects login created:

```bash
oc delete user appreader
oc delete identity htpasswd:appreader
```

## Summary

A read-only app support user is three small objects: an identity in your IdP, a ClusterRole that grants only `get`/`list`/`watch` on application-level resources, and a group that ties them together. The built-in `cluster-reader` gets you 90% of the way in one line if broad visibility is acceptable; the custom role trims it to what support actually needs and keeps infrastructure out of sight. The parts people skip — merging into the htpasswd secret instead of replacing it, binding to a group, and *verifying with `--as`/`--as-group` before handing out credentials* — are the difference between "probably read-only" and "provably read-only".
