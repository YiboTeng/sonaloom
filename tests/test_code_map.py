"""AST 代码地图生成器与业务链路对齐单元测试。"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from generate_code_map import build_code_map_data, generate_html  # noqa: E402


class TestCodeMapGenerator(unittest.TestCase):
    def test_ast_scan_and_all_flow_steps_resolve(self) -> None:
        data = build_code_map_data(REPO_ROOT, flows_path=REPO_ROOT / "docs" / "flows.json")

        self.assertGreaterEqual(data["stats"]["files"], 15)
        self.assertGreaterEqual(data["stats"]["classes"], 10)
        self.assertGreater(data["stats"]["edges"], 0)
        self.assertGreaterEqual(len(data["flows"]), 3)

        # 确保 flows.json 中每条业务链路的每个步骤都能精确映射到真实 AST 符号与行号
        for flow in data["flows"]:
            for step in flow["steps"]:
                self.assertTrue(
                    step["resolved"],
                    f"链路 {flow['id']} 步骤 {step['file']}::{step['symbol']} 未匹配到真实符号",
                )
                self.assertGreater(step["line"], 0)

        html = generate_html(data)
        self.assertIn("SonaLoom 交互式架构与调用链图谱", html)
        self.assertIn("AbletonMcpAdapter", html)


if __name__ == "__main__":
    unittest.main()
