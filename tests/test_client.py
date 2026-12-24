import base64
import json
import logging
import pathlib
import time
from typing import Any, cast
from unittest import mock
from urllib.parse import urljoin

import pytest
import yarl
from typing_extensions import Literal

from tests.util import ServerTooLowError, skip_on
from transmission_rpc import DEFAULT_TIMEOUT, LOGGER, from_url
from transmission_rpc.client import Client, ensure_location_str
from transmission_rpc.constants import RpcMethod
from transmission_rpc.error import TransmissionAuthError, TransmissionError
from transmission_rpc.types import File
from transmission_rpc.utils import _encode_torrent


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
def test_client_parse_url(protocol: Literal["http", "https"], username, password, host, port, path):
    with mock.patch("transmission_rpc.client.Client._request"), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client(
            protocol=protocol,
            username=username,
            password=password,
            host=host,
            port=port,
            path=path,
        )
        u = str(
            yarl.URL.build(
                scheme=protocol,
                user=username,
                password=password,
                host=host,
                port=port,
                path=urljoin(path, "rpc"),
            )
        )

        assert client._url == u  # noqa: SLF001


@pytest.mark.parametrize(
    ("url", "username", "password"),
    [
        (
            "http://us%40er:p%40ss%3Aw@127.0.0.1:9092/transmission/rpc",
            "us@er",
            "p@ss:w",
        ),
        (
            "http://127.0.0.1/transmission/rpc",
            None,
            None,
        ),
    ],
)
def test_from_url_decodes_credentials(url, username, password):
    with mock.patch("transmission_rpc.Client") as m:
        from_url(url)

    m.assert_called_once_with(
        protocol="http",
        username=username,
        password=password,
        host="127.0.0.1",
        port=9092 if username else 80,
        path="/transmission/rpc",
        timeout=DEFAULT_TIMEOUT,
        logger=LOGGER,
    )


def hash_to_magnet(h):
    return f"magnet:?xt=urn:btih:{h}"


torrent_hash = "e84213a794f3ccd890382a54a64ca68b7e925433"
magnet_url = f"magnet:?xt=urn:btih:{torrent_hash}"
torrent_hash2 = "9fc20b9e98ea98b4a35e6223041a5ef94ea27809"
torrent_url = "https://github.com/trim21/transmission-rpc/raw/v4.1.0/tests/fixtures/iso.torrent"


def test_client_add_kwargs():
    m = mock.Mock(return_value={"hello": "workd"})
    with mock.patch("transmission_rpc.client.Client._request", m):
        with mock.patch("transmission_rpc.client.Client.get_session"):
            c = Client()
            with pytest.warns(DeprecationWarning, match="bandwidth_priority"):
                c.add_torrent(
                    torrent_url,
                    download_dir="dd",
                    files_unwanted=[1, 2],
                    files_wanted=[3, 4],
                    paused=False,
                    peer_limit=5,
                    priority_high=[6],
                    priority_low=[7],
                    priority_normal=[8],
                    cookies="coo",
                    bandwidthPriority=4,
                )
        m.assert_called_with(
            "torrent-add",
            {
                "filename": torrent_url,
                "download-dir": "dd",
                "files-unwanted": [1, 2],
                "files-wanted": [3, 4],
                "paused": False,
                "peer-limit": 5,
                "priority-high": [6],
                "priority-low": [7],
                "priority-normal": [8],
                "cookies": "coo",
                "bandwidthPriority": 4,
            },
            timeout=None,
        )


def test_client_add_new_bandwidth_priority_name():
    request = mock.Mock(return_value={1: mock.sentinel.torrent})
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()
        assert client.add_torrent(torrent_url, bandwidth_priority=4) is mock.sentinel.torrent

    assert request.call_args.args[1]["bandwidthPriority"] == 4


def test_client_add_rejects_both_bandwidth_priority_names():
    with mock.patch("transmission_rpc.client.Client._request"), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()
        with pytest.raises(ValueError, match="cannot both be set"):
            client.add_torrent(torrent_url, bandwidth_priority=1, bandwidthPriority=1)


def test_start_api_migration():
    request = mock.Mock()
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()

        client.start_torrent(1)
        request.assert_called_with("torrent-start", {}, 1, timeout=None)

        client.start_torrent_now(1)
        request.assert_called_with("torrent-start-now", {}, 1, timeout=None)

        with pytest.warns(DeprecationWarning, match="bypass_queue"):
            client.start_torrent(1, bypass_queue=True)
        request.assert_called_with("torrent-start-now", {}, 1, timeout=None)

        with pytest.warns(DeprecationWarning, match="start_torrent"), mock.patch.object(
            client, "get_torrents", return_value=[]
        ):
            client.start_all()


def test_set_session_cache_size_migration():
    request = mock.Mock()
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()

        client.set_session(cache_size_mib=8)
        assert request.call_args.args[1]["cache-size-mb"] == 8

        with pytest.warns(DeprecationWarning, match="cache_size_mib"):
            client.set_session(cache_size_mb=8)
        assert request.call_args.args[1]["cache-size-mb"] == 8

        with pytest.raises(ValueError, match="cannot both be set"):
            client.set_session(cache_size_mib=8, cache_size_mb=8)


