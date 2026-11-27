"""Config flow: link code, token, discovery, re-link and changing the address."""

from __future__ import annotations

from ipaddress import ip_address
from unittest.mock import patch

import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from custom_components.hepta.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DOMAIN

from .conftest import SERVER_ID, TOKEN, URL

pytestmark = pytest.mark.usefixtures("mock_setup")


@pytest.fixture
def mock_setup():
    """Do not set the entry up during flow tests."""
    with patch("custom_components.hepta.async_setup_entry", return_value=True) as m:
        yield m


@pytest.fixture(autouse=True)
def fast_link():
    """Poll quickly."""
    with patch("custom_components.hepta.config_flow.LINK_POLL_SECONDS", 0):
        yield


async def test_link_with_code(hass: HomeAssistant, hepta: AiohttpClientMocker) -> None:
    """Address -> code shown -> admin enters it -> entry."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "hepta.local:7777/admin/#/", CONF_VERIFY_SSL: True})
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["progress_action"] == "wait_for_link"
    assert result["description_placeholders"]["code"] == "ABC234"
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home Media"
    assert result["result"].unique_id == SERVER_ID
    assert result["data"] == {CONF_URL: URL, CONF_VERIFY_SSL: True, CONF_TOKEN: TOKEN}


async def test_link_with_token(hass: HomeAssistant, hepta: AiohttpClientMocker) -> None:
    """A token pasted from Admin > Smart home skips the code."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_TOKEN] == TOKEN
    assert not any("register" in str(c[1]) for c in hepta.mock_calls)


@pytest.mark.parametrize(
    ("mock", "error"),
    [
        ({"exc": aiohttp.ClientError()}, "cannot_connect"),
        ({"text": "<html>router login</html>"}, "not_hepta"),
        ({"json": {"hello": "world"}}, "not_hepta"),
    ],
)
async def test_bad_address(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, mock: dict, error: str) -> None:
    """Errors are shown on the form."""
    aioclient_mock.get(f"{URL}/api/integrations/discover", **mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_bad_token(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A rejected token."""
    aioclient_mock.get(f"{URL}/api/integrations/discover", json={"serverId": SERVER_ID, "name": "Home Media", "product": "hepta"})
    aioclient_mock.get(f"{URL}/api/ha/info", status=401, json={"error": "A Hepta integration token is required"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_TOKEN: "hpi_nope_" + "y" * 30})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_link_timeout(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Nobody enters the code."""
    aioclient_mock.get(f"{URL}/api/integrations/discover", json={"serverId": SERVER_ID, "name": "Home Media", "product": "hepta"})
    aioclient_mock.post(f"{URL}/api/integrations/register", json={"id": "link1", "code": "ABC234", "pollKey": "k" * 24})
    aioclient_mock.post(f"{URL}/api/integrations/poll", json={"claimed": False, "code": "ABC234"})
    with patch("custom_components.hepta.config_flow.LINK_TIMEOUT_SECONDS", 0.05), patch("custom_components.hepta.config_flow.LINK_POLL_SECONDS", 0.01):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL})
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        await hass.async_block_till_done()
        result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "link_timeout"


async def test_already_configured(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Same server twice."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


DISCOVERY = ZeroconfServiceInfo(
    ip_address=ip_address("192.168.1.20"), ip_addresses=[ip_address("192.168.1.20")], hostname="hepta-012345.local.",
    name="Home Media (012345)._hepta._tcp.local.", port=7777, type="_hepta._tcp.local.",
    properties={"id": SERVER_ID, "version": "0.1.0", "name": "Home Media", "path": "/"},
)


async def test_zeroconf(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Found on the network, confirmed, linked with a code."""
    base = "http://192.168.1.20:7777"
    aioclient_mock.get(f"{base}/api/integrations/discover", json={"serverId": SERVER_ID, "name": "Home Media", "product": "hepta"})
    aioclient_mock.post(f"{base}/api/integrations/register", json={"id": "link1", "code": "XYZ789", "pollKey": "k" * 24})
    aioclient_mock.post(f"{base}/api/integrations/poll", json={"claimed": True, "token": TOKEN})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=DISCOVERY)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == base


async def test_zeroconf_keeps_chosen_address(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A server set up as https://my.hepta.stream is not switched to its LAN address."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id=SERVER_ID, data={CONF_URL: "https://my.hepta.stream", CONF_TOKEN: TOKEN})
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=DISCOVERY)
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_URL] == "https://my.hepta.stream"


async def test_reauth_with_code(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Unlinked in Hepta -> link again."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id=SERVER_ID, data={CONF_URL: URL, CONF_TOKEN: "hpi_old_" + "o" * 30, CONF_VERIFY_SSL: True})
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == TOKEN


async def test_reconfigure(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Moved behind https://my.hepta.stream; a different server is refused."""
    entry.add_to_hass(hass)
    aioclient_mock.get("https://my.hepta.stream/api/integrations/discover", json={"serverId": SERVER_ID, "name": "Home Media", "product": "hepta"})
    aioclient_mock.get("http://other:7777/api/integrations/discover", json={"serverId": "ffffffffffffffff", "name": "Other", "product": "hepta"})
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "other:7777"})
    assert result["reason"] == "wrong_server"
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: "https://my.hepta.stream/"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_URL] == "https://my.hepta.stream"
    assert entry.data[CONF_TOKEN] == TOKEN


def test_normalize_url_keeps_portal_paths() -> None:
    """Hepta Cloud portals live under a path; pasted app pages are dropped."""
    from custom_components.hepta.api import normalize_url

    assert normalize_url("https://app.hepta.stream/cloud/ec8ede8958970") == "https://app.hepta.stream/cloud/ec8ede8958970"
    assert normalize_url("https://app.hepta.stream/cloud/ec8ede8958970/admin/#/integrations") == "https://app.hepta.stream/cloud/ec8ede8958970"
    assert normalize_url("https://my.hepta.stream/steve/") == "https://my.hepta.stream/steve"
    assert normalize_url("192.168.1.20:7777/admin/") == "http://192.168.1.20:7777"
    assert normalize_url("https://my.hepta.stream/") == "https://my.hepta.stream"
