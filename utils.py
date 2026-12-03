# -*- coding: utf-8 -*-
"""utils.py：技能名标准化工具（resume_parser 与 matcher 共用同一套逻辑）

标准化流程：小写 + 去所有空格 + 去连字符 → 查同义词典 → 命中用标准名，
未命中用原标题化（首字母大写）；批量接口去重且保持顺序。
词典 data/skill_dict.json 模块级缓存，只加载一次。
"""
import json
import re
from pathlib import Path

SKILL_DICT_PATH = Path(__file__).parent / "data" / "skill_dict.json"
# 模块级缓存：None 表示尚未加载，{} 表示加载失败/词典缺失（退化模式）
_skill_dict_cache: dict[str, str] | None = None


def _normalize_key(skill: str) -> str:
    """生成查词典用的 key：转小写 + 去掉所有空白字符 + 去连字符"""
    return re.sub(r"[\s\-]+", "", skill.lower())


def _load_skill_dict() -> dict[str, str]:
    """加载同义词典并缓存（只读一次文件）；缺失/损坏时打印警告并退化"""
    global _skill_dict_cache
    if _skill_dict_cache is None:
        if SKILL_DICT_PATH.exists():
            try:
                raw = json.loads(SKILL_DICT_PATH.read_text(encoding="utf-8"))
                # key 也做同样的归一化，保证 "lang chain"/"lang-chain" 等写法都能命中
                _skill_dict_cache = {_normalize_key(str(k)): str(v) for k, v in raw.items()}
            except (json.JSONDecodeError, AttributeError) as exc:
                print(f"警告：skill_dict.json 解析失败，退化为大小写标准化：{exc}")
                _skill_dict_cache = {}
        else:
            print(f"警告：{SKILL_DICT_PATH} 不存在，退化为大小写标准化")
            _skill_dict_cache = {}
    return _skill_dict_cache


def normalize_skill(skill: str) -> str:
    """单个技能名标准化：词典命中→标准名；未命中→原标题化（首字母大写）"""
    key = _normalize_key(skill)
    if not key:
        return ""
    mapping = _load_skill_dict()
    if key in mapping:
        return mapping[key]
    # 词典没有收录的技能：保留原写法但标题化，如 "some skill" -> "Some Skill"
    return skill.strip().title()


def normalize_skills(skills: list[str]) -> list[str]:
    """批量标准化：去重（忽略大小写）且保持首次出现的顺序"""
    result: list[str] = []
    seen: set[str] = set()
    for skill in skills:
        canonical = normalize_skill(str(skill))
        if not canonical:
            continue
        dedup_key = canonical.lower()
        if dedup_key not in seen:
            seen.add(dedup_key)
            result.append(canonical)
    return result


if __name__ == "__main__":
    # 测试块：各种脏输入应统一映射为标准名
    dirty = ["pytorch", "PY TORCH", "Torch", "lang chain", "LangChain", "Lang-Chain"]
    print("脏输入:", dirty)
    print("标准化:", normalize_skills(dirty))
    assert normalize_skills(dirty) == ["PyTorch", "LangChain"], "脏输入映射失败"

    # 去重测试：同一技能的多种写法只保留一个
    dup = ["python", "Python", "py"]
    print("去重:", dup, "->", normalize_skills(dup))
    assert normalize_skills(dup) == ["Python"], "去重失败"

    print("utils.py 测试块全部断言通过")