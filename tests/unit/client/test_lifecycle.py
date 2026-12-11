from __future__ import annotations

import importlib
import json
import pathlib
from typing import Any, Literal, cast
from unittest import mock
from urllib.parse import urljoin

import certifi
import pytest
import urllib3
from urllib3 import Timeout

import transmission_rpc.client
from transmission_rpc import DEFAULT_TIMEOUT, from_url
from transmission_rpc.client import Client
from transmission_rpc.constants import LOGGER
from transmission_rpc.error import TransmissionAuthError


@pytest.mark.parametrize(
    ("url", "kwargs"),
    [
        (
            "http://a:b@127.0.0.1:9092/transmission/rpc",
            {
                "protocol": "http",
                "username": "a",
                "password": "b",
                "host": "127.0.0.1",
                "port": 9092,
                "path": "/transmission/rpc",
            },
        ),
        (
            "http://us%40er:p%40ss%3Aw@127.0.0.1:9092/transmission/rpc",
            {
                "protocol": "http",
                "username": "us@er",
                "password": "p@ss:w",
                "host": "127.0.0.1",
                "port": 9092,
                "path": "/transmission/rpc",
            },
        ),
        (
            "http://127.0.0.1/transmission/rpc",
            {
                "protocol": "http",
                "username": None,
                "password": None,
                "host": "127.0.0.1",
                "port": 80,
                "path": "/transmission/rpc",
            },
        ),
        (
            "https://127.0.0.1/tr/transmission/rpc",
            {
                "protocol": "https",
                "username": None,
                "password": None,
                "host": "127.0.0.1",
                "port": 443,
                "path": "/tr/transmission/rpc",
            },
        ),
        (
            "https://127.0.0.1/",
            {
                "protocol": "https",
                "username": None,
                "password": None,
                "host": "127.0.0.1",
                "port": 443,
                "path": "/",
            },
        ),
        (
            "http+unix://%2Fvar%2Frun%2Ftransmission.sock/transmission/rpc",
            {
                "protocol": "http+unix",
                "username": None,
                "password": None,
                "host": "/var/run/transmission.sock",
                "port": None,
                "path": "/transmission/rpc",
            },
        ),
    ],
)
def test_from_url(url: str, kwargs: dict[str, Any]) -> None:
    """
    Verify that `from_url` correctly parses URLs and initializes the Client with the expected arguments.
    """
    with mock.patch("transmission_rpc.Client") as m:
        from_url(url)
        m.assert_called_once_with(
            **kwargs,
            timeout=DEFAULT_TIMEOUT,
            logger=LOGGER,
        )


def test_from_url_invalid_scheme() -> None:
    """Verify `from_url` raises ValueError for unknown URL schemes."""
    with pytest.raises(ValueError, match="unknown url scheme"):
        from_url("ftp://127.0.0.1")


def test_from_url_http_unix_no_host() -> None:
    """Verify `from_url` raises ValueError for http+unix URLs missing the socket path."""
    with pytest.raises(ValueError, match=r"http\+unix URL is missing Unix socket path"):
        from_url("http+unix://")


def test_client_init_invalid_protocol() -> None:
    """Verify that initializing Client with an invalid protocol raises a ValueError."""
    with pytest.raises(ValueError, match="Unknown protocol"):
        Client(protocol=cast("Any", "ftp"))


def test_client_init_logger_error() -> None:
    """Verify that initializing Client with a non-logger object raises a TypeError."""
    with pytest.raises(TypeError, match="logger must be instance"):
        Client(logger=cast("Any", "not_a_logger"))


def test_timeout_property(client: Client) -> None:
    """
    Verify that the 'timeout' property works correctly:
    - Setting it updates the internal timeout.
    - Deleting it resets it to the default.
    - Setting an invalid type raises TypeError.
    """
    client.timeout = urllib3.Timeout(10.0)
    assert client.timeout is not None
    assert client.timeout.total == 10.0
    del client.timeout
    assert client.timeout is not None
    assert client.timeout.total == 30.0
    with pytest.raises(TypeError, match="must use Timeout instance"):
        client.timeout = cast("Any", 5.0)


def test_v7_deprecated_properties_removed() -> None:
    for name in (
        "raw_session",
        "rpc_version",
        "semver_version",
        "server_version",
        "session_id",
        "torrent_get_arguments",
        "url",
    ):
        assert not hasattr(Client, name)


def test_client_init_no_auth(success_response: Any) -> None:
    """Verify that initializing Client without credentials does not set the Authorization header."""
    # We patch make_headers to verify it is NOT called with basic_auth
    with (
        mock.patch("transmission_rpc.client.make_headers", wraps=urllib3.util.make_headers) as mock_make,
        mock.patch("transmission_rpc.client.urllib3.HTTPConnectionPool") as mock_pool,
    ):
        mock_pool.return_value.request.return_value = success_response()
        Client(username=None, password=None)

        # Check calls to make_headers
        # It might be called for user_agent, but should not have basic_auth
        for call in mock_make.call_args_list:
            assert "basic_auth" not in call.kwargs or call.kwargs["basic_auth"] is None


