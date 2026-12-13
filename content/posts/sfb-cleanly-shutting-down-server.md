---
title: "Skype for Business: Cleanly Shutting Down Server (Invoke-CSComputerFailover and More)"
date: 2020-08-15T11:49:01-06:00
url: "/sfb-cleanly-shutting-down-server/"
migrated: true
tags: ["microsoft", "skype-for-business"]
---
It's been over three years since I managed and deployed a Skype for Business/Lync system, and at my new job I was hired on as a be a network engineer, but I noted in a past life I received a MCSE in Skype for Business, so I could definitely be the backup for the primary SME (subject matter expert) in SfB. However, in a strange twist, the primary SME left -- and you know what, there's just not a lot of Skype for Business/Lync engineers out there, especially in a small labor market, so I stepped up to help the organization because I was the most qualified by a long-shot.

So I'm back doing *some* Skype for Business again.

![Captain America Here We Go Again](/wp-content/uploads/2020/08/hereWeGo.gif)

I actually have always liked voice routing, so it's fun to be doing some of this stuff again (although SfB is a pretty intense, integrative technology, so it's not all Pop-Tarts and unicorns).

However, I was trying to get reacquainted with some commands for cleanly shutting down a Skype For Business server, and I just didn't find a lot of good information out there, so I thought I might write something up "real quick". This is somewhat basic info for SfB enterprise deployments, but it might be helpful.

Enough of the pretext, let's get to the first command...

### [Get-CSWindowsService](https://docs.microsoft.com/en-us/powershell/module/skype/get-cswindowsservice?view=skype-ps)

I'm starting with this command because it's the most basic command you should already know, but plays a role for later in this post. Typically you'll use the command to see how many connections are being used by a service, if a service is running, etc.

The command is straightforward: **Get** all or one of the SfB (or **C**ommunication **S**erver, which is where the acronym **CS** comes from) **Windows Services** on the machine.

### [Stop-CSWindowsService](https://docs.microsoft.com/en-us/powershell/module/skype/stop-cswindowsservice?view=skype-ps)

The command \`Stop-CSWindowsService\` is the most basic command you'll use to stop all or one of the services on a SfB server. The command will execute stopping of services in the proper order of stopping SfB services, including any dependent services.

Typically you'll be using this command on a 'Standard' deployment SfB server, or any non-front end server in an 'Enterprise' deployment such as mediation/edge servers (more info: [standard vs enterprise deployment](https://insidemstech.com/tag/difference-between-skype-for-business-standard-and-enterprise-edition/)). However, there are probably rare situations in which you'll stop just one service, so you'll likely be stopping all of them.

If you're doing this outside a maintenance window for some reason, I prefer to do the following: `Stop-CSWindowsService -Graceful`. The `-Graceful` is important here, because what it does is it puts the services into a paused state, preventing any new connections from happening and waiting on existing connections to disconnect. On mediation servers, whenever I've need to stop a server in a mediation pool, this is my preferred method so that I wait for the calls to end. However, it won't stop until the call is done, so you might be waiting awhile.

### [Invoke-CSComputerFailover](https://docs.microsoft.com/en-us/powershell/module/skype/invoke-cscomputerfailover?view=skype-ps)

For whatever reason, this command scared me at first, largely because of my ignorance of what it does. The official documentation on the command I don't think does it justice, so here's my attempt at it.

The command \`Invoke-CSComputerFailover\` will basically perform a `Stop-CSWindowsService -Graceful` operation, but it acts slightly different. The differences:

1. It's used on front end servers in an enterprise deployment (or at least I've never seen it documented or used on other SfB server pools). The command causes the front end server to be in a 'failover' state, making it unavailable to the rest of the front end pool.
2. The command migrates data, routing groups, and more to the other front end servers.
3. The command has a wait time of 1 hour per service, after which if the connections haven't disconnected, it will force a disconnect. This default can be changed with the \`-WaitTime\` parameter.
4. This command will make the server unavailable in the front end pool. After a reboot, or if for some reason you run `Start-CSWindowsService`, the server won't be available until you run `Invoke-CSComputerFailBack`.

After working with it and using it several times, it's not as scary as I thought. Just run it on one machine at a time lest you have some Windows Fabric issue due to quorum loss (or something to that effect).

### Invoke-CSComputerFailover Hanging or Taking Awhile

Sometimes when you're failing over a front end server, you get stuck waiting for some services to stop like this:

![Status screen waiting for Invoke-CSComputerFailover to Progress](/wp-content/uploads/2020/08/waiting_InvokeCSComputerFailover.png)

If you look at \`Get-CSWindowsService\`, you might actually find something like this:

![Get-CSWindowsService Seeing Services With Hanging Connections](/wp-content/uploads/2020/08/get-csWindowsServer.png)

If you note the red and blue arrows, the services are left open, likely from a conference that has ended already, but is being left open for whatever reason. To speed up `Invoke-CSComputerFailover`, just open a separate elevated terminal and stop the services like this:

![Stopping the stalled services with Stop-CSWindowsService in separate window](/wp-content/uploads/2020/08/stop-cswindowsService.png)

After which, \`Invoke-CSComputerFailover\` will continue on as expected.

![Invoke-CSComputerFailover progressing](/wp-content/uploads/2020/08/invoke-csComputerFailover_progressing.png)

I originally tried out the idea on my own, but the [following blog entry](https://stoknes.wordpress.com/2016/04/02/speeding-up-invoke-cscomputerfailover/) also helped me and explains it from a different perspective.
