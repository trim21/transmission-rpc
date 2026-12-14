.. transmission-rpc documentation master file, created by
    sphinx-quickstart on Fri Oct  5 09:29:21 2018.
    You can adapt this file completely to your liking, but it should at least
    contain the root `toctree` directive.

Welcome to transmission-rpc's documentation!
============================================

:code:`transmission-rpc` is a python3 library
to help your control your transmission daemon remotely.

quick start
-------------------------

.. literalinclude:: examples/quick-start.py

.. seealso::

   :py:meth:`transmission_rpc.Client.add_torrent`

Example
=======

Filter files

.. literalinclude:: examples/change_torrent_file.py

Move Torrent Data

.. literalinclude:: examples/move_torrent_data.py

Set Upload/Download Speed Limit

.. literalinclude:: examples/set_download_upload_speed.py

Arguments
-------------------

Each method has its own arguments.
You can pass arguments as kwargs when you call methods.

Use snake_case names, as in Transmission 4.1+ RPC,
for example :code:`download_dir`:

.. code-block :: python

    from transmission_rpc import Client

    Client().add_torrent(torrent_url, download_dir='/path/to/download/dir')

:code:`transmission-rpc` sends :code:`{"download_dir": "/path/to/download/dir"}`
to Transmission 4.1+, and converts names to their legacy form
(:code:`download-dir`, or camelCase for some fields) for older daemons.


you can find rpc version by transmission version from
`transmission rpc docs <https://github.com/transmission/transmission/blob/main/docs/rpc-spec.md#5-protocol-versions>`_


.. toctree::
    :maxdepth: 2
    :caption: Contents:

    client.rst
    migration-v8.rst
    torrent.rst
    enum.rst
    session.rst
    errors.rst
    utils.rst

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
