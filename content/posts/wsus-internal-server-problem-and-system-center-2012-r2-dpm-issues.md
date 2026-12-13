---
title: "WSUS Internal Server Problem and System Center 2012 R2 DPM Issues"
date: 2014-10-14T23:38:11+00:00
url: "/wsus-internal-server-problem-and-system-center-2012-r2-dpm-issues/"
migrated: true
tags: ["microsoft", "wsus"]
---
Encountered two issues today that need to be noted real quick:

1. WSUS was giving me a ton of problems with not updating on client machines. Error after error, and I was completely puzzled because I had everything configured correctly. Turns out Microsoft change their port in WSUS from 80 to 8530, so in your internal addressing, you have to add that like this to make it work:
   ```
   http://wsusserver:8530
   ```
2. System Center 2012 R2 DPM was giving me problems with Replica Inconsistencies. So to fix this, I updated it, and found out that Windows Server Backup feature needs to be installed along with Visual C++, and possibly WinRE disabled. Links below.

&nbsp;

Sources:

[http://www.tech-coffee.net/replica-is-inconsistent-in-dpm-2012r2/](https://www.tech-coffee.net/replica-is-inconsistent-in-dpm-2012r2/)

[http://www.microsoft.com/en-us/download/details.aspx?id=30679](http://www.microsoft.com/en-us/download/details.aspx?id=30679)

[http://www.itnotes.eu/?p=1203](http://www.itnotes.eu/?p=1203)
