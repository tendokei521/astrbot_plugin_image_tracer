"""
图片溯源 — 核心处理逻辑。

流程:
  #搜图 命令 → 指令守卫 → 群聊守卫 → 提取图片（本消息 > 引用消息）→ IQDB 搜图 → Danbooru 详情 → 格式化
"""
from astrbot.api import logger

from .config import ConfigManager
from .sotu_api import (
    extract_image_from_message,
    fetch_danbooru_info,
    search_iqdb,
)


class ImageTracerHandler:
    """图片溯源核心处理类。"""

    def __init__(self, config_manager: ConfigManager):
        self._cfg = config_manager

    # ── 群组检查 ────────────────────────────────────────────

    def _check_group(self, group_id: str) -> bool:
        """检查群组是否允许使用。

        all:     所有群默认启用（除非在 group_configs 中显式关闭）
        partial: 只允许 group_configs 中 enabled=True 的群
        none:    全部禁用
        """
        mode = self._cfg.group_mode
        configs = self._cfg.group_configs

        if mode == "all":
            return configs.get(group_id, {}).get("enabled", True)
        if mode == "none":
            return False
        # partial
        return configs.get(group_id, {}).get("enabled", False)

    # ── 主入口 ──────────────────────────────────────────────

    async def handle_search(self, event) -> str | None:
        """#搜图 命令入口。所有守卫与解析逻辑在此统一处理。

        1. 指令守卫：enable_command_parse 为 False 时静默跳过
        2. 群聊守卫：不在启用群时静默跳过
        3. 图片提取：本消息图片 > 引用消息图片（需 enable_reply_parse 开启）
        4. 搜图流程
        """
        # ── 1. 指令守卫 ─────────────────────────────────────
        if not self._cfg.enable_command_parse:
            return None

        # ── 2. 群聊守卫 ─────────────────────────────────────
        group_id = event.get_group_id()
        if group_id and not self._check_group(str(group_id)):
            return None

        # ── 3. 图片提取 ─────────────────────────────────────
        image_data = await extract_image_from_message(event)

        # 本消息无图片时，尝试从引用消息中提取（需开启引用解析）
        if not image_data and self._cfg.enable_reply_parse:
            from .sotu_api import extract_image_from_reply

            msg_obj = event.message_obj
            raw = getattr(msg_obj, "raw_message", None)
            if raw:
                for seg in raw.get("message", []):
                    if isinstance(seg, dict) and seg.get("type") == "reply":
                        reply_id = seg.get("data", {}).get("id", "")
                        if reply_id:
                            logger.info(f"[ImageTracer] 本消息无图片，尝试从引用消息 {reply_id} 提取")
                            image_data = await extract_image_from_reply(reply_id)
                        break

        if not image_data:
            hint = "未检测到图片"
            if self._cfg.enable_reply_parse:
                hint += "，请直接发送图片或引用(回复)一条图片消息后使用 #搜图"
            else:
                hint += "，请发送图片后使用 #搜图"
            return hint

        # ── 4. 搜图流程 ─────────────────────────────────────
        return await self._do_search(image_data)

    # ── 核心搜图逻辑 ────────────────────────────────────────

    async def _do_search(self, image_data: bytes) -> str:
        """执行搜图流程。"""
        # IQDB 搜图
        iqdb = await search_iqdb(image_data, self._cfg)
        if not iqdb or not iqdb.get("danbooru_url"):
            return "搜图失败，未找到匹配结果"

        sim = iqdb.get("similarity", "?")
        danbooru_url = iqdb.get("danbooru_url", "")

        # Danbooru 详情
        danbooru = None
        danbooru_id = iqdb.get("danbooru_id", "")
        if danbooru_id:
            danbooru = await fetch_danbooru_info(danbooru_id, self._cfg)

        # 构建结果
        lines = [f"图片溯源 [近似度: {sim}]"]

        if danbooru and (danbooru.get("artist") or danbooru.get("characters")):
            if danbooru.get("artist"):
                lines.append(f"画师: {danbooru['artist']}")
            if danbooru.get("characters"):
                lines.append(f"角色: {danbooru['characters']}")
            if danbooru.get("copyright"):
                lines.append(f"分区: {danbooru['copyright']}")
            if danbooru.get("source"):
                lines.append(f"来源: {danbooru['source']}")
        elif iqdb.get("tags"):
            tags = iqdb["tags"]
            tag_list = tags.split()
            artist_tags = [t for t in tag_list if "_(artist)" in t]
            other_tags = [t for t in tag_list if t not in artist_tags][:8]
            if artist_tags:
                lines.append(f"画师标签: {', '.join(a[:3] for a in artist_tags[:3])}")
            if other_tags:
                lines.append(f"标签: {', '.join(other_tags)}")

        if danbooru_url:
            post_url = (danbooru or {}).get("post_url", danbooru_url)
            lines.append(f"Danbooru: {post_url}")

        return "\n".join(lines)
