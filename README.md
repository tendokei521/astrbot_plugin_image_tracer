# 图片溯源 (Image Tracer)

通过 [IQDB](https://www.iqdb.org/) 搜图引擎溯源图片，并在 [Danbooru](https://danbooru.donmai.us/) 获取画师、角色、作品等信息。

## 功能

- **#搜图 指令** — 发送图片 + `#搜图` 命令，自动搜索图片来源
- **引用解析** — 开启后，引用（回复）一条图片消息即可搜图，无需重复发送图片
- **WebUI 配置** — 可视化设置面板，实时调整参数无需重启

## 安装

将插件文件夹放入 AstrBot 的 `data/plugins/` 目录，重启 AstrBot 即可。

### 依赖

```bash
pip install curl_cffi aiohttp beautifulsoup4 lxml
```

插件会自动安装缺失依赖。

## 使用方式

### 基础用法

1. 向机器人**发送一张图片**
2. 在同一消息中附带 `#搜图` 指令

```
[图片] #搜图
```

### 引用搜图（需开启 `enable_reply_parse`）

1. 引用（回复）群内的一条图片消息
2. 附带 `#搜图` 指令

```
> [引用的图片消息]
#搜图
```

> **优先级**：如果当前消息同时包含图片和引用，优先解析当前消息中的图片。

### 返回示例

```
图片溯源 [近似度: 95%]
画师: kamesys
角色: kei (blue archive)
分区: blue archive
来源: https://www.pixiv.net/artworks/141149643
Danbooru: https://danbooru.donmai.us/posts/10783279
```

## 配置项

打开 AstrBot WebUI → 插件 → 图片溯源，可配置以下选项：

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| 启用指令解析 | 开关 | 开 | 开启后 `#搜图` 命令生效 |
| 启用引用解析 | 开关 | 开 | 开启后支持引用图片消息搜图 |
| 本地代理 IP + 端口 | 文本 | `http://127.0.0.1:7897` | 访问 IQDB / Danbooru 的代理地址 |
| 全局模式 | 下拉 | 全部开启 | 全部开启 / 部分 / 全部关闭 |
| 群列表 | 勾选 | — | 可选择启用的群（需 NapCat 连接） |

## 架构

```
main.py              → 入口：注册 #搜图 命令 + WebUI 路由
main_handler.py      → 核心逻辑：指令守卫 → 群聊守卫 → 图片提取 → 搜图
sotu_api.py          → API 层：IQDB 搜图 / Danbooru 详情 / 图片提取
config.py            → 线程安全配置管理
web_routes.py        → 前端配置页后端 API
napcat_api.py        → NapCat 平台 API 封装
pages/settings/      → 前端配置页 (HTML / CSS / JS)
```

### 处理流程

```
#搜图 消息
  → 1. 指令守卫：enable_command_parse 关闭？→ 静默跳过
  → 2. 群聊守卫：当前群未启用？→ 静默跳过
  → 3. 图片提取：
       本消息有 image？→ 提取
       没有 + enable_reply_parse 开启？→ 从引用消息提取
       还是没有？→ 返回提示
  → 4. IQDB 搜图 → Danbooru 详情 → 格式化返回
```

## 依赖服务

| 服务 | 用途 | 需要代理 |
|------|------|----------|
| [IQDB](https://www.iqdb.org/) | 以图搜图引擎 | 是（大陆） |
| [Danbooru](https://danbooru.donmai.us/) | 获取标签/画师/角色 | 是（大陆） |

## 版本

v0.2.1

## 作者

TendoKei_521

## 协议

MIT
