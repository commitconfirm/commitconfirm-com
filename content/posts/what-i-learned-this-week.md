---
title: "What I Learned This Week"
date: 2014-07-21T13:21:47+00:00
url: "/what-i-learned-this-week/"
migrated: true
tags: ["ubuntu", "windows"]
---
Here's my first installment of "What I learned This Week". It's just a collection of topics that I'm hoping to solidify into solid memories versus fluid, potentially lost ones.

- **Sysprep doesn't work on upgrades.** Sysprep is a tool used for imaging, and according to the error log generated after I attempted a sysprep on a Windows 8.1 machines that was upgraded from Windows 8, you cannot sysprep machines that were upgraded.
  - However, [it may be possible to still image the machine requiring a registry key deleted](http://social.technet.microsoft.com/Forums/windows/en-US/ed6e91b6-4782-46d1-8111-1cec1fce613b/sysprep-error-with-windows-81).
- **In Ubuntu 12.04, the DHCP server isn't named DHCP3 but isc-dhcp-server.** The settings also different; dhcpd server settings are located in /etc/dhcp/dhcpd.conf. [More info here](https://help.ubuntu.com/community/isc-dhcp-server).
- **The MCSA is a pain in the a--, especially the 70-412.** That was the hardest MS test I've taken.

That's all folks.

{{< img src="/wp-content/uploads/2014/07/thats-all-folks.jpg" alt="That's all folks!" width="300px" link="/wp-content/uploads/2014/07/thats-all-folks.jpg" >}}
