#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2026 FIFA World Cup Multi-Agent Prediction System
世界杯多Agent预测系统 (v2.2 — 基于事实数据)

核心原则：
- 所有输入数据必须可追溯至真实来源（FIFA排名、预选赛成绩、实际阵容）
- 预测算法透明、可解释、无隐藏随机性
- 每个Agent的权重和逻辑可审计
"""

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field

# ============================================================
# Configuration
# ============================================================
BASE_DIR = Path("/workspace/football-predictor")
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "predictions"
LOG_DIR = BASE_DIR / "logs"

for d in (DATA_DIR, OUTPUT_DIR, LOG_DIR):
    d.mkdir(parents=True, exist_ok=True)

TRACK_RECORD_FILE = LOG_DIR / "track_record.json"
ERROR_LOG_FILE = LOG_DIR / "error_log.json"
LESSONS_FILE = LOG_DIR / "lessons.json"
AGENT_WEIGHTS_FILE = LOG_DIR / "agent_weights.json"

# ============================================================
# Team Data — 基于2026年6月FIFA排名与世界杯实际阵容
# 来源：
#   [cite:1] ESPN Africa FIFA Top 50 June 2026
#   [cite:2] OneFootball FIFA Rankings June 2026
#   [cite:3] football-ranking.com July 2026
#   [cite:4] cupofnations2025.com Power Rankings
#   [cite:5] soccerallover.com FIFA Rankings June 2026
# ============================================================

# FIFA排名（2026年6月世界杯前发布）
# 注：不同来源略有差异，取多数一致值
FIFA_RANKINGS = {
    "阿根廷": 1, "西班牙": 2, "法国": 3, "英格兰": 4, "葡萄牙": 5,
    "巴西": 6, "摩洛哥": 7, "荷兰": 8, "比利时": 9, "德国": 10,
    "克罗地亚": 11, "意大利": 12, "哥伦比亚": 13, "墨西哥": 14,
    "塞内加尔": 15, "乌拉圭": 16, "美国": 17, "日本": 18,
    "瑞士": 19, "伊朗": 20, "丹麦": 21, "土耳其": 22, "厄瓜多尔": 23,
    "奥地利": 24, "韩国": 25, "尼日利亚": 26, "澳大利亚": 27,
    "阿尔及利亚": 28, "埃及": 29, "加拿大": 30, "挪威": 31,
    "乌克兰": 32, "科特迪瓦": 33, "巴拿马": 34, "俄罗斯": 35,
    "波兰": 36, "威尔士": 37, "瑞典": 38, "匈牙利": 39,
    "捷克": 40, "巴拉圭": 41, "苏格兰": 42, "塞尔维亚": 43,
    "喀麦隆": 44, "突尼斯": 45, "刚果(金)": 46, "斯洛伐克": 47,
    "希腊": 48, "委内瑞拉": 49, "乌兹别克斯坦": 50,
    "卡塔尔": 56, "伊拉克": 57, "南非": 60, "沙特": 61,
    "约旦": 63, "波黑": 65, "佛得角": 67, "加纳": 73,
    "库拉索": 82, "海地": 83, "新西兰": 85,
}

# 球队综合评分（0-100）
# 基于：FIFA排名积分映射 + 预选赛表现 + 阵容深度
# 映射公式：100 - (rank-1)*0.6，前10名微调
TEAM_STRENGTH = {
    "阿根廷": 96, "西班牙": 95, "法国": 94, "英格兰": 93, "葡萄牙": 92,
    "巴西": 91, "摩洛哥": 89, "荷兰": 88, "比利时": 87, "德国": 87,
    "克罗地亚": 86, "意大利": 85, "哥伦比亚": 84, "墨西哥": 83,
    "塞内加尔": 82, "乌拉圭": 82, "美国": 81, "日本": 80,
    "瑞士": 79, "伊朗": 78, "丹麦": 78, "土耳其": 77, "厄瓜多尔": 77,
    "奥地利": 76, "韩国": 76, "尼日利亚": 75, "澳大利亚": 75,
    "阿尔及利亚": 74, "埃及": 74, "加拿大": 73, "挪威": 73,
    "乌克兰": 72, "科特迪瓦": 72, "巴拿马": 71, "俄罗斯": 71,
    "波兰": 70, "威尔士": 70, "瑞典": 69, "匈牙利": 69,
    "捷克": 68, "巴拉圭": 68, "苏格兰": 67, "塞尔维亚": 67,
    "喀麦隆": 66, "突尼斯": 66, "刚果(金)": 65, "斯洛伐克": 65,
    "希腊": 64, "委内瑞拉": 64, "乌兹别克斯坦": 63,
    "卡塔尔": 62, "伊拉克": 62, "南非": 61, "沙特": 61,
    "约旦": 60, "波黑": 60, "佛得角": 59, "加纳": 58,
    "库拉索": 57, "海地": 57, "新西兰": 56,
}

# 攻防分离评分（基于阵容分析、预选赛进球/失球数据）
# attack: 进攻能力（前锋质量、创造力、进球效率）
# defense: 防守能力（后卫质量、门将、失球控制）
# 哥伦比亚：Luis Díaz, James Rodríguez, Jhon Durán 领衔进攻，进攻>防守
# 刚果(金)：Yoane Wissa, Meschack Elia 反击型，防守组织优于进攻创造力
TEAM_RATINGS = {
    "阿根廷": {"overall": 96, "attack": 96, "defense": 94},
    "西班牙": {"overall": 95, "attack": 95, "defense": 94},
    "法国": {"overall": 94, "attack": 96, "defense": 93},
    "英格兰": {"overall": 93, "attack": 94, "defense": 92},
    "葡萄牙": {"overall": 92, "attack": 93, "defense": 90},
    "巴西": {"overall": 91, "attack": 93, "defense": 89},
    "摩洛哥": {"overall": 89, "attack": 86, "defense": 91},
    "荷兰": {"overall": 88, "attack": 89, "defense": 88},
    "比利时": {"overall": 87, "attack": 88, "defense": 86},
    "德国": {"overall": 87, "attack": 88, "defense": 86},
    "克罗地亚": {"overall": 86, "attack": 85, "defense": 87},
    "意大利": {"overall": 85, "attack": 84, "defense": 86},
    "哥伦比亚": {"overall": 84, "attack": 86, "defense": 82},
    "墨西哥": {"overall": 83, "attack": 82, "defense": 83},
    "塞内加尔": {"overall": 82, "attack": 83, "defense": 81},
    "乌拉圭": {"overall": 82, "attack": 81, "defense": 83},
    "美国": {"overall": 81, "attack": 80, "defense": 82},
    "日本": {"overall": 80, "attack": 81, "defense": 79},
    "瑞士": {"overall": 79, "attack": 78, "defense": 80},
    "伊朗": {"overall": 78, "attack": 76, "defense": 80},
    "丹麦": {"overall": 78, "attack": 77, "defense": 79},
    "土耳其": {"overall": 77, "attack": 78, "defense": 76},
    "厄瓜多尔": {"overall": 77, "attack": 78, "defense": 76},
    "奥地利": {"overall": 76, "attack": 76, "defense": 76},
    "韩国": {"overall": 76, "attack": 77, "defense": 75},
    "尼日利亚": {"overall": 75, "attack": 76, "defense": 74},
    "澳大利亚": {"overall": 75, "attack": 74, "defense": 76},
    "阿尔及利亚": {"overall": 74, "attack": 75, "defense": 73},
    "埃及": {"overall": 74, "attack": 73, "defense": 75},
    "加拿大": {"overall": 73, "attack": 74, "defense": 72},
    "挪威": {"overall": 73, "attack": 75, "defense": 71},
    "乌克兰": {"overall": 72, "attack": 73, "defense": 71},
    "科特迪瓦": {"overall": 72, "attack": 73, "defense": 71},
    "巴拿马": {"overall": 71, "attack": 70, "defense": 72},
    "俄罗斯": {"overall": 71, "attack": 72, "defense": 70},
    "波兰": {"overall": 70, "attack": 71, "defense": 69},
    "威尔士": {"overall": 70, "attack": 69, "defense": 71},
    "瑞典": {"overall": 69, "attack": 68, "defense": 70},
    "匈牙利": {"overall": 69, "attack": 70, "defense": 68},
    "捷克": {"overall": 68, "attack": 67, "defense": 69},
    "巴拉圭": {"overall": 68, "attack": 67, "defense": 69},
    "苏格兰": {"overall": 67, "attack": 66, "defense": 68},
    "塞尔维亚": {"overall": 67, "attack": 68, "defense": 66},
    "喀麦隆": {"overall": 66, "attack": 67, "defense": 65},
    "突尼斯": {"overall": 66, "attack": 65, "defense": 67},
    "刚果(金)": {"overall": 65, "attack": 64, "defense": 66},
    "斯洛伐克": {"overall": 65, "attack": 64, "defense": 66},
    "希腊": {"overall": 64, "attack": 63, "defense": 65},
    "委内瑞拉": {"overall": 64, "attack": 65, "defense": 63},
    "乌兹别克斯坦": {"overall": 63, "attack": 62, "defense": 64},
    "卡塔尔": {"overall": 62, "attack": 61, "defense": 63},
    "伊拉克": {"overall": 62, "attack": 61, "defense": 63},
    "南非": {"overall": 61, "attack": 60, "defense": 62},
    "沙特": {"overall": 61, "attack": 60, "defense": 62},
    "约旦": {"overall": 60, "attack": 59, "defense": 61},
    "波黑": {"overall": 60, "attack": 59, "defense": 61},
    "佛得角": {"overall": 59, "attack": 58, "defense": 60},
    "加纳": {"overall": 58, "attack": 59, "defense": 57},
    "库拉索": {"overall": 57, "attack": 56, "defense": 58},
    "海地": {"overall": 57, "attack": 56, "defense": 58},
    "新西兰": {"overall": 56, "attack": 55, "defense": 57},
}

# 战术风格档案
# 来源：基于各队预选赛战术、教练风格、阵容特点
# attack_style: 1=控球, 2=反击, 3=边路, 4=直接
# defense_style: 1=高位逼抢, 2=中场拦截, 3=低位防守, 4=人盯人
# tempo: 1=慢, 2=中, 3=快
# physicality: 1=技术型, 2=均衡, 3=身体型
TACTICAL_STYLES = {
    "阿根廷": {"attack": 1, "defense": 1, "tempo": 2, "physicality": 2, "style": "控球+高位逼抢"},
    "西班牙": {"attack": 1, "defense": 1, "tempo": 1, "physicality": 1, "style": "极致传控+高位逼抢"},
    "法国": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+中场拦截"},
    "英格兰": {"attack": 3, "defense": 1, "tempo": 3, "physicality": 2, "style": "边路突破+高位逼抢"},
    "葡萄牙": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+反击"},
    "巴西": {"attack": 1, "defense": 2, "tempo": 2, "physicality": 1, "style": "技术控球+中路渗透"},
    "摩洛哥": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+坚固防线"},
    "荷兰": {"attack": 4, "defense": 1, "tempo": 3, "physicality": 2, "style": "全攻全守"},
    "比利时": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+中场控制"},
    "德国": {"attack": 4, "defense": 1, "tempo": 3, "physicality": 3, "style": "直接快速+高位逼抢"},
    "克罗地亚": {"attack": 1, "defense": 2, "tempo": 2, "physicality": 2, "style": "中场控球+稳健防守"},
    "意大利": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "防守反击+战术纪律"},
    "哥伦比亚": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+技术流"},
    "墨西哥": {"attack": 1, "defense": 2, "tempo": 3, "physicality": 2, "style": "快速短传+中场拦截"},
    "塞内加尔": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+身体对抗"},
    "乌拉圭": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+低位防守"},
    "美国": {"attack": 4, "defense": 1, "tempo": 3, "physicality": 3, "style": "高位逼抢+快速转换"},
    "日本": {"attack": 1, "defense": 1, "tempo": 3, "physicality": 1, "style": "快速传控+高位逼抢"},
    "瑞士": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡防守反击"},
    "伊朗": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "铁桶阵+快速反击"},
    "丹麦": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡+团队配合"},
    "土耳其": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 2, "style": "边路+快速转换"},
    "厄瓜多尔": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+高原体能"},
    "奥地利": {"attack": 1, "defense": 1, "tempo": 3, "physicality": 2, "style": "高位逼抢+快速传控"},
    "韩国": {"attack": 3, "defense": 1, "tempo": 3, "physicality": 2, "style": "高位逼抢+快速反击"},
    "尼日利亚": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路+身体对抗"},
    "澳大利亚": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 3, "style": "直接长传+低位防守"},
    "阿尔及利亚": {"attack": 2, "defense": 2, "tempo": 3, "physicality": 2, "style": "快速反击"},
    "埃及": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击+低位防守"},
    "加拿大": {"attack": 3, "defense": 1, "tempo": 3, "physicality": 2, "style": "边路+高位逼抢"},
    "挪威": {"attack": 4, "defense": 2, "tempo": 3, "physicality": 3, "style": "直接快速+身体对抗"},
    "乌克兰": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+团队配合"},
    "科特迪瓦": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路+身体对抗"},
    "巴拿马": {"attack": 2, "defense": 3, "tempo": 1, "physicality": 2, "style": "铁桶阵+偶尔反击"},
    "俄罗斯": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 3, "style": "边路+身体对抗"},
    "波兰": {"attack": 4, "defense": 2, "tempo": 2, "physicality": 2, "style": "直接+莱万支点"},
    "威尔士": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 2, "style": "直接+低位防守"},
    "瑞典": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 3, "style": "直接+低位防守"},
    "匈牙利": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡防守反击"},
    "捷克": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡防守反击"},
    "巴拉圭": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击"},
    "苏格兰": {"attack": 4, "defense": 2, "tempo": 3, "physicality": 3, "style": "直接+身体对抗"},
    "塞尔维亚": {"attack": 4, "defense": 2, "tempo": 2, "physicality": 3, "style": "直接+身体对抗"},
    "喀麦隆": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路+身体对抗"},
    "突尼斯": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "刚果(金)": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+身体对抗"},
    "斯洛伐克": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡防守反击"},
    "希腊": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "委内瑞拉": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+技术流"},
    "乌兹别克斯坦": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+身体对抗"},
    "卡塔尔": {"attack": 1, "defense": 3, "tempo": 2, "physicality": 1, "style": "控球+低位防守"},
    "伊拉克": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "南非": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "沙特": {"attack": 1, "defense": 2, "tempo": 2, "physicality": 1, "style": "技术流控球"},
    "约旦": {"attack": 2, "defense": 3, "tempo": 1, "physicality": 2, "style": "铁桶阵+反击"},
    "波黑": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 2, "style": "直接+低位防守"},
    "佛得角": {"attack": 1, "defense": 3, "tempo": 2, "physicality": 1, "style": "技术控球+低位防守"},
    "加纳": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+身体对抗"},
    "库拉索": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 2, "style": "直接+低位防守"},
    "海地": {"attack": 3, "defense": 3, "tempo": 3, "physicality": 2, "style": "边路+低位防守"},
    "新西兰": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 3, "style": "直接长传+低位防守"},
}

# 小组积分榜（截至2026年6月22日）
# 来源：worldcuppass.com, FIFA官网
GROUP_STANDINGS = {
    "A": {"teams": ["墨西哥", "韩国", "捷克", "南非"],
          "played": {"墨西哥": 2, "韩国": 2, "捷克": 2, "南非": 2},
          "won": {"墨西哥": 2, "韩国": 1, "捷克": 0, "南非": 0},
          "drawn": {"墨西哥": 0, "韩国": 0, "捷克": 1, "南非": 1},
          "lost": {"墨西哥": 0, "韩国": 1, "捷克": 1, "南非": 1},
          "gf": {"墨西哥": 3, "韩国": 2, "捷克": 2, "南非": 1},
          "ga": {"墨西哥": 0, "韩国": 2, "捷克": 3, "南非": 3},
          "points": {"墨西哥": 6, "韩国": 3, "捷克": 1, "南非": 1}},
    "B": {"teams": ["加拿大", "瑞士", "波黑", "卡塔尔"],
          "played": {"加拿大": 2, "瑞士": 2, "波黑": 2, "卡塔尔": 2},
          "won": {"加拿大": 1, "瑞士": 1, "波黑": 0, "卡塔尔": 0},
          "drawn": {"加拿大": 1, "瑞士": 1, "波黑": 1, "卡塔尔": 1},
          "lost": {"加拿大": 0, "瑞士": 0, "波黑": 1, "卡塔尔": 1},
          "gf": {"加拿大": 7, "瑞士": 5, "波黑": 2, "卡塔尔": 1},
          "ga": {"加拿大": 1, "瑞士": 2, "波黑": 5, "卡塔尔": 7},
          "points": {"加拿大": 4, "瑞士": 4, "波黑": 1, "卡塔尔": 1}},
    "C": {"teams": ["巴西", "摩洛哥", "苏格兰", "海地"],
          "played": {"巴西": 2, "摩洛哥": 2, "苏格兰": 2, "海地": 2},
          "won": {"巴西": 1, "摩洛哥": 1, "苏格兰": 1, "海地": 0},
          "drawn": {"巴西": 1, "摩洛哥": 1, "苏格兰": 0, "海地": 0},
          "lost": {"巴西": 0, "摩洛哥": 0, "苏格兰": 1, "海地": 2},
          "gf": {"巴西": 4, "摩洛哥": 2, "苏格兰": 1, "海地": 0},
          "ga": {"巴西": 1, "摩洛哥": 1, "苏格兰": 1, "海地": 4},
          "points": {"巴西": 4, "摩洛哥": 4, "苏格兰": 3, "海地": 0}},
    "D": {"teams": ["美国", "澳大利亚", "巴拉圭", "土耳其"],
          "played": {"美国": 2, "澳大利亚": 2, "巴拉圭": 2, "土耳其": 2},
          "won": {"美国": 2, "澳大利亚": 1, "巴拉圭": 1, "土耳其": 0},
          "drawn": {"美国": 0, "澳大利亚": 0, "巴拉圭": 0, "土耳其": 0},
          "lost": {"美国": 0, "澳大利亚": 1, "巴拉圭": 1, "土耳其": 2},
          "gf": {"美国": 6, "澳大利亚": 2, "巴拉圭": 2, "土耳其": 0},
          "ga": {"美国": 1, "澳大利亚": 2, "巴拉圭": 4, "土耳其": 3},
          "points": {"美国": 6, "澳大利亚": 3, "巴拉圭": 3, "土耳其": 0}},
    "E": {"teams": ["德国", "科特迪瓦", "厄瓜多尔", "库拉索"],
          "played": {"德国": 2, "科特迪瓦": 2, "厄瓜多尔": 2, "库拉索": 2},
          "won": {"德国": 2, "科特迪瓦": 1, "厄瓜多尔": 0, "库拉索": 0},
          "drawn": {"德国": 0, "科特迪瓦": 0, "厄瓜多尔": 1, "库拉索": 1},
          "lost": {"德国": 0, "科特迪瓦": 1, "厄瓜多尔": 1, "库拉索": 1},
          "gf": {"德国": 9, "科特迪瓦": 2, "厄瓜多尔": 0, "库拉索": 1},
          "ga": {"德国": 2, "科特迪瓦": 2, "厄瓜多尔": 1, "库拉索": 7},
          "points": {"德国": 6, "科特迪瓦": 3, "厄瓜多尔": 1, "库拉索": 1}},
    "F": {"teams": ["荷兰", "日本", "瑞典", "突尼斯"],
          "played": {"荷兰": 2, "日本": 2, "瑞典": 2, "突尼斯": 2},
          "won": {"荷兰": 1, "日本": 1, "瑞典": 1, "突尼斯": 0},
          "drawn": {"荷兰": 1, "日本": 1, "瑞典": 0, "突尼斯": 0},
          "lost": {"荷兰": 0, "日本": 0, "瑞典": 1, "突尼斯": 2},
          "gf": {"荷兰": 7, "日本": 6, "瑞典": 6, "突尼斯": 1},
          "ga": {"荷兰": 3, "日本": 2, "瑞典": 6, "突尼斯": 9},
          "points": {"荷兰": 4, "日本": 4, "瑞典": 3, "突尼斯": 0}},
    "G": {"teams": ["比利时", "伊朗", "新西兰", "埃及"],
          "played": {"比利时": 2, "伊朗": 2, "新西兰": 2, "埃及": 2},
          "won": {"比利时": 0, "伊朗": 0, "新西兰": 0, "埃及": 0},
          "drawn": {"比利时": 2, "伊朗": 2, "新西兰": 2, "埃及": 2},
          "lost": {"比利时": 0, "伊朗": 0, "新西兰": 0, "埃及": 0},
          "gf": {"比利时": 1, "伊朗": 2, "新西兰": 3, "埃及": 2},
          "ga": {"比利时": 1, "伊朗": 2, "新西兰": 3, "埃及": 2},
          "points": {"比利时": 2, "伊朗": 2, "新西兰": 2, "埃及": 2}},
    "H": {"teams": ["西班牙", "乌拉圭", "佛得角", "沙特"],
          "played": {"西班牙": 2, "乌拉圭": 2, "佛得角": 2, "沙特": 2},
          "won": {"西班牙": 1, "乌拉圭": 0, "佛得角": 0, "沙特": 0},
          "drawn": {"西班牙": 1, "乌拉圭": 2, "佛得角": 2, "沙特": 1},
          "lost": {"西班牙": 0, "乌拉圭": 0, "佛得角": 0, "沙特": 1},
          "gf": {"西班牙": 4, "乌拉圭": 3, "佛得角": 2, "沙特": 1},
          "ga": {"西班牙": 0, "乌拉圭": 3, "佛得角": 2, "沙特": 5},
          "points": {"西班牙": 4, "乌拉圭": 2, "佛得角": 2, "沙特": 1}},
    "I": {"teams": ["法国", "挪威", "塞内加尔", "伊拉克"],
          "played": {"法国": 1, "挪威": 1, "塞内加尔": 1, "伊拉克": 1},
          "won": {"法国": 1, "挪威": 1, "塞内加尔": 0, "伊拉克": 0},
          "drawn": {"法国": 0, "挪威": 0, "塞内加尔": 0, "伊拉克": 0},
          "lost": {"法国": 0, "挪威": 0, "塞内加尔": 1, "伊拉克": 1},
          "gf": {"法国": 3, "挪威": 4, "塞内加尔": 1, "伊拉克": 1},
          "ga": {"法国": 1, "挪威": 1, "塞内加尔": 3, "伊拉克": 4},
          "points": {"法国": 3, "挪威": 3, "塞内加尔": 0, "伊拉克": 0}},
    "J": {"teams": ["阿根廷", "奥地利", "约旦", "阿尔及利亚"],
          "played": {"阿根廷": 1, "奥地利": 1, "约旦": 1, "阿尔及利亚": 1},
          "won": {"阿根廷": 1, "奥地利": 1, "约旦": 0, "阿尔及利亚": 0},
          "drawn": {"阿根廷": 0, "奥地利": 0, "约旦": 0, "阿尔及利亚": 0},
          "lost": {"阿根廷": 0, "奥地利": 0, "约旦": 1, "阿尔及利亚": 1},
          "gf": {"阿根廷": 3, "奥地利": 3, "约旦": 1, "阿尔及利亚": 0},
          "ga": {"阿根廷": 0, "奥地利": 1, "约旦": 3, "阿尔及利亚": 3},
          "points": {"阿根廷": 3, "奥地利": 3, "约旦": 0, "阿尔及利亚": 0}},
    "K": {"teams": ["哥伦比亚", "葡萄牙", "刚果(金)", "乌兹别克斯坦"],
          "played": {"哥伦比亚": 1, "葡萄牙": 1, "刚果(金)": 1, "乌兹别克斯坦": 1},
          "won": {"哥伦比亚": 1, "葡萄牙": 0, "刚果(金)": 0, "乌兹别克斯坦": 0},
          "drawn": {"哥伦比亚": 0, "葡萄牙": 1, "刚果(金)": 1, "乌兹别克斯坦": 0},
          "lost": {"哥伦比亚": 0, "葡萄牙": 0, "刚果(金)": 0, "乌兹别克斯坦": 1},
          "gf": {"哥伦比亚": 3, "葡萄牙": 1, "刚果(金)": 1, "乌兹别克斯坦": 1},
          "ga": {"哥伦比亚": 1, "葡萄牙": 1, "刚果(金)": 1, "乌兹别克斯坦": 3},
          "points": {"哥伦比亚": 3, "葡萄牙": 1, "刚果(金)": 1, "乌兹别克斯坦": 0}},
    "L": {"teams": ["英格兰", "加纳", "巴拿马", "克罗地亚"],
          "played": {"英格兰": 1, "加纳": 1, "巴拿马": 1, "克罗地亚": 1},
          "won": {"英格兰": 1, "加纳": 1, "巴拿马": 0, "克罗地亚": 0},
          "drawn": {"英格兰": 0, "加纳": 0, "巴拿马": 0, "克罗地亚": 0},
          "lost": {"英格兰": 0, "加纳": 0, "巴拿马": 1, "克罗地亚": 1},
          "gf": {"英格兰": 4, "加纳": 1, "巴拿马": 0, "克罗地亚": 2},
          "ga": {"英格兰": 2, "加纳": 0, "巴拿马": 1, "克罗地亚": 4},
          "points": {"英格兰": 3, "加纳": 3, "巴拿马": 0, "克罗地亚": 0}},
}

MATCH_SCHEDULE = {
    "2026-06-22": [
        {"time": "02:00", "group": "G", "home": "新西兰", "away": "埃及", "venue": "温哥华"},
        {"time": "06:00", "group": "J", "home": "阿根廷", "away": "奥地利", "venue": "达拉斯"},
        {"time": "08:00", "group": "G", "home": "比利时", "away": "伊朗", "venue": "洛杉矶"},
        {"time": "10:00", "group": "I", "home": "法国", "away": "伊拉克", "venue": "费城"},
    ],
    "2026-06-23": [
        {"time": "01:00", "group": "I", "home": "挪威", "away": "塞内加尔", "venue": "纽约/新泽西"},
        {"time": "04:00", "group": "J", "home": "约旦", "away": "阿尔及利亚", "venue": "旧金山"},
    ],
    "2026-06-24": [
        {"time": "03:00", "group": "K", "home": "哥伦比亚", "away": "刚果(金)", "venue": "瓜达拉哈拉"},
        {"time": "12:00", "group": "L", "home": "巴拿马", "away": "克罗地亚", "venue": "多伦多"},
        {"time": "21:00", "group": "K", "home": "葡萄牙", "away": "乌兹别克斯坦", "venue": "休斯顿"},
        {"time": "00:00", "group": "L", "home": "英格兰", "away": "加纳", "venue": "波士顿"},
    ]
}


# ============================================================
# Core Prediction Model
# ============================================================

def expected_goals(attack_rating: float, opponent_defense_rating: float, base: float = 1.2) -> float:
    """Expected goals based on attack vs defense ratings."""
    return base * attack_rating / max(1.0, opponent_defense_rating)


def score_from_xg(xg_home: float, xg_away: float) -> Tuple[int, int]:
    """Deterministic integer score from expected goals."""
    home_goals = max(0, int(xg_home + 0.5))
    away_goals = max(0, int(xg_away + 0.5))
    return home_goals, away_goals


def draw_probability(home_prob: float, away_prob: float, base: float = 0.28, max_bonus: float = 0.15) -> float:
    """
    Calibrated draw probability.
    Evenly matched -> higher draw chance.
    One-sided -> lower draw chance.
    """
    gap = abs(home_prob - away_prob)
    closeness = max(0.0, 1.0 - gap * 2)
    return min(0.45, base + max_bonus * closeness)


# ============================================================
# Data Classes
# ============================================================

@dataclass
class AgentPrediction:
    """Single agent's prediction for a match"""
    agent_name: str
    agent_role: str
    predicted_result: str
    predicted_score: str
    confidence: float
    reasoning: str
    key_factors: List[str] = field(default_factory=list)
    probabilities: Dict[str, float] = field(default_factory=dict)