@pytest.mark.parametrize(
    ("username", "password", "basic_auth"),
    [("admin", None, "admin:"), (None, "secret", ":secret")],
)
def test_client_init_partial_auth(success_response: Any, username: Any, password: Any, basic_auth: str) -> None:
    """Verify that a missing username or password is sent empty, not as 'None'."""
    with (
        mock.patch("transmission_rpc.client.make_headers", wraps=urllib3.util.make_headers) as mock_make,
        mock.patch("transmission_rpc.client.urllib3.HTTPConnectionPool") as mock_pool,
    ):
        mock_pool.return_value.request.return_value = success_response()
        Client(username=username, password=password)

    mock_make.assert_called_once_with(basic_auth=basic_auth, user_agent=mock.ANY)


def test_client_init_timeout_parsing() -> None:
    """
    Verify that initializing Client with different timeout types (float, int, Timeout object, None)
    behaves as expected, and raises TypeError for invalid types.
    """
    with mock.patch("transmission_rpc.client.Client.get_session"):
        # Float
        c = Client(timeout=10.0)
        assert c.timeout is not None
        assert c.timeout.total == 10.0

        # Int
        c = Client(timeout=10)
        assert c.timeout is not None
        assert c.timeout.total == 10.0

        # Timeout object
        c = Client(timeout=Timeout(10))
        assert c.timeout is not None
        assert c.timeout.total == 10

        # None
        c = Client(timeout=None)
        assert c.timeout is None

        # Invalid
        with pytest.raises(TypeError, match="unsupported value"):
            Client(timeout=cast("Any", "invalid"))


def test_context_manager_error(client: Client) -> None:
    """Verify that exceptions raised within the Client context manager are propagated."""
    with pytest.raises(ValueError, match="test"), client:
        raise ValueError("test")


def test_client_init_http_unix(tmp_path: pathlib.Path) -> None:
    """Verify that the HTTP client is initialized with the correct `UnixHTTPConnectionPool` when using the 'http+unix' protocol."""
    socket_path = str(tmp_path / "test")
    with (
        mock.patch("transmission_rpc.client.UnixHTTPConnectionPool") as mock_pool,
        mock.patch.object(Client, "get_session", autospec=True),
    ):
        Client(protocol="http+unix", host=socket_path, path="/transmission/")
        mock_pool.assert_called_with(host=socket_path, timeout=mock.ANY, retries=False)


def test_client_init_path_correction() -> None:
    """Verify that the client corrects the path if it ends with /transmission/."""
    with mock.patch("transmission_rpc.client.urllib3.HTTPConnectionPool") as mock_pool_cls:
        mock_instance = mock_pool_cls.return_value
        # Setup a minimal valid response for the get_session call in __init__
        mock_instance.request.return_value = mock.Mock(
            status=200,
            headers={},
            data=json.dumps(
                {"result": "success", "arguments": {"rpc_version": 17, "version": "1.0", "rpc_version_semver": "1.0.0"}}
            ).encode(),
        )

        Client(path="/transmission/")

        # Verify the URL passed to request
        calls = mock_instance.request.call_args_list
        assert len(calls) > 0
        _, kwargs = calls[0]
        assert kwargs["url"] == "/transmission/rpc"


def test_client_init_https_connection_pool() -> None:
    """Verify that using the https protocol initializes an HTTPSConnectionPool."""
    with (
        mock.patch.object(Client, "get_session", autospec=True),
        mock.patch("transmission_rpc.client.urllib3.HTTPSConnectionPool") as mock_https,
    ):
        Client(protocol="https")
        mock_https.assert_called()


def test_session_close_and_context_manager() -> None:
    """Cover remaining client methods (lifecycle parts) like session_close and context manager behavior."""
    with (
        mock.patch.object(Client, "get_session", autospec=True),
        mock.patch("transmission_rpc.client.urllib3.HTTPConnectionPool") as mock_pool,
    ):
        mock_instance = mock_pool.return_value
        c = Client()
        # Mock request for session_close
        mock_instance.request.return_value = mock.Mock(
            status=200,
            headers={},  # Headers are required because Client validation checks for the session ID key.
            data=json.dumps({"result": "success", "arguments": {}}).encode(),
        )

        # session_close
        c.session_close()
        # Should have called request with session-close
        assert mock_instance.request.call_count >= 1

        # Context manager
        with c:
            pass
        # Should close the pool
        mock_instance.close.assert_called()


@pytest.mark.parametrize(
    ("protocol", "username", "password", "host", "port", "path"),
    [
        (
            "https",
            "a+2da/s a?s=d$",
            "a@as +@45/:&*^",
            "127.0.0.1",
            2333,
            "/transmission/",
        ),
        (
            "http",
            "/",
            None,
            "127.0.0.1",
            2333,
            "/transmission/",
        ),
    ],
)
def test_legacy_client_path_normalization(
    protocol: Literal["http", "https"], username: str, password: str | None, host: str, port: int, path: str
) -> None:
    """
    Verify that the Client correctly parses the URL from the given parameters (Legacy).
    """
    with mock.patch.object(Client, "get_session"):
        client = Client(
            protocol=protocol,
            username=username,
            password=password,
            host=host,
            port=port,
            path=path,
        )

        assert client._path == urljoin(path, "rpc")  # noqa: SLF001


