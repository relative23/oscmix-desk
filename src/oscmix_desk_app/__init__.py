"""The desktop app of oscmix-desk: a mixer window for the Fireface UCX II.

The app is a second program beside the service. It needs a toolkit
(Slint), which the service and the command line never load: nothing in
``oscmix_desk`` imports this package, and inside it only ``adapter``
imports the toolkit. Everything the window shows is decided in plain
modules (``values``, ``mixer``, ``demo``) that are tested without a
window.
"""
