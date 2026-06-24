"""
前端配置页的后端 API 路由。
"""
from .napcat_api import napcat


class WebAPIRegistrar:
    """注册前端配置页所需的后端 API 路由。"""

    def __init__(self, config_manager):
        self._cfg = config_manager

    def register(self, context):
        from quart import jsonify, request

        # ── GET groups ─────────────────────────────────────────

        async def handle_get_groups():
            """获取群列表及每个群的启用配置。"""
            if not napcat.is_ready:
                return jsonify(
                    {"ok": False, "error": "NapCat not ready", "groups": []}
                )

            resp = await napcat.get_group_list()
            if not resp:
                return jsonify(
                    {"ok": False, "error": "Failed to fetch group list", "groups": []}
                )

            if isinstance(resp, list):
                raw_groups = resp
            elif isinstance(resp, dict):
                raw_groups = resp.get("data", [])
                if not isinstance(raw_groups, list):
                    raw_groups = []
            else:
                raw_groups = []

            group_configs = self._cfg.group_configs
            groups = []
            for g in raw_groups:
                gid = str(g.get("group_id", ""))
                if not gid:
                    continue
                cfg = group_configs.get(gid, {})
                groups.append(
                    {
                        "group_id": gid,
                        "group_name": g.get("group_name", ""),
                        "member_count": g.get("member_count", 0),
                        "max_member_count": g.get("max_member_count", 0),
                        "enabled": cfg.get("enabled", True),
                        "index": cfg.get("index", len(groups)),
                    }
                )

            groups.sort(key=lambda x: x["index"])
            return jsonify(
                {"ok": True, "groups": groups, "group_mode": self._cfg.group_mode}
            )

        # ── GET config ─────────────────────────────────────────

        async def handle_get_config():
            """获取当前插件配置。"""
            return jsonify({"ok": True, "config": self._cfg.to_dict()})

        # ── POST config ────────────────────────────────────────

        async def handle_save_config():
            """保存插件配置。"""
            try:
                data = await request.get_json()
            except Exception:
                return jsonify({"ok": False, "error": "Invalid JSON"})

            if data is None:
                return jsonify({"ok": False, "error": "Empty request body"})

            if "enable_command_parse" in data:
                self._cfg.enable_command_parse = bool(data["enable_command_parse"])
            if "enable_reply_parse" in data:
                self._cfg.enable_reply_parse = bool(data["enable_reply_parse"])
            if "proxy_address" in data:
                self._cfg.proxy_address = str(data["proxy_address"])
            if "group_mode" in data:
                self._cfg.group_mode = data["group_mode"]
            if "group_configs" in data:
                self._cfg.group_configs = data["group_configs"]

            await self._cfg.save()
            return jsonify({"ok": True})

        # ── 注册路由 ──────────────────────────────────────────

        context.register_web_api(
            route="astrbot_plugin_image_tracer/groups",
            view_handler=handle_get_groups,
            methods=["GET"],
            desc="获取群列表及搜图配置",
        )
        context.register_web_api(
            route="astrbot_plugin_image_tracer/config",
            view_handler=handle_get_config,
            methods=["GET"],
            desc="获取插件配置",
        )
        context.register_web_api(
            route="astrbot_plugin_image_tracer/config",
            view_handler=handle_save_config,
            methods=["POST"],
            desc="保存插件配置",
        )
