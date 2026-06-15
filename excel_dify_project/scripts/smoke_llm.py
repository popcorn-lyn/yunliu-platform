"""真实 DeepSeek 冒烟脚本（独立运行，不进 pytest）。

用法：
    .venv/bin/python scripts/smoke_llm.py

依赖本地 .env 中的 ZHIFUTONG_LLM_* 配置（config.py 启动时 load_dotenv）。
对样例简报先脱敏再调 polish_text，打印润色前后片段，确认 DeepSeek 真能调通。
不读取也不打印任何真实学生数据。
"""

import sys
from pathlib import Path

# 允许从项目根直接运行脚本。
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zhifutong.config import settings  # noqa: E402
from zhifutong.llm import llm_available, polish_text  # noqa: E402
from zhifutong.prompt_templates import build_brief_polish_prompt  # noqa: E402
from zhifutong.security import guard_llm_prompt  # noqa: E402


SAMPLE_BRIEF = (
    "2026届毕业生就业工作简报\n"
    "学校2026届纳入统计毕业生共120人，截至2026年06月15日，已落实96人，"
    "待落实24人，整体毕业去向落实率80.00%。本科100人，已落实80人，毕业去向落实率80.00%；"
    "硕士20人，已落实16人，毕业去向落实率80.00%。\n"
    "附件：各学院（部）2026届毕业生签约进展表"
)

SAMPLE_STAT = {
    "total_count": 120,
    "implemented_count": 96,
    "unimplemented_count": 24,
    "implementation_rate": "80.00%",
}


def main() -> int:
    print("=== 智服通 DeepSeek 冒烟测试 ===")
    print(f"LLM_ENABLED={settings.llm_enabled}  base_url={settings.llm_base_url}  model={settings.llm_model}")
    print(f"llm_available()={llm_available()}")
    if not llm_available():
        print("[跳过] LLM 未就绪（未启用或缺少 key），无法进行真实冒烟。")
        return 0

    prompt = build_brief_polish_prompt(SAMPLE_BRIEF, SAMPLE_STAT, quality_checks=[])
    guarded = guard_llm_prompt(prompt)

    print("\n--- 脱敏状态 ---")
    print(guarded["redaction"])

    print("\n--- 润色前（简报样例片段）---")
    print(SAMPLE_BRIEF[:200])

    print("\n--- 调用 DeepSeek polish_text ... ---")
    result = polish_text(guarded["text"])

    if result is None:
        print("[失败] polish_text 返回 None（调用异常/超时/降级）。请检查网络与 key。")
        return 1

    print("\n--- 润色后（DeepSeek 返回片段）---")
    print(result[:600])
    print(f"\n[成功] 返回长度={len(result)} 字符。DeepSeek 调通。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