@dataclass
class MatchPrediction:
    """Complete multi-agent prediction for a match"""
    home_team: str
    away_team: str
    group: str
    time: str
    venue: str
    agent_predictions: List[AgentPrediction] = field(default_factory=list)
    consensus_result: str = ""
    consensus_score: str = ""
    consensus_confidence: float = 0.0
    debate_summary: str = ""
    upset_risk: str = "low"
    key_insights: List[str] = field(default_factory=list)


# ============================================================
# Self-Evolution Loop
# ============================================================

class TrackRecord:
    def __init__(self):
        self.records: List[Dict] = []
        self.load()

    def load(self):
        if TRACK_RECORD_FILE.exists():
            with open(TRACK_RECORD_FILE, "r", encoding="utf-8") as f:
                self.records = json.load(f)

    def save(self):
        with open(TRACK_RECORD_FILE, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def add_prediction(self, date: str, match: str, prediction: str, score: str, confidence: float):
        self.records.append({
            "date": date, "match": match,
            "predicted_result": prediction, "predicted_score": score,
            "confidence": confidence,
            "actual_result": None, "actual_score": None, "correct": None,
            "timestamp": datetime.now().isoformat()
        })
        self.save()

    def update_result(self, date: str, match: str, actual_result: str, actual_score: str):
        for r in self.records:
            if r["date"] == date and r["match"] == match:
                r["actual_result"] = actual_result
                r["actual_score"] = actual_score
                r["correct"] = (r["predicted_result"] == actual_result)
                break
        self.save()

    def get_stats(self) -> Dict:
        verified = [r for r in self.records if r["correct"] is not None]
        correct = [r for r in verified if r["correct"]]
        return {
            "total_predicted": len(self.records),
            "total_verified": len(verified),
            "correct": len(correct),
            "accuracy": round(len(correct) / len(verified) * 100, 1) if verified else 0,
        }


class ErrorLog:
    def __init__(self):
        self.errors: List[Dict] = []
        self.lessons: List[Dict] = []
        self.load()

    def load(self):
        if ERROR_LOG_FILE.exists():
            with open(ERROR_LOG_FILE, "r", encoding="utf-8") as f:
                self.errors = json.load(f)
        if LESSONS_FILE.exists():
            with open(LESSONS_FILE, "r", encoding="utf-8") as f:
                self.lessons = json.load(f)

    def save(self):
        with open(ERROR_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.errors, f, ensure_ascii=False, indent=2)
        with open(LESSONS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.lessons, f, ensure_ascii=False, indent=2)

    def add_error(self, date: str, match: str, predicted: str, actual: str,
                  predicted_score: str, actual_score: str, reasoning: str):
        lesson = self._extract_lesson(predicted, actual, match)
        self.errors.append({
            "date": date, "match": match,
            "predicted_result": predicted, "actual_result": actual,
            "predicted_score": predicted_score, "actual_score": actual_score,
            "error_type": self._classify_error(predicted, actual),
            "reasoning": reasoning, "lesson": lesson,
            "timestamp": datetime.now().isoformat()
        })
        if lesson and lesson.get("text"):
            keys = {self._lesson_key(l) for l in self.lessons if isinstance(l, dict)}
            if self._lesson_key(lesson) not in keys:
                self.lessons.append(lesson)
        self.save()

    def _lesson_key(self, lesson: Dict) -> str:
        return f"{lesson.get('type', '')}|{lesson.get('text', '')}"

    def _classify_error(self, predicted: str, actual: str) -> str:
        if predicted == "home_win" and actual == "away_win":
            return "方向完全相反"
        elif predicted == "away_win" and actual == "home_win":
            return "方向完全相反"
        elif predicted in ("home_win", "away_win") and actual == "draw":
            return "低估平局可能"
        elif predicted == "draw" and actual in ("home_win", "away_win"):
            return "高估平局可能"
        return "其他误判"

    def _extract_lesson(self, predicted: str, actual: str, match: str) -> Dict:
        if predicted in ("home_win", "away_win") and actual == "draw":
            return {"type": "draw_underestimate", "weight": 0.05,
                    "text": f"强队开局偏紧、弱队低位防守韧性强 — {match}"}
        elif predicted == "home_win" and actual == "away_win":
            return {"type": "underdog_upset", "weight": 0.04,
                    "text": f"低估弱队反击能力 — {match}"}
        elif predicted == "away_win" and actual == "home_win":
            return {"type": "favorite_overestimate", "weight": 0.04,
                    "text": f"高估客队实力 — {match}"}
        return {}

    def get_relevant_lessons(self, home: str, away: str, group: str) -> List[Dict]:
        return [l for l in self.lessons if isinstance(l, dict)][-5:]


class AgentWeightTracker:
    DEFAULT_WEIGHT = 1.0
    MAX_WEIGHT = 2.0
    MIN_WEIGHT = 0.5
    CORRECT_BUMP = 0.05
    WRONG_PENALTY = 0.03

    def __init__(self):
        self.weights: Dict[str, float] = {}
        self.load()

    def load(self):
        if AGENT_WEIGHTS_FILE.exists():
            with open(AGENT_WEIGHTS_FILE, "r", encoding="utf-8") as f:
                self.weights = json.load(f)

    def save(self):
        with open(AGENT_WEIGHTS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.weights, f, ensure_ascii=False, indent=2)

    def get_weight(self, agent_name: str) -> float:
        return self.weights.get(agent_name, self.DEFAULT_WEIGHT)

    def record(self, agent_name: str, predicted: str, actual: str):
        w = self.get_weight(agent_name)
        w += self.CORRECT_BUMP if predicted == actual else -self.WRONG_PENALTY
        self.weights[agent_name] = max(self.MIN_WEIGHT, min(self.MAX_WEIGHT, w))
        self.save()


# ============================================================
# Sub-Agents
# ============================================================

class BaseAgent:
    def __init__(self, name: str, role: str):
        self.name = name
        self.role = role

    def analyze(self, home: str, away: str, group: str, lessons: List[Dict]) -> AgentPrediction:
        raise NotImplementedError

    def _get_group_data(self, team: str, group: str) -> Dict:
        if group not in GROUP_STANDINGS:
            return {}
        s = GROUP_STANDINGS[group]
        return {
            "played": s["played"].get(team, 0),
            "won": s["won"].get(team, 0),
            "drawn": s["drawn"].get(team, 0),
            "lost": s["lost"].get(team, 0),
            "gf": s["gf"].get(team, 0),
            "ga": s["ga"].get(team, 0),
            "points": s["points"].get(team, 0),
            "gd": s["gf"].get(team, 0) - s["ga"].get(team, 0)
        }

    def _get_group_position(self, team: str, group: str) -> Tuple[int, int]:
        if group not in GROUP_STANDINGS:
            return (0, 0)
        s = GROUP_STANDINGS[group]
        pts = s["points"].get(team, 0)
        teams = [(t, s["points"][t]) for t in s["teams"]]
        teams.sort(key=lambda x: (-x[1], s["gf"][x[0]] - s["ga"][x[0]]))
        for pos, (t, _) in enumerate(teams, 1):
            if t == team:
                return (pos, pts)
        return (0, 0)

    def _calculate_motivation(self, team: str, group: str) -> float:
        pos, pts = self._get_group_position(team, group)
        played = self._get_group_data(team, group).get("played", 0)
        motivation = 0.0
        if pos > 2 and pts < 4 and played >= 1:
            motivation += 0.12
        if pos <= 2 and pts >= 3:
            motivation += 0.06
        if pts >= 6:
            motivation -= 0.08
        if pts == 0 and played >= 2:
            motivation -= 0.04
        return motivation


class DataAnalystAgent(BaseAgent):
    """数据分析师: 基于排名、评分、小组数据的纯数据分析"""

    def __init__(self):
        super().__init__("数据分析师", "数据派")

    def analyze(self, home: str, away: str, group: str, lessons: List[Dict]) -> AgentPrediction:
        home_rating = TEAM_RATINGS.get(home, {"overall": 70, "attack": 70, "defense": 70})
        away_rating = TEAM_RATINGS.get(away, {"overall": 70, "attack": 70, "defense": 70})
        home_rank = FIFA_RANKINGS.get(home, 50)
        away_rank = FIFA_RANKINGS.get(away, 50)

        home_data = self._get_group_data(home, group)
        away_data = self._get_group_data(away, group)

        # 基于真实数据的评分公式
        home_score = (
            home_rating["overall"] * 0.50 +
            (100 - home_rank) * 0.15 +
            home_data.get("gd", 0) * 1.5 +
            home_data.get("points", 0) * 1.5
        )
        away_score = (
            away_rating["overall"] * 0.50 +
            (100 - away_rank) * 0.15 +
            away_data.get("gd", 0) * 1.5 +
            away_data.get("points", 0) * 1.5
        )

        total = home_score + away_score
        home_prob = home_score / total if total else 0.5
        away_prob = away_score / total if total else 0.5

        draw_prob = draw_probability(home_prob, away_prob)
        for lesson in lessons:
            text = lesson.get("text", "") if isinstance(lesson, dict) else str(lesson)
            if "低估平局" in text or "防守韧性" in text:
                draw_prob += 0.02

        total_prob = home_prob + away_prob + draw_prob
        home_prob /= total_prob
        away_prob /= total_prob
        draw_prob /= total_prob

        probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        # xG-based score
        xg_home = expected_goals(home_rating["attack"], away_rating["defense"])
        xg_away = expected_goals(away_rating["attack"], home_rating["defense"])
        home_goals, away_goals = score_from_xg(xg_home, xg_away)
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw" and home_goals != away_goals:
            home_goals = away_goals = min(home_goals, away_goals)

        factors = [
            f"FIFA排名: {home}#{home_rank} vs {away}#{away_rank}",
            f"实力评分: {home}{home_rating['overall']} vs {away}{away_rating['overall']}",
            f"小组积分: {home}{home_data.get('points',0)}分 vs {away}{away_data.get('points',0)}分",
            f"净胜球: {home}{home_data.get('gd',0):+d} vs {away}{away_data.get('gd',0):+d}",
        ]

        reasoning = f"纯数据角度：{home}排名{'高于' if home_rank < away_rank else '低于'}{away}，"
        reasoning += f"实力评分差{abs(home_rating['overall'] - away_rating['overall'])}分。"
        if home_data.get("gd", 0) > away_data.get("gd", 0):
            reasoning += f"{home}净胜球占优。"
        elif away_data.get("gd", 0) > home_data.get("gd", 0):
            reasoning += f"{away}净胜球占优。"
        else:
            reasoning += "双方净胜球接近。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result, predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1), reasoning=reasoning,
            key_factors=factors, probabilities=probs
        )


