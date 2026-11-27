"""Constants for the Hepta integration."""

from __future__ import annotations

from datetime import timedelta
import logging

DOMAIN = "hepta"
LOGGER = logging.getLogger(__package__)

CONF_URL = "url"
CONF_TOKEN = "token"
CONF_VERIFY_SSL = "verify_ssl"

SCAN_INTERVAL = timedelta(seconds=10)
MANUFACTURER = "Sevans Technology"
ZEROCONF_TYPE = "_hepta._tcp.local."
IMAGE_KINDS = ("poster", "backdrop", "thumb")
