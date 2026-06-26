# ⚽ 2026 FIFA世界杯 多Agent智能预测系统 (Fusion v3.0)

> 融合多Agent辩论架构与Elo确定性概率模型的世界杯每日预测工具

## 项目融合背景

本项目融合了两个独立项目的优势：

| 特性 | [football-predictor](https://github.com/tohnee/football-predictor) | [worldcup-2026-predictor](https://github.com/tohnee/worldcup-2026-predictor) | 融合后改进 |
|:---|:---|:---|:---|
| **架构** | 多Agent辩论 + 自学习闭环 | 单一脚本 | 保留多Agent，5个差异化Agent |
| **数据** | 全部硬编码虚构 | 高质量真实数据 | JSON配置文件，可每日更新 |
| **概率模型** | 各Agent独立计算，同质化 | Elo确定性模型 | Elo概率 + 泊松期望进球 |
| **随机性** | 比分完全随机，不可复现 | 完全确定性 | 完全确定性，结果可复现 |
| **平局概率** | 系统性高估(55-65%) | 合理基线 | 校准至~25-30% |
| **比分自洽** | 随机后修正，常矛盾 | 与概率方向一致 | 强制校验一致性 |
| **数据校验** | 无 | 无 | 积分榜一致性自动校验 |
| **测试覆盖** | 完整单元测试 | 无 | 20个测试全部通过 |
| **报告** | 纯文本输出 | Markdown + JSON | Markdown + JSON + 多Agent详情 |

## 系统架构

```
数据层 (data/teams.json)
├── 24支球队真实数据（FIFA排名、状态、进球、世界杯经验、球星）
├── D/E/F组已收官积分榜（带一致性校验）
├── 战术风格画像
└── 战术克制规则

Agent层 (scripts/worldcup_predictor.py)
├── 数据分析师 — 硬统计（排名、进球、净胜球）
├── 战术分析师 — 战术克制关系
├── 状态分析师 — 势头、战意、球星
├── 风险官 — 爆冷风险因子
└── 综合分析师 — 贝叶斯加权共识

进化层 (logs/)
├── 战绩账本 — 预测准确率追踪
├── 错题本 — 错误分类与教训提取
└── Agent权重 — 历史表现动态加权

输出层 (predictions/)
├── Markdown报告 — 人类可读
└── JSON数据 — 程序化访问
```

## 预测模型

### 5维度力量指数

| 维度 | 权重 | 计算方式 |
|:---:|:---:|:---|
| FIFA排名 | 40% | max(5, 100 - rank) |
| 近期状态 | 20% | 胜=8分，平=4分，负=0分 |
| 净胜球 | 15% | 净胜球 × 2，范围 -8 ~ +12 |
| 世界杯经验 | 15% | 参赛次数 × 0.5 |
| 球星质量 | 10% | 核心球星数 × 0.6 |

### Elo概率 + 校准平局

```python
# Elo胜负概率
P(主胜) = 1 / (1 + 10^(-diff/25))
P(客胜) = 1 / (1 + 10^(diff/25))

# 校准平局：基线28%，随实力差衰减
P(平局) = max(0.18, 0.28 - gap × 0.003)
```

### 期望进球数(xG)模型

```python
xG = 0.8 + (attack_strength/100) × (1 - defense_strength/100) × 2.0
```

## 快速开始

```bash
# 克隆仓库
git clone https://github.com/tohnee/football-predictor.git
cd football-predictor

# 运行预测
python3 scripts/worldcup_predictor.py

# 运行测试
python3 tests/test_predictor.py
```

### 环境要求

- Python 3.8+
- 无第三方依赖（纯标准库）

## 项目结构

```
football-predictor/
├── scripts/
│   └── worldcup_predictor.py    # 主预测脚本
├── tests/
│   └── test_predictor.py        # 20个单元测试
├── data/
│   └── teams.json               # 球队数据（可每日更新）
├── logs/                         # 自学习日志
├── predictions/                  # 报告输出
├── README.md
├── LICENSE
└── requirements.txt
```

## 每日使用流程

1. **更新数据** — 编辑 `data/teams.json` 添加赛果和赛程
2. **运行预测** — `python3 scripts/worldcup_predictor.py`
3. **查看报告** — `predictions/prediction_YYYYMMDD.md`
4. **赛后反馈** — 调用 `update_result()` 更新实际结果，系统自动学习

## 最新预测（2026-06-27）

| 比赛 | 共识 | 预测比分 | 主胜 | 平局 | 客胜 |
|:---|:---:|:---:|:---:|:---:|:---:|
| 挪威 vs 法国 | 法国胜 | 1-2 | 28.8% | 27.3% | **44.0%** |
| 塞内加尔 vs 伊拉克 | 塞内加尔胜 | 2-1 | **62.4%** | 23.5% | 14.1% |
| 乌拉圭 vs 西班牙 | 西班牙胜 | 1-2 | 27.7% | 27.0% | **45.3%** |
| 佛得角 vs 沙特阿拉伯 | 沙特胜 | 1-2 | 33.0% | 28.1% | **38.9%** |
| 新西兰 vs 比利时 | 比利时胜 | 1-2 | 3.3% | 18.4% | **78.2%** |
| 埃及 vs 伊朗 | 埃及胜 | 2-1 | **47.2%** | 26.7% | 26.2% |

## 测试覆盖

```
test_data_analyst ............ ok
test_tactics_analyst ......... ok
test_form_analyst ............ ok
test_risk_officer ............ ok
test_calculate_strength_range  ok
test_draw_probability_calibrated ok
test_elo_probability_sum_to_one ok
test_elo_probability_symmetry ok
test_expected_goals_positive . ok
test_score_from_xg_deterministic ok
test_group_standings_consistency ok
test_played_equals_sum_results ok
test_points_match_results .... ok
test_prediction_deterministic  ok
test_probabilities_sum_to_one  ok
test_agent_weights_update .... ok
test_error_log_extracts_structured_lesson ok
test_score_aligns_with_consensus_home_win ok
test_score_aligns_with_consensus_away_win ok

----------------------------------------------------------------------
Ran 20 tests in 0.007s
OK
```

## 许可证

MIT License

## 免责声明

预测结果仅供参考，不构成投注建议。请理性对待足球比赛。
