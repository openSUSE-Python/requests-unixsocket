import socket
from urllib.parse import unquote, urlparse

import requests
import urllib3


class UnixHTTPConnection(urllib3.connection.HTTPConnection):
    """
    A connection class for a unix domain socket.
    """
    def __init__(self, socket_path, timeout=60):
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path
        self.timeout = timeout
        self.sock = None

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        # The path is percent-encoded from the URL's "netloc"
        sock.connect(unquote(self.socket_path))
        self.sock = sock

class UnixConnectionPool(urllib3.connectionpool.HTTPConnectionPool):
    """
    A connection pool for a unix domain socket.
    """
    def __init__(self, host, port=None, **kwargs):
        super().__init__(host, port=port, **kwargs)
        # The 'host' parameter from the PoolManager is the percent-encoded
        # socket path.
        self.socket_path = host

    def _new_conn(self):
        # Pass the raw socket path and the pool's timeout to the connection object.
        return UnixHTTPConnection(self.socket_path, self.timeout)


class UnixPoolManager(urllib3.poolmanager.PoolManager):
    """
    Custom PoolManager that handles unix sockets.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pool_classes_by_scheme['http+unix'] = UnixConnectionPool
        self.key_fn_by_scheme['http+unix'] = self.key_fn_by_scheme['http']

class UnixAdapter(requests.adapters.HTTPAdapter):
    """
    A requests transport adapter that handles connecting to a unix socket.
    """
    def __init__(self, timeout=60, pool_connections=25, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.poolmanager = UnixPoolManager(
            timeout=timeout,
            maxsize=pool_connections
        )

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        """
        Sends the request and explicitly forbids proxies.
        """
        if proxies:
            raise ValueError("Proxies are not supported for unix sockets")

        return super().send(request, stream=stream, timeout=timeout,
                            verify=verify, cert=cert, proxies=proxies)

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        """Fix for requests 2.32.2+"""
        return self.get_connection(request.url, proxies)

    def _get_connection(self, request, *args, proxies=None, **kwargs):
        """Fix for requests 2.32.0+"""
        return self.get_connection(request.url, proxies)

    def get_connection(self, url, proxies=None):
        # The proxy check is now handled in send(), but we keep it here
        # for safety in case get_connection is called directly.
        if proxies:
            raise ValueError('Proxies aren\'t supported for unix sockets')

        return self.poolmanager.connection_from_url(url)
