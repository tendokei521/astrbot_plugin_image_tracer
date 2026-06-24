"""
图片溯源 — IQDB 搜图 + Danbooru 详情 + JMComic 搜索。

流程:
  1. 获取图片二进制
  2. curl_cffi multipart POST iqdb.org → 解析 HTML 结果
  3. 提取 danbooru 链接 → 请求 danbooru JSON API → 获取标签/画师/角色
  4. 在 JMComic 中搜索提取的标签
"""
import base64
import os
import re
import time
from typing import Any

import aiohttp
from bs4 import BeautifulSoup
from curl_cffi import CurlMime
from curl_cffi.requests import AsyncSession

from astrbot.api import logger

IQDB_URL = "https://www.iqdb.org/"
DANBOORU_POST_JSON_RE = re.compile(r"danbooru\.donmai\.us/posts/(\d+)")


# ═══════════════════════════════════════════════════════════════
# IQDB 搜图
# ═══════════════════════════════════════════════════════════════

async def search_iqdb(image_data: bytes, config) -> dict[str, Any] | None:
    """使用 IQDB 搜索图片，返回最佳匹配信息。

    Args:
        image_data: 图片二进制数据
        config: ConfigManager 实例，从中获取 proxy_address

    Returns:
        {"similarity": "95%", "danbooru_url": "https://...", "danbooru_id": "123456",
         "source_url": "https://...", "thumbnail_url": "https://..."}
    """
    proxy_url = config.proxy_address if config else "http://127.0.0.1:7897"

    logger.info(f"[IQDB] 开始搜图 image_size={len(image_data)} bytes")
    mp = CurlMime()
    mp.addpart(name="file", content_type="application/octet-stream",
               filename="image.jpg", data=image_data)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": "https://www.iqdb.org/",
    }

    t0 = time.monotonic()
    async with AsyncSession(impersonate="chrome124", proxy=proxy_url) as session:
        try:
            response = await session.post(
                IQDB_URL, headers=headers, multipart=mp, timeout=90,
            )
            elapsed = time.monotonic() - t0
            if response.status_code != 200:
                logger.error(f"[IQDB] HTTP {response.status_code} ({elapsed:.1f}s)")
                return None
            logger.info(f"[IQDB] 响应 {len(response.text)} 字节 ({elapsed:.1f}s)")
            return _parse_iqdb_html(response.text)
        except Exception as e:
            elapsed = time.monotonic() - t0
            logger.error(f"[IQDB] 请求异常 ({elapsed:.1f}s): {e}")
            return None


def _parse_iqdb_html(html: str) -> dict[str, Any] | None:
    """解析 IQDB 结果页 HTML，提取最佳匹配的 danbooru 链接和标签。

    IQDB 结构:
      #pages > div           — 每个结果一个 div
        div[0]                — "Your image"（跳过）
        div[1]                — "Best match"
          table > tr > td.image > a[href=//danbooru.donmai.us/posts/...]
            img[title="Rating: g Tags: ..."]
          tr: 3035×4299 [Unrated]
          tr: 91% similarity
    """
    soup = BeautifulSoup(html, "lxml")
    page_divs = soup.select("#pages > div")

    best = None
    # 跳过第一个 div（Your image），从第二个开始是匹配结果
    for div in page_divs[1:]:
        # 找 danbooru 链接（img 的父级 a 标签）
        danbooru_url = ""
        tags = ""
        img_el = div.select_one("td.image img")
        if img_el:
            # img title 包含 tags: "Rating: g Tags: ... 1boy 1girl ..."
            title = img_el.get("title", "")
            tag_match = re.search(r"Tags:\s*(.+)", title)  # pyright: ignore[reportCallIssue, reportArgumentType]
            if tag_match:
                tags = tag_match.group(1)
            # 父级 a 标签的 href
            parent_a = img_el.find_parent("a")
            if parent_a:
                href = parent_a.get("href", "")
                if href.startswith("//"):
                    href = "https:" + href  # pyright: ignore[reportOperatorIssue]
                if "danbooru.donmai.us" in href:  # pyright: ignore[reportOperatorIssue]
                    danbooru_url = href

        # 若没找到 danbooru，尝试所有链接
        if not danbooru_url:
            for a in div.select("a"):
                href = a.get("href", "")
                if "danbooru.donmai.us/posts/" in href:  # pyright: ignore[reportOperatorIssue]
                    if href.startswith("//"):
                        href = "https:" + href  # pyright: ignore[reportOperatorIssue]
                    danbooru_url = href
                    break

        # 相似度
        sim_text = div.get_text()
        sim_match = re.search(r"(\d+)%\s*similarity", sim_text)
        similarity = f"{sim_match.group(1)}%" if sim_match else "?"

        # 取第一个（最佳匹配）
        if not best:
            best = {
                "similarity": similarity,
                "danbooru_url": danbooru_url,
                "tags": tags,
            }

    if not best:
        return None

    # 提取 danbooru ID: //danbooru.donmai.us/posts/11332495
    if best["danbooru_url"]:
        m = DANBOORU_POST_JSON_RE.search(best["danbooru_url"])
        best["danbooru_id"] = m.group(1) if m else ""
    else:
        best["danbooru_id"] = ""

    return best


