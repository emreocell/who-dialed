# Security

This tool starts images that you have not checked. It limits what they can do, but a container is not a virtual
machine: a hole in the kernel or in Docker is a hole here too. On a computer that matters, record images you would run
there anyway, or use a virtual machine. The scheduled workflow uses a fresh runner for each image.

What is limited: private networks, mail and file sharing are blocked, no port is opened, nothing of the host is mounted,
raw sockets are not available, memory, processors and processes have an upper bound, and the containers are removed at
the end.

Please report a way around these limits, or a way for a recording to change the page or a pull request beyond its own
data, through "Report a vulnerability" on the Security tab instead of a public issue.