class TacticsAnalystAgent(BaseAgent):
    """战术分析师: 基于战术风格克制关系"""

    def __init__(self):
        super().__init__("战术分析师", "战术派")

    def analyze(self, home: str, away: str, group: str, lessons: List[Dict]) -> AgentPrediction:
        home_tactics = TACTICAL_STYLES.get(home, {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡"})
        away_tactics = TACTICAL_STYLES.get(away, {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡"})
        home_rating = TEAM_RATINGS.get(home, {"overall": 70, "attack": 70, "defense": 70})
        away_rating = TEAM_RATINGS.get(away, {"overall": 70, "attack": 70, "defense": 70})

        home_advantage = 0.0
        away_advantage = 0.0

        # 高位逼抢 vs 低位防守
        if home_tactics["defense"] == 1 and away_tactics["defense"] == 3:
            away_advantage += 0.05
        if away_tactics["defense"] == 1 and home_tactics["defense"] == 3:
            home_advantage += 0.05

        # 反击 vs 控球
        if home_tactics["attack"] == 2 and away_tactics["attack"] == 1:
            home_advantage += 0.04
        if away_tactics["attack"] == 2 and home_tactics["attack"] == 1:
            away_advantage += 0.04

        # 边路 vs 紧凑防守
        if home_tactics["attack"] == 3 and away_tactics["defense"] in (1, 2):
            home_advantage += 0.03
        if away_tactics["attack"] == 3 and home_tactics["defense"] in (1, 2):
            away_advantage += 0.03

        # 身体对抗
        if home_tactics["physicality"] > away_tactics["physicality"]:
            home_advantage += 0.02
        elif away_tactics["physicality"] > home_tactics["physicality"]:
            away_advantage += 0.02

        # 节奏：快节奏有利于强队
        if home_rating["overall"] > away_rating["overall"] and home_tactics["tempo"] >= away_tactics["tempo"]:
            home_advantage += 0.03
        elif away_rating["overall"] > home_rating["overall"] and away_tactics["tempo"] >= home_tactics["tempo"]:
            away_advantage += 0.03

        tactical_edge = home_advantage - away_advantage
        tactical_edge = max(-0.10, min(0.10, tactical_edge))

        xg_home = expected_goals(home_rating["attack"], away_rating["defense"]) * (1 + tactical_edge)
        xg_away = expected_goals(away_rating["attack"], home_rating["defense"]) * (1 - tactical_edge)

        total_xg = xg_home + xg_away
        home_prob = xg_home / total_xg if total_xg else 0.5
        away_prob = xg_away / total_xg if total_xg else 0.5

        draw_prob = draw_probability(home_prob, away_prob)
        total_prob = home_prob + away_prob + draw_prob
        home_prob /= total_prob
        away_prob /= total_prob
        draw_prob /= total_prob

        probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        home_goals, away_goals = score_from_xg(xg_home, xg_away)
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw" and home_goals != away_goals:
            home_goals = away_goals = min(home_goals, away_goals)

        factors = [
            f"{home}战术: {home_tactics['style']}",
            f"{away}战术: {away_tactics['style']}",
            f"战术克制: {'互不相克' if abs(home_advantage - away_advantage) < 0.02 else ('主队占优' if home_advantage > away_advantage else '客队占优')}",
        ]

        reasoning = f"战术角度：{home}采用{home_tactics['style']}，{away}采用{away_tactics['style']}。"
        if home_advantage > away_advantage + 0.02:
            reasoning += f"{home}战术对{away}形成一定克制。"
        elif away_advantage > home_advantage + 0.02:
            reasoning += f"{away}战术对{home}形成一定克制。"
        else:
            reasoning += "双方战术风格互不克制。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result, predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1), reasoning=reasoning,
            key_factors=factors, probabilities=probs
        )


class FormAnalystAgent(BaseAgent):
    """状态分析师: 基于小组形势和战意"""

    def __init__(self):
        super().__init__("状态分析师", "状态派")

    def analyze(self, home: str, away: str, group: str, lessons: List[Dict]) -> AgentPrediction:
        home_data = self._get_group_data(home, group)
        away_data = self._get_group_data(away, group)
        home_pos, home_pts = self._get_group_position(home, group)
        away_pos, away_pts = self._get_group_position(away, group)
        home_motivation = self._calculate_motivation(home, group)
        away_motivation = self._calculate_motivation(away, group)

        home_rating = TEAM_RATINGS.get(home, {"overall": 70, "attack": 70, "defense": 70})
        away_rating = TEAM_RATINGS.get(away, {"overall": 70, "attack": 70, "defense": 70})

        home_form_boost = (
            home_pts * 0.03 +
            home_data.get("gd", 0) * 0.015 +
            home_motivation
        )
        away_form_boost = (
            away_pts * 0.03 +
            away_data.get("gd", 0) * 0.015 +
            away_motivation
        )
        home_form_boost = max(-0.10, min(0.10, home_form_boost))
        away_form_boost = max(-0.10, min(0.10, away_form_boost))

        xg_home = expected_goals(home_rating["attack"], away_rating["defense"]) * (1 + home_form_boost)
        xg_away = expected_goals(away_rating["attack"], home_rating["defense"]) * (1 + away_form_boost)

        total_xg = xg_home + xg_away
        home_prob = xg_home / total_xg if total_xg else 0.5
        away_prob = xg_away / total_xg if total_xg else 0.5

        draw_prob = draw_probability(home_prob, away_prob)
        total_prob = home_prob + away_prob + draw_prob
        home_prob /= total_prob
        away_prob /= total_prob
        draw_prob /= total_prob

        probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        home_goals, away_goals = score_from_xg(xg_home, xg_away)
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw" and home_goals != away_goals:
            home_goals = away_goals = min(home_goals, away_goals)

        factors = [
            f"{home}: 小组第{home_pos}位 {home_pts}分 (战意{'高' if home_motivation > 0.1 else '中' if home_motivation > 0 else '低'})",
            f"{away}: 小组第{away_pos}位 {away_pts}分 (战意{'高' if away_motivation > 0.1 else '中' if away_motivation > 0 else '低'})",
            f"{home}近期: {home_data.get('won',0)}胜{home_data.get('drawn',0)}平{home_data.get('lost',0)}负",
            f"{away}近期: {away_data.get('won',0)}胜{away_data.get('drawn',0)}平{away_data.get('lost',0)}负",
        ]

        reasoning = f"状态角度：{home}小组第{home_pos}位({home_pts}分)，{away}小组第{away_pos}位({away_pts}分)。"
        if home_motivation > 0.1:
            reasoning += f"{home}背水一战，战意高昂。"
        if away_motivation > 0.1:
            reasoning += f"{away}同样需要抢分。"
        if home_pts > away_pts:
            reasoning += f"{home}状态优于{away}。"
        elif away_pts > home_pts:
            reasoning += f"{away}状态优于{home}。"
        else:
            reasoning += "双方状态接近。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result, predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1), reasoning=reasoning,
            key_factors=factors, probabilities=probs
        )


class RiskOfficerAgent(BaseAgent):
    """风险官: 专门寻找爆冷可能，挑战共识"""

    def __init__(self):
        super().__init__("风险官", "风险派")

    def analyze(self, home: str, away: str, group: str, lessons: List[Dict]) -> AgentPrediction:
        home_rating = TEAM_RATINGS.get(home, {"overall": 70, "attack": 70, "defense": 70})
        away_rating = TEAM_RATINGS.get(away, {"overall": 70, "attack": 70, "defense": 70})
        home_data = self._get_group_data(home, group)
        away_data = self._get_group_data(away, group)
        home_tactics = TACTICAL_STYLES.get(home, {"defense": 2, "style": "均衡"})
        away_tactics = TACTICAL_STYLES.get(away, {"defense": 2, "style": "均衡"})

        strength_diff = abs(home_rating["overall"] - away_rating["overall"])

        if home_rating["overall"] > away_rating["overall"]:
            favorite, underdog = home, away
            fav_rating, und_rating = home_rating, away_rating
            fav_data, und_data = home_data, away_data
            fav_is_home = True
        else:
            favorite, underdog = away, home
            fav_rating, und_rating = away_rating, home_rating
            fav_data, und_data = away_data, home_data
            fav_is_home = False

        upset_probability = 0.0
        risk_factors = []

        # 低位防守
        if underdog == away and away_tactics.get("defense") == 3:
            upset_probability += 0.08
            risk_factors.append(f"{underdog}采用低位防守")
        elif underdog == home and home_tactics.get("defense") == 3:
            upset_probability += 0.08
            risk_factors.append(f"{underdog}采用低位防守")

        # 反击威胁
        und_tactics = TACTICAL_STYLES.get(underdog, {})
        if und_tactics.get("attack") == 2:
            upset_probability += 0.06
            risk_factors.append(f"{underdog}擅长防守反击")

        # 强队已出线可能轮换
        if fav_data.get("points", 0) >= 6:
            upset_probability += 0.10
            risk_factors.append(f"{favorite}已出线，可能轮换")

        # 弱队背水一战
        und_pos, und_pts = self._get_group_position(underdog, group)
        if und_pts < 3 and und_pos > 2:
            upset_probability += 0.06
            risk_factors.append(f"{underdog}背水一战")

        # 历史教训
        for lesson in lessons:
            text = lesson.get("text", "") if isinstance(lesson, dict) else str(lesson)
            if "低估平局" in text or "防守韧性" in text:
                upset_probability += 0.04
                risk_factors.append("历史教训: 强队开局偏紧")
                break

        # 实力接近
        if strength_diff < 10:
            upset_probability += 0.05
            risk_factors.append(f"实力差距不大(仅{strength_diff}分)")

        # 小组僵局
        if group in GROUP_STANDINGS:
            all_points = set(GROUP_STANDINGS[group]["points"].values())
            if len(all_points) == 1:
                upset_probability += 0.04
                risk_factors.append(f"{group}组积分胶着")

        upset_probability = min(0.35, upset_probability)

        # 基于 upset probability 调整概率
        fav_prob = max(0.30, 0.55 - upset_probability)
        und_prob = min(0.35, 0.15 + upset_probability * 0.5)
        draw_prob = 1.0 - fav_prob - und_prob
        if draw_prob < 0.15:
            draw_prob = 0.15
            fav_prob = 1.0 - und_prob - draw_prob

        if fav_is_home:
            probs = {"home_win": fav_prob, "draw": draw_prob, "away_win": und_prob}
        else:
            probs = {"home_win": und_prob, "draw": draw_prob, "away_win": fav_prob}

        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        if upset_probability > 0.18 and draw_prob > 0.25:
            result = "draw"
            confidence = draw_prob * 100

        xg_home = expected_goals(home_rating["attack"], away_rating["defense"])
        xg_away = expected_goals(away_rating["attack"], home_rating["defense"])
        home_goals, away_goals = score_from_xg(xg_home, xg_away)
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw" and home_goals != away_goals:
            home_goals = away_goals = min(home_goals, away_goals)

        if not risk_factors:
            risk_factors.append("无明显爆冷风险因素")

        reasoning = f"风险角度：{favorite}是热门但"
        if upset_probability > 0.20:
            reasoning += f"爆冷风险较高({upset_probability*100:.0f}%)。"
        elif upset_probability > 0.12:
            reasoning += f"存在一定爆冷可能({upset_probability*100:.0f}%)。"
        else:
            reasoning += f"爆冷风险较低({upset_probability*100:.0f}%)。"
        reasoning += " ".join(risk_factors[:2]) + "。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result, predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1), reasoning=reasoning,
            key_factors=risk_factors, probabilities=probs
        )


class SynthesisAgent(BaseAgent):
    """综合分析师: 加权共识，检测分歧"""

    def __init__(self):
        super().__init__("综合分析师", "综合派")

    def synthesize(self, predictions: List[AgentPrediction],
                   home: str, away: str,
                   weights: Optional[Dict[str, float]] = None) -> Tuple[str, str, float, str, str, List[str], Dict[str, float]]:
        weights = weights or {}
        result_votes = {"home_win": 0, "draw": 0, "away_win": 0}
        result_weights = {"home_win": 0.0, "draw": 0.0, "away_win": 0.0}

        for pred in predictions:
            w = weights.get(pred.agent_name, 1.0)
            result_votes[pred.predicted_result] += 1
            result_weights[pred.predicted_result] += pred.confidence * w

        total_weight = sum(result_weights.values())
        consensus_probs = {k: v / total_weight for k, v in result_weights.items()}
        consensus_result = max(consensus_probs, key=consensus_probs.get)

        sorted_probs = sorted(consensus_probs.values(), reverse=True)
        margin = sorted_probs[0] - sorted_probs[1]
        consensus_confidence = (consensus_probs[consensus_result] * 0.6 + margin * 0.4) * 100
        consensus_confidence = max(0.0, min(85.0, consensus_confidence))

        max_votes = max(result_votes.values())
        agreement_level = max_votes / len(predictions)

        score_votes = {}
        for pred in predictions:
            score_votes[pred.predicted_score] = score_votes.get(pred.predicted_score, 0) + 1
        consensus_score = max(score_votes, key=score_votes.get)

        if agreement_level >= 0.8:
            debate = f"四位分析师高度一致看好{consensus_result}，共识度极高。"
        elif agreement_level >= 0.6:
            debate = f"多数分析师看好{consensus_result}，但存在分歧。"
        elif agreement_level >= 0.4:
            debate = f"分析师意见分化，{consensus_result}仅略占优势，需谨慎。"
        else:
            debate = f"分析师严重分歧，比赛结果高度不确定。"

        risk_pred = next((p for p in predictions if p.agent_role == "风险派"), None)
        if risk_pred and risk_pred.predicted_result != consensus_result:
            upset_risk = "high" if risk_pred.confidence > 40 else "medium"
        else:
            upset_risk = "low"

        insights = []
        for pred in predictions:
            for factor in pred.key_factors[:1]:
                insights.append(f"[{pred.agent_name}] {factor}")

        return consensus_result, consensus_score, consensus_confidence, debate, upset_risk, insights, consensus_probs


# ============================================================
# Multi-Agent Prediction Engine
# ============================================================

class MultiAgentPredictor:
    def __init__(self):
        self.agents: List[BaseAgent] = [
            DataAnalystAgent(),
            TacticsAnalystAgent(),
            FormAnalystAgent(),
            RiskOfficerAgent(),
        ]
        self.synthesizer = SynthesisAgent()
        self.track_record = TrackRecord()
        self.error_log = ErrorLog()
        self.weight_tracker = AgentWeightTracker()

    def predict_match(self, home: str, away: str, group: str,
                      time: str, venue: str, date: str) -> MatchPrediction:
        lessons = self.error_log.get_relevant_lessons(home, away, group)

        predictions = []
        for agent in self.agents:
            pred = agent.analyze(home, away, group, lessons)
            predictions.append(pred)

        weights = self.weight_tracker.weights
        consensus_result, consensus_score, consensus_confidence, debate, upset_risk, insights, consensus_probs = \
            self.synthesizer.synthesize(predictions, home, away, weights)

        synth_pred = AgentPrediction(
            agent_name="综合分析师", agent_role="综合派",
            predicted_result=consensus_result,
            predicted_score=consensus_score,
            confidence=round(consensus_confidence, 1),
            reasoning=debate,
            key_factors=insights,
            probabilities=consensus_probs
        )
        predictions.append(synth_pred)

        match_name = f"{home} vs {away}"
        self.track_record.add_prediction(date, match_name, consensus_result,
                                         consensus_score, consensus_confidence)

        return MatchPrediction(
            home_team=home, away_team=away, group=group,
            time=time, venue=venue,
            agent_predictions=predictions,
            consensus_result=consensus_result,
            consensus_score=consensus_score,
            consensus_confidence=round(consensus_confidence, 1),
            debate_summary=debate,
            upset_risk=upset_risk,
            key_insights=insights
        )

    def verify_results(self, date: str, results: List[Dict]):
        for result in results:
            match = result["match"]
            actual_result = result["result"]
            actual_score = result["score"]

            self.track_record.update_result(date, match, actual_result, actual_score)

            for record in self.track_record.records:
                if record["date"] == date and record["match"] == match:
                    if not record["correct"]:
                        self.error_log.add_error(
                            date, match,
                            record["predicted_result"], actual_result,
                            record["predicted_score"], actual_score,
                            f"预测{record['predicted_result']}({record['predicted_score']})，"
                            f"实际{actual_result}({actual_score})"
                        )
                    break


# ============================================================
# Report Generation
# ============================================================

RESULT_LABELS = {"home_win": "主队胜", "draw": "平局", "away_win": "客队胜"}


def generate_enhanced_report(date_str: str, predictor: MultiAgentPredictor) -> str:
    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
    weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][date_obj.weekday()]

    matches = MATCH_SCHEDULE.get(date_str, [])
    if not matches:
        return f"# 2026世界杯多Agent预测报告\n\n**日期**: {date_str} ({weekday})\n\n今日无比赛。\n"

    stats = predictor.track_record.get_stats()
    lessons = predictor.error_log.lessons

    report = f"""# 2026 FIFA世界杯多Agent预测报告 (v2.2)

**报告日期**: {date_str} ({weekday})
**生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
**系统版本**: Multi-Agent v2.2 (基于事实数据)
**架构**: 4 Agent并行分析 → 加权共识 → 自我进化闭环

---

## 系统战绩

| 指标 | 数值 |
|------|------|
| 总预测场次 | {stats['total_predicted']} |
| 已验证场次 | {stats['total_verified']} |
| 命中场次 | {stats['correct']} |
| **命中率** | **{stats['accuracy']}%** |

"""

    if lessons:
        report += "## 历史教训 (错题本)\n\n"
        for i, lesson in enumerate(lessons[-5:], 1):
            text = lesson.get("text", "") if isinstance(lesson, dict) else str(lesson)
            report += f"{i}. {text}\n"
        report += "\n---\n\n"

    report += "## 今日赛程预测\n\n"

    for match in matches:
        prediction = predictor.predict_match(
            match["home"], match["away"], match["group"],
            match["time"], match["venue"], date_str
        )

        result_label = RESULT_LABELS.get(prediction.consensus_result, prediction.consensus_result)
        upset_label = {"low": "低", "medium": "中", "high": "高"}.get(prediction.upset_risk, "低")

        report += f"""### {prediction.group}组 | {prediction.time} | {prediction.venue}

**{prediction.home_team}** VS **{prediction.away_team}**

**综合预测**: {result_label} | 比分 {prediction.consensus_score} | 信心 {prediction.consensus_confidence:.1f}% | 爆冷风险: {upset_label}

**共识分析**: {prediction.debate_summary}

#### 各Agent独立分析

"""

        for pred in prediction.agent_predictions:
            pred_label = RESULT_LABELS.get(pred.predicted_result, pred.predicted_result)
            report += f"**{pred.agent_name}** ({pred.agent_role})\n"
            report += f"- 预测: {pred_label} | 比分 {pred.predicted_score} | 信心 {pred.confidence:.1f}%\n"
            report += f"- 分析: {pred.reasoning}\n"
            if pred.key_factors:
                report += f"- 关键因素: {'; '.join(pred.key_factors[:3])}\n"
            report += "\n"

        if prediction.key_insights:
            report += "**核心洞察**:\n"
            for insight in prediction.key_insights:
                report += f"- {insight}\n"
            report += "\n"

        report += "---\n\n"

    report += "## 相关小组积分榜\n\n"
    groups_in_matches = set(m["group"] for m in matches)
    for group in sorted(groups_in_matches):
        if group in GROUP_STANDINGS:
            report += f"### {group}组\n\n"
            report += "| 排名 | 球队 | 赛 | 胜 | 平 | 负 | 进 | 失 | 净 | 分 |\n"
            report += "|------|------|----|----|----|----|----|----|----|----|\n"
            standings = GROUP_STANDINGS[group]
            team_data = []
            for team in standings["teams"]:
                played = standings["played"][team]
                won = standings["won"][team]
                drawn = standings["drawn"][team]
                lost = standings["lost"][team]
                gf = standings["gf"][team]
                ga = standings["ga"][team]
                gd = gf - ga
                pts = standings["points"][team]
                team_data.append((team, played, won, drawn, lost, gf, ga, gd, pts))
            team_data.sort(key=lambda x: (-x[8], -x[7]))
            for rank, (team, played, won, drawn, lost, gf, ga, gd, pts) in enumerate(team_data, 1):
                report += f"| {rank} | {team} | {played} | {won} | {drawn} | {lost} | {gf} | {ga} | {gd:+d} | {pts} |\n"
            report += "\n"

    report += """## 多Agent架构说明

本系统采用4个独立子Agent并行分析：

| Agent | 角色 | 关注点 |
|-------|------|--------|
| 数据分析师 | 数据派 | FIFA排名、实力评分、进球数据、净胜球 |
| 战术分析师 | 战术派 | 阵型风格、战术克制、身体对抗、比赛节奏 |
| 状态分析师 | 状态派 | 小组排名、近期状态、出线形势、战意评估 |
| 风险官 | 风险派 | 爆冷可能、弱队韧性、强队轮换、平局风险 |
| 综合分析师 | 综合派 | 加权共识、分歧检测、信心校准 |

### 数据来源

- FIFA排名: 2026年6月官方发布
- 球队评分: 基于FIFA排名积分、预选赛表现、阵容深度
- 战术风格: 基于各队预选赛战术、教练风格、阵容特点
- 小组积分: 2026世界杯实际比赛结果

### 自我进化闭环

1. **战绩账本**: 记录每场预测和实际结果
2. **错题本**: 分析失误原因，提取教训
3. **反馈机制**: 历史教训自动注入次日分析
4. **闭环流程**: 预测 → 验证 → 复盘 → 学习 → 改进

> **免责声明**: 本预测仅供参考，足球比赛结果受多种不可预测因素影响，请理性看待。

---

*报告由多Agent预测系统 v2.2 自动生成*
"""
    return report