# ═══════════════════════════════════════════════════════════════
# Danbooru 详情
# ═══════════════════════════════════════════════════════════════

async def fetch_danbooru_info(post_id: str, config) -> dict[str, Any] | None:
    """从 Danbooru 获取帖子详情。

    Args:
        post_id: Danbooru 帖子 ID
        config: ConfigManager 实例，从中获取 proxy_address
    """
    if not post_id:
        return None

    proxy_url = config.proxy_address if config else "http://127.0.0.1:7897"

    post_url = f"https://danbooru.donmai.us/posts/{post_id}"

    html_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    t0 = time.monotonic()
    async with AsyncSession(impersonate="chrome124", proxy=proxy_url) as session:
        try:
            response = await session.get(post_url, headers=html_headers, timeout=30)
            elapsed = time.monotonic() - t0
            if response.status_code != 200:
                logger.warning(f"[Danbooru] HTML HTTP {response.status_code} ({elapsed:.1f}s)")
                return None
            logger.info(f"[Danbooru] HTML 响应 {len(response.text)} 字节 ({elapsed:.1f}s)")
            return _parse_danbooru_html(response.text, post_id)
        except Exception as e:
            elapsed = time.monotonic() - t0
            logger.error(f"[Danbooru] HTML 请求异常 ({elapsed:.1f}s): {e}")
            return None


def _parse_danbooru_html(html: str, post_id: str) -> dict[str, Any] | None:
    """解析 Danbooru 帖子 HTML 页面，提取标签/来源/画师等。"""
    soup = BeautifulSoup(html, "lxml")

    # 标签列表: h3.artist-tag-list → ul a.search-tag
    artist = _extract_tag_list(soup, "artist")
    copyright_ = _extract_tag_list(soup, "copyright")
    characters = _extract_tag_list(soup, "character")

    # 来源: #post-info-source a
    source_el = soup.select_one("#post-info-source a")
    source = source_el.get("href", "") if source_el else ""

    # 评分: #post-info-rating
    rating_el = soup.select_one("#post-info-rating")
    rating = rating_el.get_text(strip=True).replace("Rating: ", "") if rating_el else "?"

    # 图片: og:image
    og_img = soup.select_one("meta[property='og:image']")
    image_url = og_img.get("content", "") if og_img else ""

    return {
        "artist": artist,
        "characters": characters,
        "copyright": copyright_,
        "source": source,
        "rating": rating,
        "image_url": image_url,
        "post_url": f"https://danbooru.donmai.us/posts/{post_id}",
    }


def _extract_tag_list(soup: BeautifulSoup, tag_type: str) -> str:
    """提取指定类型的标签列表，空格分隔。"""
    tags = []
    h3 = soup.select_one(f"h3.{tag_type}-tag-list")
    if h3:
        ul = h3.find_next("ul")
        if ul:
            for a in ul.select("a.search-tag"):
                text = a.get_text(strip=True)
                if text and text != "...":
                    tags.append(text)
    return " ".join(tags)


# ═══════════════════════════════════════════════════════════════
# JMComic 搜索
# ═══════════════════════════════════════════════════════════════

