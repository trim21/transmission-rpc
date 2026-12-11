Migrating to v8
===============

Version 7.1 provides the replacement APIs needed for most v8 migrations. Run
your test suite with deprecation warnings treated as errors before upgrading::

    pytest -W error::DeprecationWarning

API replacements
----------------

Replace the following v7 APIs before upgrading:

* ``Torrent.hashString`` with ``Torrent.hash_string``.
* ``FileStat.bytesCompleted`` with ``FileStat.bytes_completed``.
* ``TransmissionError.rawResponse`` with ``TransmissionError.raw_response``.
* ``Client.add_torrent(bandwidthPriority=...)`` with ``bandwidth_priority``.
* ``Session.cache_size_mb`` and ``Client.set_session(cache_size_mb=...)`` with
  ``cache_size_mib``.
* ``Session.download_dir_free_space`` with ``Client.free_space(...)``.
* ``Client.start_torrent(..., bypass_queue=True)`` with
  ``Client.start_torrent_now(...)``.
* ``Client.start_all()`` with ``Client.start_torrent()`` without torrent IDs.
* ``transmission_rpc.utils.get_torrent_arguments`` with
  ``transmission_rpc.constants.get_torrent_arguments``.

``format_size`` and ``format_speed`` are removed without replacement. Move
formatting into application code or use a dedicated formatting package.

Other breaking changes
----------------------

The following APIs keep their names but intentionally change their return
semantics in v8. They do not have a cross-version compatibility API:

<<<<<<< HEAD
* ``Torrent.pieces`` returns ``BitMap`` instead of a base64 string.
* ``Torrent.tracker_list`` preserves tracker tiers instead of returning a flat
  list.
* ``Client.port_test()`` returns ``PortTestResult`` instead of ``bool``.
=======
A first pass over your own code before upgrading::

    grep -rnE 'port_test\(|\.pieces\b|tracker_list|\.fields\[' yourpackage

* ``Client.port_test()`` returns ``PortTestResult`` instead of ``bool``. The
  result object is a normal object, so it is always truthy and the old check
  keeps passing even for a closed port. Use ``.port_is_open``::

      # v7
      if client.port_test():
          ...

      # v8
      if client.port_test().port_is_open:
          ...

* ``Torrent.pieces`` returns ``BitMap`` instead of a base64 string. It only
  implements ``get(index) -> bool``, so iterate
  ``range(torrent.piece_count)`` when the whole bitfield is needed. An index
  outside ``range(torrent.piece_count)`` raises ``IndexError``.

* ``Torrent.tracker_list`` preserves tracker tiers as ``list[list[str]]``
  instead of a flat ``list[str]``. Flatten the result when tier information is
  not needed::

      [url for tier in torrent.tracker_list for url in tier]

  ``Session.default_trackers`` and ``Client.set_session(default_trackers=...)``
  use the same tiered ``list[list[str]]``. v7 sent a flat list as one tier,
  which is ``[urls]``; use ``[[url] for url in urls]`` to announce to every
  tracker.

* ``Torrent.progress`` is rounded down, so an unfinished torrent never reports
  ``100.0``. To test for completion, use ``left_until_done == 0``.

* ``Client.get_session()`` returns a snapshot: a ``Session`` no longer
  changes when ``get_session()`` is called again. Call it again to get
  current values.

* Raw RPC dictionaries on ``Container`` subclasses (``Torrent.fields``,
  ``Session.fields``, ...) use snake_case names when talking to Transmission 4.1+
  JSON-RPC 2.0. Public properties already handle both naming schemes. Code that
  reads keys such as ``hashString`` or ``percentDone`` from ``.fields`` directly
  should switch to the corresponding properties; a ``dict.get`` on an old key
  returns ``None`` instead of raising.
>>>>>>> b5f60c9 (fix(client): return `Session` snapshot from `get_session` (#687))

Version 8 requires Python 3.10 or newer and uses urllib3 instead of requests for
HTTP transport. Code which accesses private HTTP client attributes is not
supported across the upgrade.
