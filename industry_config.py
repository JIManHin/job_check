# -*- coding: utf-8 -*-
"""industry_config.py：行业配置加载器（新增行业只需改 data/industries.json，零代码改动）"""
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class IndustryConfig:
    """单个行业的评估配置"""
    code: str
    display_name: str
    icon: str
    description: str
    skill_categories: list[str]
    skill_weight: float
    edu_weight: float
    exp_weight: float
    min_edu: str
    certifications: list[str]
    license_required: bool
    license_names: list[str]
    typical_roles: list[str]
    learning_resources: dict[str, str]


class IndustryRegistry:
    """行业注册中心（单例）：启动时加载一次配置"""
    _instance: "IndustryRegistry | None" = None
    _configs: dict[str, IndustryConfig] = {}

    def __new__(cls) -> "IndustryRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance

    def _load(self) -> None:
        """从 data/industries.json 加载全部行业配置"""
        path = Path(__file__).parent / "data" / "industries.json"
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        for code, cfg in raw.items():
            weights = cfg.get("weights", {})
            self._configs[code] = IndustryConfig(
                code=code,
                display_name=cfg.get("display_name", code),
                icon=cfg.get("icon", "💼"),
                description=cfg.get("description", ""),
                skill_categories=cfg.get("skill_categories", []),
                skill_weight=weights.get("skill", 0.5),
                edu_weight=weights.get("edu", 0.3),
                exp_weight=weights.get("exp", 0.2),
                min_edu=cfg.get("min_edu", "不限"),
                certifications=cfg.get("certifications", []),
                license_required=cfg.get("license_required", False),
                license_names=cfg.get("license_names", []),
                typical_roles=cfg.get("typical_roles", []),
                learning_resources=cfg.get("learning_resources", {}),
            )

    def get(self, code: str) -> IndustryConfig:
        """获取行业配置；未知行业返回通用默认配置（不崩溃）"""
        if code in self._configs:
            return self._configs[code]
        return IndustryConfig(
            code=code, display_name=code, icon="💼", description="",
            skill_categories=[], skill_weight=0.5, edu_weight=0.3, exp_weight=0.2,
            min_edu="不限", certifications=[], license_required=False,
            license_names=[], typical_roles=[], learning_resources={},
        )

    def list_all(self) -> list[IndustryConfig]:
        """全部行业配置（保持配置文件顺序）"""
        return list(self._configs.values())

    def list_codes(self) -> list[str]:
        """全部行业代码"""
        return list(self._configs.keys())


def get_industry(code: str) -> IndustryConfig:
    """便捷入口：按代码取行业配置"""
    return IndustryRegistry().get(code)