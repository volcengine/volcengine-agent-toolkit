"""Guard the Redis skill's top-level compliance gates against silent removal."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'plugins/volcengine-database/skills/volcengine-redis/SKILL.md'
COPY = ROOT / 'skills/specialized/database/volcengine-redis/SKILL.md'

GATES = [
    '模块/版本能力',
    '覆盖范围',
    '时区',
    '金额',
    '触发时刻',
    '字段语义与规格值',
    '恢复目标',
    '否定存在性',
    '身份/IAM',
    '价格引用',
    '连接口径',
    '名称逐字符',
    '业务影响',
    '样本结构',
]

class RedisSkillContractTest(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding='utf-8')

    def test_hard_gate_section_stays_before_guidance(self):
        gate_at = self.text.index('## 硬门禁（生成最终答复前逐条扫成稿）')
        self.assertLess(gate_at, self.text.index('## 按问题选证据'))
        self.assertLess(gate_at, self.text.index('## 取证与交付'))

    def test_all_gates_are_present(self):
        for gate in GATES:
            with self.subTest(gate=gate):
                self.assertIn(f'**{gate}**', self.text)

    def test_guidance_links_resolve_in_the_distributed_skill(self):
        links = re.findall(r'\[[^\]]+\]\(([^)]+)\)', self.text)
        self.assertIn('references/claims.md', links)
        for link in links:
            if '://' in link or link.startswith('#'):
                continue
            with self.subTest(link=link):
                target = (SKILL.parent / link.split('#')[0]).resolve()
                self.assertIn(SKILL.parent, target.parents)
                self.assertTrue(target.is_file())

    def test_specialized_copy_matches_source(self):
        copy = COPY.read_text(encoding='utf-8')
        copy = '\n'.join(
            line for line in copy.splitlines() if not line.startswith('  x-generated')
        ) + '\n'
        self.assertEqual(self.text, copy)


if __name__ == '__main__':
    unittest.main()