def _init_jm_option(data_dir: str, proxy: str = ""):
    import jmcomic
    os.makedirs(data_dir, exist_ok=True)
    option_file = os.path.join(data_dir, "option.yml")
    config_content = f"dir_rule:\n  base_dir: {data_dir}\n"
    if proxy:
        config_content += f"""
client:
  postman:
    meta_data:
      proxies:
        http: {proxy}
        https: {proxy}
"""
    with open(option_file, "w", encoding="utf-8") as f:
        f.write(config_content)
    return jmcomic.create_option_by_file(option_file)


async def search_jm_by_keyword(keyword: str, data_dir: str, proxy: str = "", page: int = 1) -> list[dict]:
    import asyncio as _asyncio

    def _search():
        option = _init_jm_option(data_dir, proxy)
        client = option.new_jm_client()
        try:
            return client.search_site(keyword, page=page)
        except Exception as e:
            logger.error(f"[JM] 搜索异常: {e}")
            return []

    results = await _asyncio.to_thread(_search)
    if not results:
        return []

    data = []
    if hasattr(results, "content"):
        for album_id, album_info in results.content:  # pyright: ignore[reportAttributeAccessIssue]
            if isinstance(album_info, dict):
                data.append({
                    "id": album_id,
                    "title": album_info.get("name", album_info.get("title", "未知")),
                    "author": album_info.get("author", "未知"),
                })
    if not data:
        for album in results:
            if hasattr(album, "album_id"):
                data.append({
                    "id": album.album_id,
                    "title": getattr(album, "title", "未知"),
                    "author": getattr(album, "author", "未知"),
                })
    return data


# ═══════════════════════════════════════════════════════════════
# 从 AstrBot 消息提取图片
# ═══════════════════════════════════════════════════════════════

async def extract_image_from_message(event) -> bytes | None:
    """从 AstrBot 消息事件中提取图片二进制数据（仅本消息中的图片段）。

    引用消息的图片提取由 handler 层在 enable_reply_parse 守卫后调用 extract_image_from_reply。
    """
    msg_obj = event.message_obj
    raw = getattr(msg_obj, "raw_message", None)
    if raw is None:
        return None

    for seg in raw.get("message", []):
        if isinstance(seg, dict) and seg.get("type") == "image":
            image_data = await _extract_image_segment(seg)
            if image_data:
                return image_data

    return None


async def extract_image_from_reply(reply_message_id) -> bytes | None:
    """从被引用的消息中提取图片二进制数据。"""
    from .napcat_api import napcat

    try:
        message_id_int = int(reply_message_id)
    except (ValueError, TypeError):
        logger.warning(f"[Soutu] 无效的引用消息 ID: {reply_message_id}")
        return None

    if not napcat.is_ready:
        logger.warning("[Soutu] NapCat 未就绪，无法获取引用消息")
        return None

    reply_msg = await napcat.get_msg(message_id_int)
    if not reply_msg:
        logger.warning(f"[Soutu] 获取引用消息失败: id={reply_message_id}")
        return None

    # get_msg 返回格式: {"data": {"message": [...]}} 或 {"message": [...]}
    message_data = reply_msg.get("data", reply_msg)
    message_segments = message_data.get("message", [])

    for seg in message_segments:
        if isinstance(seg, dict) and seg.get("type") == "image":
            image_data = await _extract_image_segment(seg)
            if image_data:
                logger.info(f"[Soutu] 从引用消息 {reply_message_id} 中提取到图片")
                return image_data

    return None


async def _extract_image_segment(seg: dict) -> bytes | None:
    """从单个消息段（image 类型）中提取图片二进制。"""
    url = seg.get("data", {}).get("url", "")
    if url:
        return await _download_image(url)

    b64 = seg.get("data", {}).get("file", "")
    if b64 and b64.startswith("base64://"):
        return base64.b64decode(b64[len("base64://"):])

    return None


async def _download_image(url: str) -> bytes | None:
    t0 = time.monotonic()
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    logger.info(f"[Soutu] 下载图片 {len(data)} bytes ({time.monotonic() - t0:.1f}s)")
                    return data
    except Exception as e:
        logger.error(f"[Soutu] 下载图片失败 ({time.monotonic() - t0:.1f}s): {e}")
    return None