@pytest.mark.parametrize(
    "status_code",
    [401, 403],
)
def test_init_raises_auth_error_on_401_403(status_code: int) -> None:
    """
    Verify that Client raises TransmissionAuthError when the server returns 401 or 403.
    """
    m = mock.Mock(return_value=mock.Mock(status=status_code, data=b""))
    with mock.patch("urllib3.HTTPConnectionPool.request", m), pytest.raises(TransmissionAuthError):
        Client()


def test_client_custom_ca_bundle() -> None:
    """Verify that tls_cert_file is passed to the HTTPSConnectionPool."""
    custom_ca = "/path/to/custom/ca.pem"

    with (
        mock.patch("transmission_rpc.client.Client.get_session"),
        mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
    ):
        Client(protocol="https", tls_cert_file=custom_ca)

        _, kwargs = mock_pool.call_args
        assert kwargs["ca_certs"] == custom_ca


def test_client_default_ca_bundle() -> None:
    """Verify that we fall back to certifi when no tls_cert_file is provided."""
    with (
        mock.patch("transmission_rpc.client.Client.get_session"),
        mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
    ):
        Client(protocol="https")

        _, kwargs = mock_pool.call_args
        assert kwargs["ca_certs"] == certifi.where()


def test_client_tls_verify_disabled() -> None:
    """Verify that tls_verify=False disables certificate and hostname checks."""
    with (
        mock.patch("transmission_rpc.client.Client.get_session"),
        mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
    ):
        Client(protocol="https", tls_verify=False, tls_cert_file="/path/to/custom/ca.pem")

        _, kwargs = mock_pool.call_args
        assert kwargs["cert_reqs"] == "CERT_NONE"
        assert kwargs["assert_hostname"] is False
        assert "ca_certs" not in kwargs


def test_client_tls_verify_default() -> None:
    """Verify that certificates are verified by default."""
    with (
        mock.patch("transmission_rpc.client.Client.get_session"),
        mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
    ):
        Client(protocol="https")

        _, kwargs = mock_pool.call_args
        assert "cert_reqs" not in kwargs
        assert "assert_hostname" not in kwargs


def test_client_env_var_ca_bundle(tmp_path: pathlib.Path) -> None:
    """Verify that we fall back to TRANSMISSION_RPC_PY_CERT_FILE if provided."""
    custom_ca = str(tmp_path / "env-ca.pem")

    with mock.patch.dict("os.environ", {"TRANSMISSION_RPC_PY_CERT_FILE": custom_ca}):
        importlib.reload(transmission_rpc.client)

        with (
            mock.patch("transmission_rpc.client.Client.get_session"),
            mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
        ):
            transmission_rpc.client.Client(protocol="https")

            _, kwargs = mock_pool.call_args
            assert kwargs["ca_certs"] == custom_ca

    importlib.reload(transmission_rpc.client)


def test_client_env_var_tls_verify_disabled() -> None:
    """Verify that TRANSMISSION_RPC_PY_DISABLE_TLS_VERIFY=1 disables verification by default."""
    with mock.patch.dict("os.environ", {"TRANSMISSION_RPC_PY_DISABLE_TLS_VERIFY": "1"}):
        importlib.reload(transmission_rpc.client)

        with (
            mock.patch("transmission_rpc.client.Client.get_session"),
            mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
        ):
            transmission_rpc.client.Client(protocol="https")
            _, kwargs = mock_pool.call_args
            assert kwargs["cert_reqs"] == "CERT_NONE"

            transmission_rpc.client.Client(protocol="https", tls_verify=True)
            _, kwargs = mock_pool.call_args
            assert "cert_reqs" not in kwargs

    importlib.reload(transmission_rpc.client)


def test_client_arg_priority_over_env(tmp_path: pathlib.Path) -> None:
    """Verify that the explicit argument overrides the environment variable."""
    custom_env_ca = str(tmp_path / "env-ca.pem")
    explicit_ca = str(tmp_path / "arg-ca.pem")

    with mock.patch.dict("os.environ", {"TRANSMISSION_RPC_PY_CERT_FILE": custom_env_ca}):
        importlib.reload(transmission_rpc.client)

        with (
            mock.patch("transmission_rpc.client.Client.get_session"),
            mock.patch("urllib3.HTTPSConnectionPool") as mock_pool,
        ):
            transmission_rpc.client.Client(protocol="https", tls_cert_file=explicit_ca)

            _, kwargs = mock_pool.call_args
            assert kwargs["ca_certs"] == explicit_ca

    importlib.reload(transmission_rpc.client)
