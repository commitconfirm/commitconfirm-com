---
title: "Connecting to Multiple Devices with Netmiko Using Python Threads and Queues"
date: 2019-12-31T12:25:48-07:00
url: "/python-threading-queuing-netmiko/"
migrated: true
tags: ["automation", "networking", "python"]
---
**tl;dr - [Click here to go straight to the Python example](#netmiko_threading).**

The journey to automation and scripting is fraught with mental obstacles, and one concept I continued to not really comprehend in Python was the concept of [threading](https://docs.python.org/3/library/threading.html), [multiprocessing](https://docs.python.org/2/library/multiprocessing.html), and [queuing](https://docs.python.org/3/library/queue.html).

{{< img src="/wp-content/uploads/2018/10/Python-Logo-PNG-Image.png" alt="Python Logo" width="300px" link="/wp-content/uploads/2018/10/Python-Logo-PNG-Image.png" >}}

Up until recently, I felt like I basically had my dunce cap on (relatively speaking, of course) and was restricted to sequential loops and connections -- in other words, I was stuck in "for i in x" loop land and could only connect to one device at a time. In order to speed up my scripts and connect to multiple devices at once (using Netmiko, for example), the path to that is through queues, and threading/multiprocessing.

Ultimately I landed on threading instead of multiprocessing because when you're connecting to devices/APIs over the network, you're typically waiting for a remote host to process the request, and thus your CPU is sitting there 'idle' waiting. To quote a great blog post that breaks down threading versus multiprocessing:

> "\[t\]hreading is game-changing because many scripts related to network/data I/O spend the majority of their time waiting for data from a remote source. Because downloads might not be linked (i.e., scraping separate websites), the processor can download from different data sources in parallel and combine the result at the end." ([source](https://timber.io/blog/multiprocessing-vs-multithreading-in-python-what-you-need-to-know/))

While the above link has some great examples, for some reason I still didn't quite grasp the concept of threads and queues, even after trying the example of other approaches. Why? Well, sometimes we need different perspectives to a problem because we all learn differently, thus my hope here is to provide a different perspective to threading and connecting to multiple devices with Python.

### Netmiko Using Threaded Queue {#netmiko_threading}

I don't want to waste to much time, so let's just cut to the chase and get to the script:I'm going to try a different approach here, so here's an overly verbose perspective on how the script runs. It's a step-by-step breakdown of how it processes. That said, as much as a I tried to describe the process in a linear manner, it's not going to be perfect.

```python
#!/usr/bin/python3
# Jimmy Taylor
# https://www.consentfactory.com/python-threading-queuing-netmiko/

# This method will spin up threads and process IP addresses in a queue

# Importing Netmiko modules
from netmiko import Netmiko
from netmiko.ssh_exception import NetMikoAuthenticationException, NetMikoTimeoutException

# Additional modules imported for getting password, pretty print
from getpass import getpass
from pprint import pprint
import signal,os

# Queuing and threading libraries
from queue import Queue
import threading


# These capture errors relating to hitting ctrl+C (I forget the source)
signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # IOError: Broken pipe
signal.signal(signal.SIGINT, signal.SIG_DFL)  # KeyboardInterrupt: Ctrl-C

# Get the password
password = getpass()

# Switch IP addresses from text file that has one IP per line
ip_addrs_file = open('ips.txt')
ip_addrs = ip_addrs_file.read().splitlines()

# Set up thread count for number of threads to spin up
num_threads = 8
# This sets up the queue
enclosure_queue = Queue()
# Set up thread lock so that only one thread prints at a time
print_lock = threading.Lock()

# CLI command being sent. This could be anywhere (and even be a passed paramenter) 
# but I put at the top for code readability
command = "show inventory"

# Function used in threads to connect to devices, passing in the thread # and queue
def deviceconnector(i,q):

    # This while loop runs indefinitely and grabs IP addresses from the queue and processes them
    # Loop will stop and restart if "ip = q.get()" is empty
    while True:
        
        # These print statements are largely for the user indicating where the process is at
        # and aren't required
        print("{}: Waiting for IP address...".format(i))
        ip = q.get()
        print("{}: Acquired IP: {}".format(i,ip))
        
        # k,v passed to net_connect
        device_dict =  {
            'host': ip,
            'username': 'jimmy',
            'password': password,
            'device_type': 'cisco_ios'
        }

        # Connect to the device, and print out auth or timeout errors
        try:
            net_connect = Netmiko(**device_dict)
        except NetMikoTimeoutException:
            with print_lock:
                print("\n{}: ERROR: Connection to {} timed-out.\n".format(i,ip))
            q.task_done()
            continue
        except NetMikoAuthenticationException:
            with print_lock:
                print("\n{}: ERROR: Authenticaftion failed for {}. Stopping script. \n".format(i,ip))
            q.task_done()
            os.kill(os.getpid(), signal.SIGUSR1)

        # Capture the output, and use TextFSM (in this case) to parse data
        output = net_connect.send_command(command,use_textfsm=True)
        
        with print_lock:
            print("{}: Printing output...".format(i))
            pprint(output)

        # Disconnect from device
        net_connect.disconnect

        # Set the queue task as complete, thereby removing it from the queue indefinitely
        q.task_done()

# Mail function that compiles the thread launcher and manages the queue
def main():

    # Setting up threads based on number set above
    for i in range(num_threads):
        # Create the thread using 'deviceconnector' as the function, passing in
        # the thread number and queue object as parameters 
        thread = threading.Thread(target=deviceconnector, args=(i,enclosure_queue,))
        # Set the thread as a background daemon/job
        thread.setDaemon(True)
        # Start the thread
        thread.start()

    # For each ip address in "ip_addrs", add that IP address to the queue
    for ip_addr in ip_addrs:
        enclosure_queue.put(ip_addr)

    # Wait for all tasks in the queue to be marked as completed (task_done)
    enclosure_queue.join()
    print("*** Script complete")

if __name__ == '__main__':
    
    # Calling the main function
    main()
```

[netmiko_threading_queuing.py on GitHub Gist](https://gist.github.com/commitconfirm/dcac2dc48b1deeeb2636b63e3b95b57d)

1. Load and stage the modules and terminal messages relating to hitting ctrl+c. (lines 6-20)
2. Load the global variables (lines 23-38)
   1. Prompt the user to securely enter a password (var: `password`) (line 23)
   2. Read a list of IP addresses from text file (vars: `ip_addrs_file` and `ip_addrs`) (lines 26-27)
   3. Set up the number of threads to spin up (var: `num_threads`) (line 30)
   4. Set up the global queue that we'll use to set up a list of ip addresses to be processed later (var: `enclosure_queue`) (line 32)
   5. Set up an object that we'll use to lock up the screen to print the contents of a thread so as to avoid having threads print over each other later (var: `print_lock`) (line 34)
   6. Set up the command you'll want to run. This is a simple one command script for the purpose of the demo. (var: `command`) (line 38)
3. The two functions `deviceconnector()` and and `main()` get loaded and staged. (lines 41-107)
4. The main() function is called and begins the execution of the main components of the script (line 112)
   1. Loop through a number list (`num_threads`), and for each number in that list (`i`): (line 92)
      1. Load a thread that runs an instance of `deviceconnector()` sending to the function the thread number (`i`) and the global queue (`enclosure_queue`) (line 95)
         1. `deviceconnector()` accepts the variables `i` as `i`, and `enclosure_queue` as `q` (line 41)
         2. `deviceconnector()` starts an unending `while` loop that: (line 45)
            1. Attempts to acquire an IP address from the global queue (line 50)
               1. If there is no IP address in the queue, the while loop will be blocked and wait until there is an ip address in the queue
            2. Sets up dictionary for Netmiko (lines 54-59)
            3. Netmiko attempts to connect to the device (lines 52-53)
               1. If there is a time out, lock the process and print a time-out message, marking the queue item as processed and restarting the while loop (lines 55-58)
               2. If there is an authentication error, print an authentication error and exit the whole script (lines 70-73)
            4. Send command to the device, lock the process and print the output (lines 76-80)
            5. Disconnect from the device, mark the queue item as complete, and loop back (lines 83-86)
      2. Set the thread to run as a daemon/in the background (line 97)
      3. Start the thread (line 99)
   2. Loop through a list of IP addresses (`ip_addrs`), and for each IP address (`ip_addr`) *(lines 102-103)*
      1. Add the IP address (`ip_addr`) to the global queue  as an individual queue item to be processed (line 103)
   3. Wait for all queue items to be processed before exiting the queue and script (line 106)
   4. Print a statement to the console indicating the script is complete (line 107)

Use this as you wish, and hope it's helpful.

[Here's the Github version](https://github.com/commitconfirm/scripts/blob/master/python/netmiko_threading_queuing.py).

### Credit and Additional Info

This was inspired by a few different blog posts, so here's some additional info to follow:

- [Multiprocessing Vs. Threading In Python: What You Need To Know.](https://timber.io/blog/multiprocessing-vs-multithreading-in-python-what-you-need-to-know/)\
  A great breakdown of threading versus multiprocessing, and influential for some of the work I'm doing.
- [How to Make Python Wait](https://blog.miguelgrinberg.com/post/how-to-make-python-wait)\
  This one actually reignited my interest in figuring out how to use threading. It's a good explanation of the different approaches to make a script wait in Python.
- [Queue – A thread-safe FIFO implementation](https://pymotw.com/2/Queue/)\
  Although written in Python 2, this post helped me put everything together so I could understand what the heck is going on. Some of the code I used here, but refactored for Python 3. Below is a crude diagram I did to help me figure out what was going on with this post, and the circles with arrows indicate loops, with the 'f' in the middle meaning 'for' loops and 'w' meaning 'while' loops.

![Diagram that attempts to show how the thread and queue process works. Too complicated to explain in an alt tag, so look at code.](/wp-content/uploads/2019/12/thread_queue_drawing.jpg)