def test_client_add_url():
    request = mock.Mock(return_value={1: mock.sentinel.torrent})
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()
        client.add_torrent(torrent_url)

    assert request.call_args.args[1]["filename"] == torrent_url


def test_client_add_magnet():
    request = mock.Mock(return_value={1: mock.sentinel.torrent})
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()
        client.add_torrent(magnet_url)

    assert request.call_args.args[1]["filename"] == magnet_url


def test_client_add_pathlib_path():
    p = pathlib.Path("tests/fixtures/iso.torrent")
    b64 = base64.b64encode(p.read_bytes()).decode()
    assert _encode_torrent(p) == b64, "should skip handle base64 content"


def test_client_add_read_file_in_base64():
    with open("tests/fixtures/iso.torrent", "rb") as f:
        content = f.read()
        f.seek(0)
        data = _encode_torrent(f)

    assert base64.b64encode(content).decode() == data, "should base64 encode torrent file"


def test_client_add_torrent_bytes():
    with open("tests/fixtures/iso.torrent", "rb") as f:
        content = f.read()
    data = _encode_torrent(content)
    assert base64.b64encode(content).decode() == data, "should base64 bytes"


def test_client_add_torrent_raises_on_invalid_metadata():
    request = mock.Mock(return_value={1: mock.sentinel.torrent})
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()

        with pytest.raises(ValueError, match="Torrent metadata is empty"):
            client.add_torrent(b"")

        with pytest.raises(TypeError, match="torrent must be a URL str"):
            client.add_torrent(cast("Any", object()))


def test_real_add_magnet(tr_client: Client):
    tr_client.add_torrent(magnet_url)
    assert len(tr_client.get_torrents()) == 1, "transmission should has at least 1 task"


def test_real_add_torrent_fd(tr_client: Client):
    with open("tests/fixtures/iso.torrent", "rb") as f:
        tr_client.add_torrent(f)
    assert len(tr_client.get_torrents()) == 1, "transmission should has at least 1 task"


def test_real_add_torrent_http(tr_client: Client):
    tr_client.add_torrent(torrent_url)
    assert len(tr_client.get_torrents()) == 1, "transmission should has at least 1 task"


def test_real_stop(tr_client: Client, fake_hash_factory):
    info_hash = fake_hash_factory()
    url = hash_to_magnet(info_hash)
    tr_client.add_torrent(url)
    tr_client.stop_torrent(info_hash)
    assert len(tr_client.get_torrents()) == 1, "transmission should has only 1 task"
    ret = False

    for _ in range(50):
        time.sleep(0.2)
        if tr_client.get_torrents()[0].status == "stopped":
            ret = True
            break

    assert ret, "torrent should be stopped"


def test_real_torrent_start_all(tr_client: Client, fake_hash_factory):
    tr_client.add_torrent(torrent_url, paused=True, timeout=10)
    for torrent in tr_client.get_torrents():
        assert torrent.stopped or torrent.checking, "all torrent should be stopped"

    with pytest.warns(DeprecationWarning, match="start_torrent"):
        tr_client.start_all()
    for torrent in tr_client.get_torrents():
        assert torrent.downloading or torrent.checking, "all torrent should be downloading"


def test_get_session_returns_snapshot():
    """Verify that a `Session` from `get_session` doesn't change on later calls."""

    def session_response(download_dir: str) -> mock.Mock:
        return mock.Mock(
            status_code=200,
            headers={},
            text=json.dumps(
                {
                    "result": "success",
                    "arguments": {
                        "rpc-version": 17,
                        "version": "4.0.0",
                        "rpc-version-semver": "5.0.0",
                        "download-dir": download_dir,
                    },
                }
            ),
        )

    m = mock.Mock(
        side_effect=[
            session_response("/init"),
            session_response("/old"),
            session_response("/new"),
        ]
    )
    with mock.patch("requests.Session.post", m):
        client = Client()
        session = client.get_session()
        client.get_session()

    assert session.download_dir == "/old"


def test_real_session_get(tr_client: Client):
    tr_client.get_session()


def test_real_free_space(tr_client: Client):
    session = tr_client.get_session()
    tr_client.free_space(session.download_dir)


def test_real_session_stats(tr_client: Client):
    tr_client.session_stats()


def test_wrong_logger():
    with pytest.raises(TypeError):
        Client(logger="something")


def test_real_torrent_attr_type(tr_client: Client):
    with open("tests/fixtures/iso.torrent", "rb") as f:
        tr_client.add_torrent(f)
    for torrent in tr_client.get_torrents():
        assert isinstance(torrent.id, int)
        assert isinstance(torrent.name, str)


def test_real_torrent_get_files(tr_client: Client):
    with open("tests/fixtures/iso.torrent", "rb") as f:
        tr_client.add_torrent(f)
    assert len(tr_client.get_torrents()) == 1, "transmission should has at least 1 task"
    for torrent in tr_client.get_torrents():
        for file in torrent.get_files():
            assert isinstance(file, File)


