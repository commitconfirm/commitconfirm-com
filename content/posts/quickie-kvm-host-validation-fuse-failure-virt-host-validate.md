---
title: "Quick Thoughts: KVM Host Validation FUSE Failure - virt-host-validate"
date: 2018-06-29T17:52:27-06:00
url: "/quickie-kvm-host-validation-fuse-failure-virt-host-validate/"
migrated: true
tags: ["linux"]
---
Here's a quickie fix.

Was doing a fresh KVM install on CentOS 7, and tried to validate the install with running "virt-host-validate", but I was getting one item failing and couldn't find a fix. The error:

> LXC: Checking if device /sys/fs/fuse/connections exists : FAIL (Load the 'fuse' module to enable /proc/ overrides)

![LXC: Checking if device /sys/fs/fuse/connections exists : FAIL (Load the 'fuse' module to enable /proc/ overrides)](/wp-content/uploads/2018/06/fuseError.png)

The fix: just reinstall FUSE:

```
yum reinstall fuse -y
```

Problem solved:![ LXC: Checking if device /sys/fs/fuse/connections exists : PASS](/wp-content/uploads/2018/06/fuseFixed.png)
