---
title: "How to Find the Microsoft Store GPO in Server 2012 and 2012 R2"
date: 2015-07-15T02:35:16+00:00
url: "/how-to-find-the-microsoft-store-gpo-in-server-2012-and-2012-r2/"
migrated: true
tags: ["microsoft", "server-2012-r2"]
---
**Edit (02/15/16): I learned recently that a better approach is to just copy the Administrative Templates from group policy on a workstation and copy it into your AD administrative templates. Not as ridiculous, but still annoying.**

This is probably one of the most ridiculous things I've encountered.

If you're a system administrator, you sure as hell don't want to deal with the Microsoft Store for your image deployments. It's a superfluous piece of software that's imposed on us, and Microsoft doesn't give any tools during the deployment to get rid of it.

They make it even more difficult in a very asinine way to get the GPO you need to manage the Store.

*In order to get the Store GPO, you have to install the 'Desktop Experience' feature.*

Why Microsoft decided to do this is beyond me. Why would do I have to install a piece of bloat on my servers in order to get the GPO to manage the Microsoft Store?

Then you can go to Computer Configuration &gt; Administrative Templates &gt; Windows Components &gt; Store.
