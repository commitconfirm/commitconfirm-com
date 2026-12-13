---
title: "ztpgenerator: A ZTP Python Script for Juniper Devices (Maybe more?)"
date: 2019-10-21T07:44:28-06:00
url: "/ztpgenerator/"
migrated: true
tags: ["juniper", "linux", "networking", "python"]
---
This is a script I've been working on for simplifying the ZTP process for Juniper switches.

[https://github.com/commitconfirm/ztpgenerator](https://github.com/commitconfirm/ztpgenerator)

What does it do?

- Updates ISC-DHCP for ZTP devices (creates DHCP reservations)
- Creates Juniper configurations based on Jinja2 templates
- Can also create virtual chassis configurations if desired

There's some pre-work that needs to be done for set up, but it's fairly simple to deploy and doesn't require a lot.

All of the documentation is there on Github.

Hoping this helps others out there.
