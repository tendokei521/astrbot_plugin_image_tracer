"""
图片溯源插件 — 入口。

功能:
  #搜图 — 发送图片后通过 IQDB 溯源，获取 Danbooru 画师/角色/作品信息

依赖:
  - curl_cffi, aiohttp, beautifulsoup4, lxml
"""
import os

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star
from astrbot.core.utils.astrbot_path import get_astrbot_config_path

from .config import DEFAULT_CONFIG, AstrPluginConfig, ConfigManager
from .main_handler import ImageTracerHandler
from .napcat_api import napcat
from .web_routes import WebAPIRegistrar


class ImageTracerPlugin(Star):
    """图片溯源插件。"""

    def __init__(self, context: Context):
        super().__init__(context)

        self._cfg = ConfigManager(AstrPluginConfig(
            os.path.join(get_astrbot_config_path(), "astrbot_plugin_image_tracer_config.json"),
            DEFAULT_CONFIG,
            True,
        ))
        self._handler = ImageTracerHandler(config_manager=self._cfg)

        # 注册 WebUI API 路由
        self._web_api = WebAPIRegistrar(config_manager=self._cfg)
        self._web_api.register(self.context)

    # ── 生命周期 ─────────────────────────────────────────────

    async def _ensure_napcat(self):
        """调用 napcat 方法，加载平台实例。"""
        if napcat.is_ready:
            return
        try:
            await napcat.preload_napcat(self.context)
        except Exception as e:
            logger.warning(f"[ImageTracer] NapCat实例加载失败: {e}")

    @filter.on_platform_loaded()
    async def on_platform_loaded(self):
        await self._ensure_napcat()

    @filter.on_plugin_error()
    async def on_plugin_error(self):
        logger.debug(f"[ImageTracer] 未知的插件错误，napcat:{napcat.is_ready}")

    async def initialize(self):
        await self._ensure_napcat()

    async def terminate(self):
        await self._cfg.save()

    # ── 命令 ─────────────────────────────────────────────────

    @filter.command("搜图")
    async def cmd_search(self, event: AstrMessageEvent):
        """#搜图 — 入口，所有守卫与解析逻辑在 handler 内统一处理。"""
        result = await self._handler.handle_search(event)
        if result:
            yield event.plain_result(result)
