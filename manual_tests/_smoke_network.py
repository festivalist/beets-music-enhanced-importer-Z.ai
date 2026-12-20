"""Loaded as sitecustomize in smoke interpreters, including Python children."""
import ipaddress
import sys


def _local(host):
    if isinstance(host, bytes):
        host = host.decode("ascii")
    if host in (None, "localhost"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (getattr(address, "ipv4_mapped", None) or address).is_loopback


def _guard(event, args):
    if event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        host = args[0]
    elif event in ("socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg"):
        address = args[1]
        if not isinstance(address, tuple):  # local Unix sockets
            return
        host = address[0]
    else:
        return
    if not _local(host):
        raise PermissionError(f"smoke suite: external network disabled ({event})")


sys.addaudithook(_guard)