@pytest.mark.parametrize(
    "status_code",
    [401, 403],
)
def test_raise_unauthorized(status_code):
    response = mock.Mock(status_code=status_code)
    response.request.headers = {}
    m = mock.Mock(return_value=response)
    with mock.patch("requests.Session.post", m), pytest.raises(TransmissionAuthError):
        Client()


def test_http_query_does_not_log_credentials():
    logger = mock.Mock(spec=logging.Logger)
    response = mock.Mock(status_code=200, text="{}", headers={})
    with mock.patch("transmission_rpc.client.Client.get_session"), mock.patch(
        "requests.Session.post", return_value=response
    ):
        client = Client(username="user1", password="secret2", logger=logger)  # noqa: S106
        client._http_query({})  # noqa: SLF001

    logged = repr(logger.debug.call_args_list)
    assert "user1" not in logged
    assert "secret2" not in logged


def test_http_query_does_not_log_authorization_header():
    logger = mock.Mock(spec=logging.Logger)
    response = mock.Mock(status_code=401, text="", headers={})
    response.request.headers = {"Authorization": "Basic dXNlcjpwYXNz"}
    with mock.patch("transmission_rpc.client.Client.get_session"), mock.patch(
        "requests.Session.post", return_value=response
    ):
        client = Client(username="user1", password="secret2", logger=logger)  # noqa: S106
        with pytest.raises(TransmissionAuthError):
            client._http_query({})  # noqa: SLF001

    logged = repr(logger.debug.call_args_list)
    assert "dXNlcjpwYXNz" not in logged
    assert "******" in logged


def test_request_does_not_log_request_on_invalid_json():
    logger = mock.Mock(spec=logging.Logger)
    response = mock.Mock(status_code=200, text="not json", headers={})
    with mock.patch("transmission_rpc.client.Client.get_session"), mock.patch(
        "requests.Session.post", return_value=response
    ):
        client = Client(logger=logger)
        with pytest.raises(TransmissionError, match="failed to parse response"):
            client._request(RpcMethod.TorrentGet, {"cookies": "secret-cookie"})  # noqa: SLF001

    logger.exception.assert_called_once_with("failed to parse response as json")
    assert "secret-cookie" not in repr(logger.exception.call_args_list)


def test_http_error_status():
    """Verify that a non-200 response (e.g. from a proxy) raises with its status."""
    init_response = mock.Mock(
        status_code=200,
        headers={},
        text=json.dumps(
            {
                "result": "success",
                "arguments": {"rpc-version": 17, "version": "4.0.0", "rpc-version-semver": "5.0.0"},
            }
        ),
    )
    error_response = mock.Mock(status_code=413, reason="Request Entity Too Large", headers={})
    m = mock.Mock(side_effect=[init_response, error_response])
    with mock.patch("requests.Session.post", m), pytest.raises(
        TransmissionError, match="HTTP 413 Request Entity Too Large"
    ):
        Client().add_torrent(b"torrent")


def test_change_torrent_flattens_tracker_replace():
    m = mock.Mock()
    pairs = [(0, "https://a.example/announce"), (2, "https://b.example/announce")]
    with mock.patch("transmission_rpc.client.Client._request", m), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        Client().change_torrent(1, tracker_replace=iter(pairs))

    assert m.call_args.args[1]["trackerReplace"] == [
        0,
        "https://a.example/announce",
        2,
        "https://b.example/announce",
    ]


def test_ensure_location_str_relative():
    with pytest.raises(ValueError, match="relative"):
        ensure_location_str(pathlib.Path("."))


def test_ensure_location_str_absolute():
    ensure_location_str(pathlib.Path(".").absolute())


@skip_on(ServerTooLowError, "group methods is added in rpc version 17")
def test_groups(tr_client: Client):
    if tr_client.get_session().rpc_version < 17:
        raise ServerTooLowError

    tr_client.set_group("test.1")
    groups = tr_client.get_groups()

    assert "test.1" in groups


def test_single_string_arguments_are_not_split_into_characters():
    """A single string for a string-list argument is one item, like ``labels`` already is."""
    request = mock.Mock(return_value={"torrents": [], "removed": [], "group": []})
    with mock.patch("transmission_rpc.client.Client._request", request), mock.patch(
        "transmission_rpc.client.Client.get_session"
    ):
        client = Client()

        request.return_value = {"torrents": [{"id": 1, "hashString": "abc"}]}
        client.get_torrent(1, arguments="name")
        assert sorted(request.call_args.args[1]["fields"]) == ["hashString", "id", "name"]

        request.return_value = {"torrents": [], "removed": [], "group": []}
        client.get_torrents(arguments="name")
        assert sorted(request.call_args.args[1]["fields"]) == ["hashString", "id", "name"]

        client.get_recently_active_torrents(arguments="name")
        assert sorted(request.call_args.args[1]["fields"]) == ["hashString", "id", "name"]

        client.change_torrent(1, tracker_add="https://tracker.example/announce")
        assert request.call_args.args[1]["trackerAdd"] == ["https://tracker.example/announce"]

        client.get_groups("test_g")
        assert request.call_args.args[1]["group"] == ["test_g"]
