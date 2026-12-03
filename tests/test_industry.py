# -*- coding: utf-8 -*-
"""industry_config.py 的单元测试：配置加载、权重合法性、默认降级"""
import pytest

from industry_config import IndustryConfig, IndustryRegistry, get_industry


def test_registry_loads_all() -> None:
    """10 个行业全部加载，字段完整"""
    registry = IndustryRegistry()
    codes = registry.list_codes()
    assert len(codes) >= 10
    for expected in ("AI", "医疗", "法律", "金融", "教育", "制造", "销售", "设计", "财务", "运营"):
        assert expected in codes
    for cfg in registry.list_all():
        assert cfg.display_name and cfg.icon and cfg.description
        assert cfg.skill_categories and cfg.typical_roles


def test_weights_sum_to_one() -> None:
    """每个行业三维权重之和必须等于 1.0"""
    for cfg in IndustryRegistry().list_all():
        total = cfg.skill_weight + cfg.edu_weight + cfg.exp_weight
        assert abs(total - 1.0) < 1e-9, f"{cfg.code} 权重和为 {total}"


def test_unknown_industry_default() -> None:
    """未知行业返回通用默认配置，不崩溃"""
    cfg = get_industry("不存在的行业")
    assert isinstance(cfg, IndustryConfig)
    assert cfg.code == "不存在的行业"
    assert (cfg.skill_weight, cfg.edu_weight, cfg.exp_weight) == (0.5, 0.3, 0.2)
    assert not cfg.license_required


def test_get_industry_type_and_content() -> None:
    """get_industry 返回正确类型与内容"""
    cfg = get_industry("AI")
    assert isinstance(cfg, IndustryConfig)
    assert cfg.skill_weight == 0.55 and cfg.edu_weight == 0.25 and cfg.exp_weight == 0.20


@pytest.mark.parametrize("code", ["医疗", "法律", "教育"])
def test_license_industries(code: str) -> None:
    """持证上岗行业 license_required 为 True 且证书清单非空"""
    cfg = get_industry(code)
    assert cfg.license_required is True
    assert cfg.license_names


def test_singleton() -> None:
    """注册中心为单例"""
    assert IndustryRegistry() is IndustryRegistry()