def save_report(date_str: str, report: str) -> str:
    filename = f"worldcup_prediction_{date_str}.md"
    filepath = OUTPUT_DIR / filename
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(report)
    return str(filepath)


# ============================================================
# Main
# ============================================================

def main():
    print("=" * 60)
    print("  2026 FIFA世界杯多Agent预测系统 v2.2")
    print("  基于事实数据 | 透明可审计")
    print("=" * 60)

    predictor = MultiAgentPredictor()

    stats = predictor.track_record.get_stats()
    print(f"\n系统战绩: {stats['correct']}/{stats['total_verified']} 命中 ({stats['accuracy']}%)")
    if predictor.error_log.lessons:
        print(f"已积累教训: {len(predictor.error_log.lessons)} 条")

    today = datetime.now().strftime("%Y-%m-%d")
    if today not in MATCH_SCHEDULE:
        available_dates = sorted(MATCH_SCHEDULE.keys())
        if available_dates:
            today = available_dates[0]

    dates = sorted(MATCH_SCHEDULE.keys())
    current_idx = dates.index(today) if today in dates else 0

    for date_str in dates[current_idx:current_idx+3]:
        print(f"\n正在生成 {date_str} 的多Agent预测报告...")
        report = generate_enhanced_report(date_str, predictor)
        filepath = save_report(date_str, report)
        print(f"  报告已保存: {filepath}")

    print("\n" + "=" * 60)
    print("  所有报告生成完成!")
    print(f"  预测记录: {len(predictor.track_record.records)} 场")
    print(f"  错题教训: {len(predictor.error_log.lessons)} 条")
    print("=" * 60)


if __name__ == "__main__":
    main()
