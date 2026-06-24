"""
配置管理 — 线程安全的单一配置源。
"""
import asyncio
import json
import os

from astrbot.api import logger
from astrbot.core.utils.astrbot_path import get_astrbot_config_path

DEFAULT_CONFIG = {
    # 交互设置
    "enable_command_parse": True,
    "enable_reply_parse": True,
    # 代理
    "proxy_address": "http://127.0.0.1:7897",
    # 群组
    "group_mode": "all",
    "group_configs": {},
    # JM
    "jm_data_dir": "",
    "jm_proxy": "",
}

ASTRBOT_CONFIG_PATH = os.path.join(
    get_astrbot_config_path(), "astrbot_plugin_image_tracer_config.json"
)


class ConfigManager:
    """插件配置的编辑与读写（asyncio.Lock 保证线程安全）。"""

    def __init__(self, config):
        self._config = config
        self._lock = asyncio.Lock()

    # ── 交互设置 ──────────────────────────────────────────────

    @property
    def enable_command_parse(self) -> bool:
        return self._config.get("enable_command_parse", True)

    @enable_command_parse.setter
    def enable_command_parse(self, value: bool):
        self._config["enable_command_parse"] = value

    @property
    def enable_reply_parse(self) -> bool:
        return self._config.get("enable_reply_parse", True)

    @enable_reply_parse.setter
    def enable_reply_parse(self, value: bool):
        self._config["enable_reply_parse"] = value

    # ── 代理 ──────────────────────────────────────────────────

    @property
    def proxy_address(self) -> str:
        return self._config.get("proxy_address", "http://127.0.0.1:7897")

    @proxy_address.setter
    def proxy_address(self, value: str):
        self._config["proxy_address"] = value

    # ── 群组 ──────────────────────────────────────────────────

    @property
    def group_mode(self) -> str:
        return self._config.get("group_mode", "all")

    @group_mode.setter
    def group_mode(self, value: str):
        self._config["group_mode"] = value

    @property
    def group_configs(self) -> dict:
        return self._config.get("group_configs", {})

    @group_configs.setter
    def group_configs(self, value: dict):
        self._config["group_configs"] = value

    # ── JM ────────────────────────────────────────────────────

    @property
    def jm_data_dir(self) -> str:
        return self._config.get("jm_data_dir", "")

    @jm_data_dir.setter
    def jm_data_dir(self, value: str):
        self._config["jm_data_dir"] = value

    @property
    def jm_proxy(self) -> str:
        return self._config.get("jm_proxy", "")

    @jm_proxy.setter
    def jm_proxy(self, value: str):
        self._config["jm_proxy"] = value

    # ── 序列化 ──────────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "enable_command_parse": self.enable_command_parse,
            "enable_reply_parse": self.enable_reply_parse,
            "proxy_address": self.proxy_address,
            "group_mode": self.group_mode,
            "group_configs": self.group_configs,
            "jm_data_dir": self.jm_data_dir,
            "jm_proxy": self.jm_proxy,
        }

    # ── 持久化 ──────────────────────────────────────────────

    async def save(self):
        """将当前配置写入磁盘。"""
        async with self._lock:
            if hasattr(self._config, "save_config"):
                self._config.save_config()
            else:
                logger.warning("[ConfigManager] save_config 不可用，配置未持久化")


class AstrPluginConfig(dict):
    """从配置文件中加载的配置，支持直接通过点号操作符访问根配置项。
    - 修改自AstrBotConfig
    - 初始化时会将传入的 default_config 与配置文件进行比对，如果配置文件中缺少配置项则会自动插入默认值并进行一次写入操作
    - 如果配置文件路径对应的文件不存在，则会自动创建并写入默认配置。
    """

    config_path: str
    default_config: dict
    ignore_default: bool = False

    def __init__(
        self,
        config_path: str = ASTRBOT_CONFIG_PATH,
        default_config: dict = DEFAULT_CONFIG,
        ignore_default: bool = True,
    ) -> None:
        super().__init__()

        object.__setattr__(self, "config_path", config_path)
        object.__setattr__(self, "default_config", default_config)
        object.__setattr__(self, "ignore_default", ignore_default)

        if not self.check_exist():
            with open(config_path, "w", encoding="utf-8-sig") as f:
                json.dump(default_config, f, indent=4, ensure_ascii=False)
                object.__setattr__(self, "first_deploy", True)

        with open(config_path, encoding="utf-8-sig") as f:
            conf_str = f.read()
            if conf_str.startswith("﻿"):
                conf_str = conf_str[1:]
            conf = json.loads(conf_str)

        has_new = self.check_config_integrity(default_config, conf)
        self.update(conf)
        if has_new:
            self.save_config()

        self.update(conf)

    def check_config_integrity(self, refer_conf: dict, conf: dict, path=""):
        """检查配置完整性，如果有新的配置项或顺序不一致则返回 True"""
        has_new = False
        new_conf = {}

        for key, value in refer_conf.items():
            if key not in conf:
                path_ = path + "." + key if path else key
                logger.info("Config key missing; added default.")
                new_conf[key] = value
                has_new = True
            elif conf[key] is None:
                new_conf[key] = value
                has_new = True
            elif isinstance(value, dict):
                if not isinstance(conf[key], dict):
                    new_conf[key] = value
                    has_new = True
                elif not value:
                    new_conf[key] = conf[key]
                    has_new = True
                else:
                    child_has_new = self.check_config_integrity(
                        value,
                        conf[key],
                        path + "." + key if path else key,
                    )
                    new_conf[key] = conf[key]
                    has_new |= child_has_new
            else:
                new_conf[key] = conf[key]

        for key in list(conf.keys()):
            if key not in refer_conf:
                path_ = path + "." + key if path else key
                logger.info("Config key removed: %s", path_)
                has_new = True

        if list(conf.keys()) != list(new_conf.keys()):
            if path:
                logger.info("Config key order fixed: %s", path)
            else:
                logger.info("Config key order fixed")
            has_new = True

        conf.clear()
        conf.update(new_conf)
        return has_new

    def save_config(self, replace_config: dict | None = None) -> None:
        if replace_config:
            self.update(replace_config)
        with open(self.config_path, "w", encoding="utf-8-sig") as f:
            json.dump(self, f, indent=2, ensure_ascii=False)

    def __getattr__(self, item):
        try:
            return self[item]
        except KeyError:
            return None

    def __delattr__(self, key) -> None:
        try:
            del self[key]
            self.save_config()
        except KeyError:
            raise AttributeError(f"没有找到 Key: '{key}'")

    def __setattr__(self, key, value) -> None:
        self[key] = value

    def check_exist(self) -> bool:
        if not self.config_path:
            return False
        return os.path.exists(self.config_path)
