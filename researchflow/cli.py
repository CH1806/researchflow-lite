from __future__ import annotations

import argparse
import asyncio
from datetime import datetime

from researchflow.orchestrator import run_research

# 定义命令行参数解析函数，需要传入研究主题、年份范围和论文数量
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ResearchFlow Lite 文献调研助手")
    parser.add_argument("topic", help="研究主题，中文或英文均可")
    parser.add_argument("--year-from", type=int, default=2023)
    parser.add_argument("--year-to", type=int, default=datetime.now().year)
    parser.add_argument("--papers", type=int, default=6, choices=range(5, 9))
    return parser.parse_args()


async def _run(args: argparse.Namespace) -> None:
    result = await run_research(
        topic=args.topic,
        year_from=args.year_from,
        year_to=args.year_to,
        paper_count=args.papers,
        on_progress=lambda message: print(f"[进度] {message}"),
    )
    print("\n完成！")
    print(f"初稿评分：{result.first_review.score}")
    print(f"最终评分：{result.final_review.score}")
    print(f"本次输出目录：{result.output_dir}")
    print("输出文件：")
    for item in result.export_result["files"]:
        print(f"- {item['path']}")


def main() -> None:
    asyncio.run(_run(parse_args()))


if __name__ == "__main__":
    main()
