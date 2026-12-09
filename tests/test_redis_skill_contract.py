"""Guard the Redis skill's top-level compliance gates against silent removal."""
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

PHRASES = [
    'Basic 不支持企业版模块',
    'MaintenanceTime=01:00–02:59',
    'VpcAuthMode/NoAuthMode=close',
    'IsSaleSpec=false',
    'Used=69MB',
    'SecurityGroupBindInfos',
    '账号配额未超限',
    '2 分片→1 分片',
    'ListOver=true',
    'Quantity=2 的 0.376',
    'ConnUtil=0.04% × MaxConnections',
    'CurrentRole=Primary/Secondary',
    '备份时段 16:00–17:00',
    '分片范围 2–256',
    'RestoreToNewInstance',
    '目标端 7 天备份均 Available',
    'EndTime 14:08:12Z',
    'Size 486058 KB',
    '稳态 ~233MB',
    '9 个关联',
    '查询时刻 ~14:30 UTC',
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

    def test_banned_phrase_table_covers_reported_failures(self):
        self.assertIn('**禁用句式 → 安全表述**', self.text)
        for phrase in PHRASES:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.text)

    def test_specialized_copy_matches_source(self):
        copy = COPY.read_text(encoding='utf-8')
        copy = '\n'.join(
            line for line in copy.splitlines() if not line.startswith('  x-generated')
        ) + '\n'
        self.assertEqual(self.text, copy)


if __name__ == '__main__':
    unittest.main()
