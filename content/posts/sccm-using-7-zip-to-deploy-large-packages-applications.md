---
title: "SCCM: Using 7-Zip to Deploy Large Packages/Applications"
date: 2018-06-28T07:27:41-06:00
url: "/sccm-using-7-zip-to-deploy-large-packages-applications/"
migrated: true
tags: ["microsoft", "sccm"]
---
One PITA problem to deal in SCCM with when deploying large application installs like AutoDesk Inventor or Adobe Creative Cloud is the sheer size of the install, which can be 10-20 GBs in size. Well after a fellow Twitterer asked about zipping packages and so forth for deploying large packages and applications in SCCM, [I responded](https://twitter.com/consentfactory/status/1012319795813892096) with something I do at my organization, and thought I'd share the info. This probably isn't really anything new, but it's what I've done to solve the problem.

{{< img src="/wp-content/uploads/2018/06/gizmo.jpg" alt="Gizmo from Gremlins" width="auto" caption="I couldn't think of an image for this post, so you get Gizmo." link="/wp-content/uploads/2018/06/gizmo.jpg" >}}

Deploying large packages over the network can take awhile; one solution to this is to compress the contents into a package/application, deploy the compressed contents with the 7-zip executable (and dll), then use the 7-zip .exe to uncompress the contents on the remote device. After the install is complete, just remove the uncompressed contents, and Bob's your uncle.

This requires the 7z.exe and 7z.dll files, and of course the compressed package in whatever format you want (I prefer .7z).

Below is a batch file I use to perform this task, and I'm using AutoDesk Inventor 2017 as an example. I also have a [Github page](https://github.com/commitconfirm/consentFactory/tree/master/SCCM/Applications/AutoDeskInventor2017) that has the complete install and uninstall for AutoDesk Inventor.

```
@echo off
pushd "%~dp0"

start /wait "" 7z.exe x "%cd%\Inventor2017.7z" -o"c:\InventorTemp" -y

:==============================
:AutoDesk Inventor 2017 Install
:==============================

C:\Inventortemp\Img\Setup.exe /W /q /I C:\Inventortemp\Img\AutoDesk Inventor 2017.ini /language en-us

rd "c:\InventorTemp" /s /q

exit /b 0
```
