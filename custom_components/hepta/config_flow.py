"""Set up Hepta: find the server, then link it with a code (like a TV) or a token."""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import HeptaAuthError, HeptaClient, HeptaConnectionError, HeptaError, normalize_url
from .const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DOMAIN, LOGGER

LINK_POLL_SECONDS = 2.0
LINK_TIMEOUT_SECONDS = 900.0
TOKEN = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Optional(CONF_VERIFY_SSL, default=True): bool,
        vol.Optional(CONF_TOKEN): TOKEN,
    }
)
RECONFIGURE_SCHEMA = vol.Schema({vol.Required(CONF_URL): str, vol.Optional(CONF_VERIFY_SSL, default=True): bool})


class HeptaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for Hepta."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._url = ""
        self._verify = True
        self._name = "Hepta"
        self._server_id: str | None = None
        self._link: dict[str, Any] | None = None
        self._link_task: asyncio.Task[str] | None = None
        self._token: str | None = None

    def _client(self, token: str | None = None) -> HeptaClient:
        return HeptaClient(async_get_clientsession(self.hass, verify_ssl=self._verify), self._url, token, self._verify)

    async def _discover(self, url: str, verify: bool) -> str | None:
        """Check the address points at Hepta. Returns an error key or None."""
        try:
            self._url = normalize_url(url)
        except ValueError:
            return "cannot_connect"
        self._verify = verify
        try:
            client = self._client()
            info = await client.discover()
            self._url = client.url   # where the server really is, after any forwarding
        except HeptaConnectionError:
            return "cannot_connect"
        except HeptaError:
            return "not_hepta"
        if not isinstance(info, dict) or info.get("product") != "hepta" or not info.get("serverId"):
            return "not_hepta"
        self._server_id = str(info["serverId"])
        self._name = info.get("name") or "Hepta"
        return None

    async def _check_token(self, token: str) -> str | None:
        try:
            info = await self._client(token).info()
        except HeptaAuthError:
            return "invalid_auth"
        except HeptaConnectionError:
            return "cannot_connect"
        except HeptaError:
            return "unknown"
        if self._server_id and info.get("serverId") != self._server_id:
            return "invalid_auth"
        return None

    def _create(self, token: str) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._name, data={CONF_URL: self._url, CONF_VERIFY_SSL: self._verify, CONF_TOKEN: token}
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the address (and optionally a token)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if err := await self._discover(user_input[CONF_URL], user_input.get(CONF_VERIFY_SSL, True)):
                errors["base"] = err
            else:
                await self.async_set_unique_id(self._server_id)
                self._abort_if_unique_id_configured(updates={CONF_URL: self._url, CONF_VERIFY_SSL: self._verify})
                if token := (user_input.get(CONF_TOKEN) or "").strip():
                    if err := await self._check_token(token):
                        errors["base"] = err
                    else:
                        return self._create(token)
                else:
                    return await self.async_step_link()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, {k: v for k, v in (user_input or {}).items() if k != CONF_TOKEN}),
            errors=errors,
            description_placeholders={"local_example": "http://192.168.1.20:7777", "cloud_example": "https://my.hepta.stream/yourname"},
        )

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Found on the network (_hepta._tcp)."""
        server_id = discovery_info.properties.get("id")
        if not server_id:
            return self.async_abort(reason="not_hepta")
        await self.async_set_unique_id(server_id)
        self._abort_if_unique_id_configured()        # keep the address the user chose (it may be https / a tunnel)
        host = discovery_info.host
        if ":" in host:
            host = f"[{host}]"
        self._url = f"http://{host}:{discovery_info.port}"
        self._server_id = server_id
        self._name = discovery_info.properties.get("name") or "Hepta"
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm adding a discovered server."""
        if user_input is not None:
            if err := await self._discover(self._url, True):
                return self.async_abort(reason=err)
            return await self.async_step_link()
        self._set_confirm_only()
        return self.async_show_form(step_id="zeroconf_confirm", description_placeholders={"name": self._name, "url": self._url})

    async def async_step_link(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show a code; an admin enters it in Hepta (Admin > Smart home)."""
        if self._link_task is None:
            try:
                self._link = await self._client().register(f"Home Assistant ({self.hass.config.location_name})")
            except HeptaError:
                return self.async_abort(reason="cannot_connect")
            self._link_task = self.hass.async_create_task(self._wait_for_link(), eager_start=False)
        if not self._link_task.done():
            return self.async_show_progress(
                step_id="link",
                progress_action="wait_for_link",
                progress_task=self._link_task,
                description_placeholders={"code": self._link["code"], "admin_url": f"{self._url}/admin/#/integrations"},
            )
        try:
            self._token = self._link_task.result()
        except (TimeoutError, HeptaError) as err:
            LOGGER.debug("Hepta link did not finish: %s", err)
            return self.async_show_progress_done(next_step_id="link_failed")
        return self.async_show_progress_done(next_step_id="finish")

    async def _wait_for_link(self) -> str:
        assert self._link is not None
        client = self._client()
        async with asyncio.timeout(LINK_TIMEOUT_SECONDS):
            while True:
                try:
                    r = await client.poll(self._link["id"], self._link["pollKey"])
                except HeptaConnectionError:
                    r = {}
                if r.get("claimed") and r.get("token"):
                    return str(r["token"])
                await asyncio.sleep(LINK_POLL_SECONDS)

    async def async_step_link_failed(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The code was not entered in time."""
        return self.async_abort(reason="link_timeout")

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Linked."""
        assert self._token
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(self._get_reauth_entry(), data_updates={CONF_TOKEN: self._token})
        return self._create(self._token)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Hepta stopped accepting the token (unlinked in Admin > Smart home)."""
        self._url = entry_data[CONF_URL]
        self._verify = entry_data.get(CONF_VERIFY_SSL, True)
        self._server_id = self._get_reauth_entry().unique_id
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Link again with a code, or paste a token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if token := (user_input.get(CONF_TOKEN) or "").strip():
                if err := await self._check_token(token):
                    errors["base"] = err
                else:
                    return self.async_update_reload_and_abort(self._get_reauth_entry(), data_updates={CONF_TOKEN: token})
            else:
                return await self.async_step_link()
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Optional(CONF_TOKEN): TOKEN}),
            errors=errors,
            description_placeholders={"url": self._url},
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address (e.g. moved to https://my.hepta.stream)."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if err := await self._discover(user_input[CONF_URL], user_input.get(CONF_VERIFY_SSL, True)):
                errors["base"] = err
            else:
                await self.async_set_unique_id(self._server_id)
                self._abort_if_unique_id_mismatch(reason="wrong_server")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_URL: self._url, CONF_VERIFY_SSL: self._verify})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(RECONFIGURE_SCHEMA, user_input or dict(entry.data)),
            errors=errors,
        )
