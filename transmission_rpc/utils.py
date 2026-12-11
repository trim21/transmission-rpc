# Copyright (c) 2018-2021 Trim21 <i@trim21.me>
# Copyright (c) 2008-2014 Erik Svensson <erik.public@gmail.com>
# Licensed under the MIT license.
from __future__ import annotations

import base64
import datetime
import pathlib
from typing import BinaryIO

from typing_extensions import deprecated

from transmission_rpc import constants

UNITS = ["B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB"]


def _format_size(size: int) -> tuple[float, str]:
    """
    Format byte size into IEC prefixes, B, KiB, MiB ...
    """
    s = float(size)
    i = 0
    while s >= 1024.0 and i < len(UNITS):
        i += 1
        s /= 1024.0
    return s, UNITS[i]


@deprecated("will be removed in v8 without replacement")
def format_size(size: int) -> tuple[float, str]:
    """Format byte size into IEC prefixes, B, KiB, MiB ..."""
    return _format_size(size)


@deprecated("will be removed in v8 without replacement")
def format_speed(size: int) -> tuple[float, str]:
    """
    Format bytes per second speed into IEC prefixes, B/s, KiB/s, MiB/s ...
    """
    (s, unit) = _format_size(size)
    return s, f"{unit}/s"


def format_timedelta(delta: datetime.timedelta) -> str:
    """
    Format datetime.timedelta into <days> <hours>:<minutes>:<seconds>.
    """
    minutes, seconds = divmod(delta.seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{delta.days:d} {hours:02d}:{minutes:02d}:{seconds:02d}"


@deprecated("import get_torrent_arguments from transmission_rpc.constants instead")
def get_torrent_arguments(rpc_version: int) -> list[str]:
    """Compatibility import for :func:`transmission_rpc.constants.get_torrent_arguments`."""
    return constants.get_torrent_arguments(rpc_version)


def _encode_torrent(torrent: BinaryIO | bytes | pathlib.Path) -> str:
    """Read torrent content and encode it as base64 for the RPC ``metainfo`` argument."""
    if isinstance(torrent, pathlib.Path):
        return base64.b64encode(torrent.read_bytes()).decode("utf-8")
    if isinstance(torrent, bytes):
        return base64.b64encode(torrent).decode("utf-8")
    if hasattr(torrent, "read"):
        return base64.b64encode(torrent.read()).decode("utf-8")
    raise TypeError(
        f"unsupported torrent {torrent!r}: torrent must be a URL str, bytes, a binary file-like object or pathlib.Path"
    )
