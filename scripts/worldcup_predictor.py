#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2026 FIFA World Cup Multi-Agent Prediction System
世界杯多Agent预测系统 (Enhanced v2.0)

Based on the harness architecture concept from Datawhale article:
- 5 independent sub-agents with different perspectives (data, tactics, form, risk, synthesis)
- Self-evolving loop: track record + error log + feedback mechanism
- Multi-perspective debate produces better predictions than single-model judgment

Key improvements over v1.0:
1. Multi-Agent Architecture: 5 independent analyst roles debate each match
2. Self-Evolution Loop: Track record (账本) + Error log (错题本) + Feedback
3. Enhanced Data Model: Tactical styles, form momentum, upset detection
4. Debate Summary: Agents' agreements and disagreements are surfaced
"""

import json
import os
import random
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field, asdict
from enum import Enum

# ============================================================
# Configuration
# ============================================================
BASE_DIR = Path("/workspace/football-predictor")
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "predictions"
LOG_DIR = BASE_DIR / "logs"

DATA_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

TRACK_RECORD_FILE = LOG_DIR / "track_record.json"
ERROR_LOG_FILE = LOG_DIR / "error_log.json"
LESSONS_FILE = LOG_DIR / "lessons.json"

# ============================================================
# Team Data
# ============================================================

FIFA_RANKINGS = {
    "阿根廷": 1, "法国": 2, "英格兰": 3, "巴西": 4, "比利时": 5,
    "荷兰": 6, "葡萄牙": 7, "西班牙": 8, "意大利": 9, "德国": 10,
    "乌拉圭": 11, "克罗地亚": 12, "丹麦": 13, "美国": 14, "摩洛哥": 15,
    "瑞士": 16, "日本": 17, "墨西哥": 18, "塞内加尔": 19, "波兰": 20,
    "韩国": 22, "澳大利亚": 23, "厄瓜多尔": 24, "伊朗": 26,
    "加拿大": 28, "突尼斯": 31, "沙特": 32, "加纳": 33, "卡塔尔": 34,
    "苏格兰": 35, "科特迪瓦": 36, "新西兰": 37, "挪威": 38, "瑞典": 39,
    "捷克": 40, "奥地利": 41, "阿尔及利亚": 45, "埃及": 46, "波黑": 47,
    "土耳其": 48, "巴拿马": 57, "哥伦比亚": 60, "巴拉圭": 62, "南非": 64,
    "刚果(金)": 65, "佛得角": 66, "约旦": 67, "伊拉克": 68,
    "乌兹别克斯坦": 69, "海地": 70, "库拉索": 71,
}

TEAM_STRENGTH = {
    "阿根廷": 94, "法国": 93, "英格兰": 92, "巴西": 91, "西班牙": 90,
    "德国": 89, "葡萄牙": 89, "荷兰": 88, "比利时": 87,
    "乌拉圭": 85, "克罗地亚": 85, "美国": 83, "摩洛哥": 83,
    "瑞士": 82, "日本": 82, "墨西哥": 82, "塞内加尔": 81,
    "韩国": 80, "澳大利亚": 79, "厄瓜多尔": 78, "伊朗": 78,
    "加拿大": 77, "突尼斯": 76, "沙特": 76, "加纳": 76,
    "卡塔尔": 75, "苏格兰": 75, "科特迪瓦": 75, "新西兰": 74, "挪威": 74,
    "瑞典": 74, "捷克": 74, "奥地利": 74, "阿尔及利亚": 73,
    "埃及": 73, "波黑": 72, "土耳其": 72, "巴拿马": 69,
    "哥伦比亚": 69, "巴拉圭": 68, "南非": 67, "刚果(金)": 67,
    "佛得角": 66, "约旦": 66, "伊拉克": 66, "乌兹别克斯坦": 65,
    "海地": 64, "库拉索": 63,
}

# Tactical style profiles: (attack_style, defense_style, tempo, physicality)
# attack_style: 1=possessive, 2=counter-attack, 3=wing-focused, 4=direct
# defense_style: 1=high_press, 2=mid_block, 3=low_block, 4=man_mark
# tempo: 1=slow, 2=moderate, 3=fast
# physicality: 1=technical, 2=balanced, 3=physical
TACTICAL_STYLES = {
    "阿根廷": {"attack": 1, "defense": 1, "tempo": 2, "physicality": 2, "style": "控球+高位逼抢"},
    "法国": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+中场拦截"},
    "英格兰": {"attack": 3, "defense": 1, "tempo": 3, "physicality": 2, "style": "边路突破+高位逼抢"},
    "巴西": {"attack": 1, "defense": 2, "tempo": 2, "physicality": 1, "style": "技术控球+中路渗透"},
    "西班牙": {"attack": 1, "defense": 1, "tempo": 1, "physicality": 1, "style": "极致传控+高位逼抢"},
    "德国": {"attack": 4, "defense": 1, "tempo": 3, "physicality": 3, "style": "直接快速+高位逼抢"},
    "葡萄牙": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+反击"},
    "荷兰": {"attack": 4, "defense": 1, "tempo": 3, "physicality": 2, "style": "全攻全守"},
    "比利时": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+中场控制"},
    "乌拉圭": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+低位防守"},
    "克罗地亚": {"attack": 1, "defense": 2, "tempo": 2, "physicality": 2, "style": "中场控球+稳健防守"},
    "美国": {"attack": 4, "defense": 1, "tempo": 3, "physicality": 3, "style": "高位逼抢+快速转换"},
    "摩洛哥": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+坚固防线"},
    "瑞士": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡防守反击"},
    "日本": {"attack": 1, "defense": 1, "tempo": 3, "physicality": 1, "style": "快速传控+高位逼抢"},
    "墨西哥": {"attack": 1, "defense": 2, "tempo": 3, "physicality": 2, "style": "快速短传+中场拦截"},
    "塞内加尔": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+身体对抗"},
    "韩国": {"attack": 3, "defense": 1, "tempo": 3, "physicality": 2, "style": "高位逼抢+快速反击"},
    "澳大利亚": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 3, "style": "直接长传+低位防守"},
    "伊朗": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "铁桶阵+快速反击"},
    "加拿大": {"attack": 3, "defense": 1, "tempo": 3, "physicality": 2, "style": "边路+高位逼抢"},
    "突尼斯": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "沙特": {"attack": 1, "defense": 2, "tempo": 2, "physicality": 1, "style": "技术流控球"},
    "加纳": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路快攻+身体对抗"},
    "卡塔尔": {"attack": 1, "defense": 3, "tempo": 2, "physicality": 1, "style": "控球+低位防守"},
    "苏格兰": {"attack": 4, "defense": 2, "tempo": 3, "physicality": 3, "style": "直接+身体对抗"},
    "科特迪瓦": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 3, "style": "边路+身体对抗"},
    "新西兰": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 3, "style": "直接长传+低位防守"},
    "挪威": {"attack": 4, "defense": 2, "tempo": 3, "physicality": 3, "style": "直接快速+身体对抗"},
    "瑞典": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 3, "style": "直接+低位防守"},
    "捷克": {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡防守反击"},
    "奥地利": {"attack": 1, "defense": 1, "tempo": 3, "physicality": 2, "style": "高位逼抢+快速传控"},
    "阿尔及利亚": {"attack": 2, "defense": 2, "tempo": 3, "physicality": 2, "style": "快速反击"},
    "埃及": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击+低位防守"},
    "波黑": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 2, "style": "直接+低位防守"},
    "土耳其": {"attack": 3, "defense": 2, "tempo": 3, "physicality": 2, "style": "边路+快速转换"},
    "巴拿马": {"attack": 2, "defense": 3, "tempo": 1, "physicality": 2, "style": "铁桶阵+偶尔反击"},
    "哥伦比亚": {"attack": 3, "defense": 2, "tempo": 2, "physicality": 2, "style": "边路+技术流"},
    "巴拉圭": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击"},
    "南非": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "刚果(金)": {"attack": 3, "defense": 3, "tempo": 3, "physicality": 3, "style": "边路快攻+身体对抗"},
    "佛得角": {"attack": 1, "defense": 3, "tempo": 2, "physicality": 1, "style": "技术控球+低位防守"},
    "约旦": {"attack": 2, "defense": 3, "tempo": 1, "physicality": 2, "style": "铁桶阵+反击"},
    "伊拉克": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 2, "style": "防守反击"},
    "乌兹别克斯坦": {"attack": 2, "defense": 3, "tempo": 2, "physicality": 3, "style": "防守反击+身体对抗"},
    "海地": {"attack": 3, "defense": 3, "tempo": 3, "physicality": 2, "style": "边路+低位防守"},
    "库拉索": {"attack": 4, "defense": 3, "tempo": 2, "physicality": 2, "style": "直接+低位防守"},
}

# Group stage standings (as of June 22, 2026)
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
          "ga": {"比利时": 1, "伊朗": 2, "新西兰": 5, "埃及": 2},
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
# Data Classes
# ============================================================

class PredictionResult(Enum):
    HOME_WIN = "home_win"
    DRAW = "draw"
    AWAY_WIN = "away_win"

@dataclass
class AgentPrediction:
    """Single agent's prediction for a match"""
    agent_name: str
    agent_role: str
    predicted_result: str  # "home_win", "draw", "away_win"
    predicted_score: str
    confidence: float  # 0-100
    reasoning: str
    key_factors: List[str] = field(default_factory=list)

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
    upset_risk: str = "low"  # low, medium, high
    key_insights: List[str] = field(default_factory=list)

# ============================================================
# Self-Evolution Loop: Track Record + Error Log + Lessons
# ============================================================

class TrackRecord:
    """战绩账本: Records all predictions and actual results"""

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
            "date": date,
            "match": match,
            "predicted_result": prediction,
            "predicted_score": score,
            "confidence": confidence,
            "actual_result": None,
            "actual_score": None,
            "correct": None,
            "timestamp": datetime.now().isoformat()
        })
        self.save()

    def update_result(self, date: str, match: str, actual_result: str, actual_score: str):
        for record in self.records:
            if record["date"] == date and record["match"] == match:
                record["actual_result"] = actual_result
                record["actual_score"] = actual_score
                record["correct"] = (record["predicted_result"] == actual_result)
                break
        self.save()

    def get_stats(self) -> Dict:
        total = len([r for r in self.records if r["correct"] is not None])
        correct = len([r for r in self.records if r["correct"] is True])
        return {
            "total_predicted": len(self.records),
            "total_verified": total,
            "correct": correct,
            "accuracy": round(correct / total * 100, 1) if total > 0 else 0,
            "by_confidence": self._stats_by_confidence()
        }

    def _stats_by_confidence(self) -> Dict:
        """Accuracy breakdown by confidence level"""
        brackets = {"high (>60%)": [0, 0], "medium (40-60%)": [0, 0], "low (<40%)": [0, 0]}
        for r in self.records:
            if r["correct"] is None:
                continue
            conf = r["confidence"]
            if conf > 60:
                bracket = "high (>60%)"
            elif conf > 40:
                bracket = "medium (40-60%)"
            else:
                bracket = "low (<40%)"
            brackets[bracket][0] += 1
            if r["correct"]:
                brackets[bracket][1] += 1
        return {k: {"total": v[0], "correct": v[1],
                     "accuracy": round(v[1]/v[0]*100, 1) if v[0] > 0 else 0}
                for k, v in brackets.items()}


class ErrorLog:
    """错题本: Records prediction errors and extracts lessons"""

    def __init__(self):
        self.errors: List[Dict] = []
        self.lessons: List[str] = []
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
        error_entry = {
            "date": date,
            "match": match,
            "predicted_result": predicted,
            "actual_result": actual,
            "predicted_score": predicted_score,
            "actual_score": actual_score,
            "error_type": self._classify_error(predicted, actual),
            "reasoning": reasoning,
            "lesson": self._extract_lesson(predicted, actual, match),
            "timestamp": datetime.now().isoformat()
        }
        self.errors.append(error_entry)
        if error_entry["lesson"] and error_entry["lesson"] not in self.lessons:
            self.lessons.append(error_entry["lesson"])
        self.save()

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

    def _extract_lesson(self, predicted: str, actual: str, match: str) -> str:
        """Extract a lesson from the error"""
        if predicted in ("home_win", "away_win") and actual == "draw":
            return f"传统强队开局偏紧、首秀球队低位防守韧性强 — {match}预测{predicted}实际平局"
        elif predicted == "home_win" and actual == "away_win":
            return f"低估弱队反击能力 — {match}预测主胜实际客胜"
        elif predicted == "away_win" and actual == "home_win":
            return f"高估客队实力 — {match}预测客胜实际主胜"
        return ""

    def get_relevant_lessons(self, home: str, away: str, group: str) -> List[str]:
        """Get lessons relevant to upcoming match"""
        relevant = []
        for lesson in self.lessons:
            # All lessons are potentially relevant as general wisdom
            relevant.append(lesson)
        return relevant[-5:]  # Return last 5 lessons


# ============================================================
# 5 Sub-Agents (Multi-Perspective Analysis)
# ============================================================

class BaseAgent:
    """Base class for all prediction agents"""

    def __init__(self, name: str, role: str):
        self.name = name
        self.role = role

    def analyze(self, home: str, away: str, group: str,
                lessons: List[str]) -> AgentPrediction:
        raise NotImplementedError

    def _get_group_data(self, team: str, group: str) -> Dict:
        if group not in GROUP_STANDINGS:
            return {}
        standings = GROUP_STANDINGS[group]
        return {
            "played": standings["played"].get(team, 0),
            "won": standings["won"].get(team, 0),
            "drawn": standings["drawn"].get(team, 0),
            "lost": standings["lost"].get(team, 0),
            "gf": standings["gf"].get(team, 0),
            "ga": standings["ga"].get(team, 0),
            "points": standings["points"].get(team, 0),
            "gd": standings["gf"].get(team, 0) - standings["ga"].get(team, 0)
        }

    def _get_group_position(self, team: str, group: str) -> Tuple[int, int]:
        if group not in GROUP_STANDINGS:
            return (0, 0)
        standings = GROUP_STANDINGS[group]
        points = standings["points"].get(team, 0)
        team_points = [(t, standings["points"][t]) for t in standings["teams"]]
        team_points.sort(key=lambda x: (-x[1], standings["gf"][x[0]] - standings["ga"][x[0]]))
        for pos, (t, _) in enumerate(team_points, 1):
            if t == team:
                return (pos, points)
        return (0, 0)

    def _calculate_motivation(self, team: str, group: str) -> float:
        pos, points = self._get_group_position(team, group)
        played = self._get_group_data(team, group).get("played", 0)
        motivation = 0.0
        if pos > 2 and points < 4 and played >= 1:
            motivation += 0.15
        if pos <= 2 and points >= 3:
            motivation += 0.08
        if points >= 6:
            motivation -= 0.10
        if points == 0 and played >= 2:
            motivation -= 0.05
        return motivation


class DataAnalystAgent(BaseAgent):
    """数据分析师: Only looks at numbers, rankings, statistics"""

    def __init__(self):
        super().__init__("数据分析师", "数据派")

    def analyze(self, home: str, away: str, group: str, lessons: List[str]) -> AgentPrediction:
        home_rank = FIFA_RANKINGS.get(home, 50)
        away_rank = FIFA_RANKINGS.get(away, 50)
        home_strength = TEAM_STRENGTH.get(home, 70)
        away_strength = TEAM_STRENGTH.get(away, 70)

        home_data = self._get_group_data(home, group)
        away_data = self._get_group_data(away, group)

        home_gd = home_data.get("gd", 0)
        away_gd = away_data.get("gd", 0)
        home_gf = home_data.get("gf", 0)
        away_gf = away_data.get("gf", 0)

        # Pure data-driven score
        home_score = (
            home_strength * 0.35 +
            (100 - home_rank) * 0.25 +
            (home_gd + 5) * 3 * 0.20 +
            home_gf * 2 * 0.20
        )
        away_score = (
            away_strength * 0.35 +
            (100 - away_rank) * 0.25 +
            (away_gd + 5) * 3 * 0.20 +
            away_gf * 2 * 0.20
        )

        total = home_score + away_score
        home_prob = home_score / total
        away_prob = away_score / total

        # Apply lessons: if past errors show draw underestimation, adjust
        draw_boost = 0.0
        for lesson in lessons:
            if "低估平局" in lesson or "防守韧性" in lesson:
                draw_boost += 0.03

        draw_prob = (1.0 - abs(home_prob - away_prob) * 0.4) + draw_boost
        total_prob = home_prob + away_prob + draw_prob
        home_prob /= total_prob
        away_prob /= total_prob
        draw_prob /= total_prob

        probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        # Predict score
        home_goals = max(0, round(home_strength / 100 * 2.2 * random.uniform(0.8, 1.2)))
        away_goals = max(0, round(away_strength / 100 * 2.2 * random.uniform(0.8, 1.2)))
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw":
            home_goals = away_goals = min(home_goals, away_goals)

        factors = [
            f"FIFA排名: {home}#{home_rank} vs {away}#{away_rank}",
            f"实力评分: {home}{home_strength} vs {away}{away_strength}",
            f"小组净胜球: {home}{home_gd:+d} vs {away}{away_gd:+d}",
            f"小组进球: {home}{home_gf} vs {away}{away_gf}"
        ]

        reasoning = f"纯数据角度：{home}排名{'高于' if home_rank < away_rank else '低于'}{away}，"
        reasoning += f"实力评分差{abs(home_strength - away_strength)}分。"
        if home_gd > away_gd:
            reasoning += f"{home}净胜球优势明显({home_gd:+d} vs {away_gd:+d})。"
        elif away_gd > home_gd:
            reasoning += f"{away}净胜球占优({away_gd:+d} vs {home_gd:+d})。"
        else:
            reasoning += "双方净胜球接近。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result,
            predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1),
            reasoning=reasoning,
            key_factors=factors
        )


class TacticsAnalystAgent(BaseAgent):
    """战术分析师: Focuses on tactical matchups, formations, playing styles"""

    def __init__(self):
        super().__init__("战术分析师", "战术派")

    def analyze(self, home: str, away: str, group: str, lessons: List[str]) -> AgentPrediction:
        home_tactics = TACTICAL_STYLES.get(home, {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡"})
        away_tactics = TACTICAL_STYLES.get(away, {"attack": 2, "defense": 2, "tempo": 2, "physicality": 2, "style": "均衡"})

        home_strength = TEAM_STRENGTH.get(home, 70)
        away_strength = TEAM_STRENGTH.get(away, 70)

        # Tactical matchup analysis
        home_advantage = 0.0
        away_advantage = 0.0

        # High press vs low block: high press teams struggle against deep defenses
        if home_tactics["defense"] == 1 and away_tactics["defense"] == 3:
            away_advantage += 0.08  # Low block counters high press
        if away_tactics["defense"] == 1 and home_tactics["defense"] == 3:
            home_advantage += 0.08

        # Counter-attack vs possession: counter beats possession
        if home_tactics["attack"] == 2 and away_tactics["attack"] == 1:
            home_advantage += 0.06
        if away_tactics["attack"] == 2 and home_tactics["attack"] == 1:
            away_advantage += 0.06

        # Wing vs narrow: wing play stretches narrow defenses
        if home_tactics["attack"] == 3 and away_tactics["defense"] in (1, 2):
            home_advantage += 0.04
        if away_tactics["attack"] == 3 and home_tactics["defense"] in (1, 2):
            away_advantage += 0.04

        # Physicality advantage
        if home_tactics["physicality"] > away_tactics["physicality"]:
            home_advantage += 0.03
        elif away_tactics["physicality"] > home_tactics["physicality"]:
            away_advantage += 0.03

        # Tempo: faster tempo favors the stronger team
        if home_strength > away_strength and home_tactics["tempo"] >= away_tactics["tempo"]:
            home_advantage += 0.04
        elif away_strength > home_strength and away_tactics["tempo"] >= home_tactics["tempo"]:
            away_advantage += 0.04

        home_score = home_strength + home_advantage * 100
        away_score = away_strength + away_advantage * 100

        total = home_score + away_score
        home_prob = home_score / total
        away_prob = away_score / total

        # Tactical mismatches often lead to draws
        draw_prob = 1.0 - abs(home_prob - away_prob) * 0.45
        total_prob = home_prob + away_prob + draw_prob
        home_prob /= total_prob
        away_prob /= total_prob
        draw_prob /= total_prob

        probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        home_goals = max(0, round((home_strength / 100) * 2.0 * random.uniform(0.8, 1.2)))
        away_goals = max(0, round((away_strength / 100) * 2.0 * random.uniform(0.8, 1.2)))
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw":
            home_goals = away_goals = min(home_goals, away_goals)

        factors = [
            f"{home}战术: {home_tactics['style']}",
            f"{away}战术: {away_tactics['style']}",
            f"战术克制: {'互不相克' if abs(home_advantage - away_advantage) < 0.02 else ('主队占优' if home_advantage > away_advantage else '客队占优')}",
            f"身体对抗: {'主队占优' if home_tactics['physicality'] > away_tactics['physicality'] else '客队占优' if away_tactics['physicality'] > home_tactics['physicality'] else '势均力敌'}",
        ]

        reasoning = f"战术角度：{home}采用{home_tactics['style']}，{away}采用{away_tactics['style']}。"
        if home_advantage > away_advantage + 0.02:
            reasoning += f"{home}的战术风格对{away}形成克制。"
        elif away_advantage > home_advantage + 0.02:
            reasoning += f"{away}的战术风格对{home}形成克制。"
        else:
            reasoning += "双方战术风格互不克制，比赛可能较为胶着。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result,
            predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1),
            reasoning=reasoning,
            key_factors=factors
        )


class FormAnalystAgent(BaseAgent):
    """状态分析师: Focuses on recent form, momentum, group situation"""

    def __init__(self):
        super().__init__("状态分析师", "状态派")

    def analyze(self, home: str, away: str, group: str, lessons: List[str]) -> AgentPrediction:
        home_data = self._get_group_data(home, group)
        away_data = self._get_group_data(away, group)

        home_pos, home_pts = self._get_group_position(home, group)
        away_pos, away_pts = self._get_group_position(away, group)

        home_motivation = self._calculate_motivation(home, group)
        away_motivation = self._calculate_motivation(away, group)

        home_strength = TEAM_STRENGTH.get(home, 70)
        away_strength = TEAM_STRENGTH.get(away, 70)

        # Form score: points + goal difference + momentum
        home_form_score = (
            home_pts * 10 +
            home_data.get("gd", 0) * 3 +
            home_data.get("gf", 0) * 2 +
            home_motivation * 100
        )
        away_form_score = (
            away_pts * 10 +
            away_data.get("gd", 0) * 3 +
            away_data.get("gf", 0) * 2 +
            away_motivation * 100
        )

        # Blend with base strength
        home_total = home_strength * 0.5 + home_form_score * 0.5
        away_total = away_strength * 0.5 + away_form_score * 0.5

        total = home_total + away_total
        home_prob = home_total / total
        away_prob = away_total / total

        draw_prob = 1.0 - abs(home_prob - away_prob) * 0.35
        total_prob = home_prob + away_prob + draw_prob
        home_prob /= total_prob
        away_prob /= total_prob
        draw_prob /= total_prob

        probs = {"home_win": home_prob, "draw": draw_prob, "away_win": away_prob}
        result = max(probs, key=probs.get)
        confidence = max(probs.values()) * 100

        home_goals = max(0, round((home_total / 100) * 2.0 * random.uniform(0.8, 1.2)))
        away_goals = max(0, round((away_total / 100) * 2.0 * random.uniform(0.8, 1.2)))
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw":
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
            predicted_result=result,
            predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1),
            reasoning=reasoning,
            key_factors=factors
        )


class RiskOfficerAgent(BaseAgent):
    """风险官: Specifically challenges consensus, looks for upset potential"""

    def __init__(self):
        super().__init__("风险官", "风险派")

    def analyze(self, home: str, away: str, group: str, lessons: List[str]) -> AgentPrediction:
        home_strength = TEAM_STRENGTH.get(home, 70)
        away_strength = TEAM_STRENGTH.get(away, 70)

        home_rank = FIFA_RANKINGS.get(home, 50)
        away_rank = FIFA_RANKINGS.get(away, 50)

        home_data = self._get_group_data(home, group)
        away_data = self._get_group_data(away, group)

        home_tactics = TACTICAL_STYLES.get(home, {"defense": 2, "style": "均衡"})
        away_tactics = TACTICAL_STYLES.get(away, {"defense": 2, "style": "均衡"})

        # Risk officer deliberately looks for upset scenarios
        strength_diff = abs(home_strength - away_strength)
        rank_diff = abs(home_rank - away_rank)

        # Identify the "favorite" and "underdog"
        if home_strength > away_strength:
            favorite, underdog = home, away
            fav_strength, und_strength = home_strength, away_strength
            fav_data, und_data = home_data, away_data
            fav_is_home = True
        else:
            favorite, underdog = away, home
            fav_strength, und_strength = away_strength, home_strength
            fav_data, und_data = away_data, home_data
            fav_is_home = False

        upset_probability = 0.0
        risk_factors = []

        # Factor 1: Low-block defense from underdog
        if underdog == away and away_tactics.get("defense") == 3:
            upset_probability += 0.10
            risk_factors.append(f"{underdog}采用低位防守，可能铁桶阵")
        elif underdog == home and home_tactics.get("defense") == 3:
            upset_probability += 0.10
            risk_factors.append(f"{underdog}采用低位防守，可能铁桶阵")

        # Factor 2: Counter-attack threat
        und_tactics = TACTICAL_STYLES.get(underdog, {})
        if und_tactics.get("attack") == 2:
            upset_probability += 0.08
            risk_factors.append(f"{underdog}擅长防守反击")

        # Factor 3: Favorite already qualified (might rotate)
        if fav_data.get("points", 0) >= 6:
            upset_probability += 0.12
            risk_factors.append(f"{favorite}已出线，可能轮换阵容")

        # Factor 4: Underdog fighting for survival
        und_pos, und_pts = self._get_group_position(underdog, group)
        if und_pts < 3 and und_pos > 2:
            upset_probability += 0.08
            risk_factors.append(f"{underdog}背水一战，战意极强")

        # Factor 5: Past lessons about draw underestimation
        for lesson in lessons:
            if "低估平局" in lesson or "防守韧性" in lesson:
                upset_probability += 0.05
                risk_factors.append("历史教训: 强队开局偏紧，弱队防守韧性强")
                break

        # Factor 6: Close strength gap
        if strength_diff < 10:
            upset_probability += 0.06
            risk_factors.append(f"实力差距不大(仅{strength_diff}分)")

        # Factor 7: Group G-style deadlock (all teams on same points)
        if group in GROUP_STANDINGS:
            all_points = set(GROUP_STANDINGS[group]["points"].values())
            if len(all_points) == 1:
                upset_probability += 0.05
                risk_factors.append(f"{group}组积分胶着，任何结果都有可能")

        # Calculate probabilities with upset bias
        fav_prob = max(0.25, 0.55 - upset_probability)
        und_prob = min(0.40, 0.20 + upset_probability * 0.6)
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

        # Risk officer tends to predict more draws and upsets
        if upset_probability > 0.20 and draw_prob > 0.25:
            result = "draw"
            confidence = draw_prob * 100

        home_goals = max(0, round(home_strength / 100 * 1.8 * random.uniform(0.7, 1.1)))
        away_goals = max(0, round(away_strength / 100 * 1.8 * random.uniform(0.7, 1.1)))
        if result == "home_win" and home_goals <= away_goals:
            home_goals = away_goals + 1
        elif result == "away_win" and away_goals <= home_goals:
            away_goals = home_goals + 1
        elif result == "draw":
            home_goals = away_goals = min(home_goals, away_goals)

        if not risk_factors:
            risk_factors.append("无明显爆冷风险因素")

        reasoning = f"风险角度：{favorite}是热门但"
        if upset_probability > 0.25:
            reasoning += f"爆冷风险较高({upset_probability*100:.0f}%)。"
        elif upset_probability > 0.15:
            reasoning += f"存在一定爆冷可能({upset_probability*100:.0f}%)。"
        else:
            reasoning += f"爆冷风险较低({upset_probability*100:.0f}%)。"
        reasoning += " ".join(risk_factors[:2]) + "。"

        return AgentPrediction(
            agent_name=self.name, agent_role=self.role,
            predicted_result=result,
            predicted_score=f"{home_goals}-{away_goals}",
            confidence=round(confidence, 1),
            reasoning=reasoning,
            key_factors=risk_factors
        )


class SynthesisAgent(BaseAgent):
    """综合分析师: Combines all perspectives, weighs agreements and disagreements"""

    def __init__(self):
        super().__init__("综合分析师", "综合派")

    def synthesize(self, predictions: List[AgentPrediction],
                   home: str, away: str) -> Tuple[str, str, float, str, str, List[str]]:
        """Synthesize all agent predictions into a consensus"""
        result_votes = {"home_win": 0, "draw": 0, "away_win": 0}
        result_weights = {"home_win": 0.0, "draw": 0.0, "away_win": 0.0}

        for pred in predictions:
            result_votes[pred.predicted_result] += 1
            result_weights[pred.predicted_result] += pred.confidence

        # Weighted consensus
        total_weight = sum(result_weights.values())
        consensus_probs = {k: v / total_weight for k, v in result_weights.items()}
        consensus_result = max(consensus_probs, key=consensus_probs.get)
        consensus_confidence = consensus_probs[consensus_result] * 100

        # Check for disagreement
        max_votes = max(result_votes.values())
        agreement_level = max_votes / len(predictions)

        # Score consensus (most common predicted score)
        score_votes = {}
        for pred in predictions:
            score_votes[pred.predicted_score] = score_votes.get(pred.predicted_score, 0) + 1
        consensus_score = max(score_votes, key=score_votes.get)

        # Debate summary
        if agreement_level >= 0.8:
            debate = f"五位分析师高度一致看好{consensus_result}，共识度极高。"
        elif agreement_level >= 0.6:
            debate = f"多数分析师看好{consensus_result}，但存在分歧。"
        elif agreement_level >= 0.4:
            debate = f"分析师意见分化，{consensus_result}仅略占优势，需谨慎。"
        else:
            debate = f"分析师严重分歧，比赛结果高度不确定。"

        # Upset risk assessment
        risk_pred = next((p for p in predictions if p.agent_role == "风险派"), None)
        if risk_pred and risk_pred.predicted_result != consensus_result:
            upset_risk = "high" if risk_pred.confidence > 40 else "medium"
        else:
            upset_risk = "low"

        # Key insights
        insights = []
        for pred in predictions:
            for factor in pred.key_factors[:1]:
                insights.append(f"[{pred.agent_name}] {factor}")

        return consensus_result, consensus_score, consensus_confidence, debate, upset_risk, insights


# ============================================================
# Multi-Agent Prediction Engine
# ============================================================

class MultiAgentPredictor:
    """Orchestrates the 5 sub-agents for each match prediction"""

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

    def predict_match(self, home: str, away: str, group: str,
                      time: str, venue: str, date: str) -> MatchPrediction:
        """Run all agents and synthesize"""
        # Get lessons from error log
        lessons = self.error_log.get_relevant_lessons(home, away, group)

        # Run all agents independently
        predictions = []
        for agent in self.agents:
            pred = agent.analyze(home, away, group, lessons)
            predictions.append(pred)

        # Synthesize
        consensus_result, consensus_score, consensus_confidence, debate, upset_risk, insights = \
            self.synthesizer.synthesize(predictions, home, away)

        # Add synthesizer's own prediction
        synth_pred = AgentPrediction(
            agent_name="综合分析师", agent_role="综合派",
            predicted_result=consensus_result,
            predicted_score=consensus_score,
            confidence=round(consensus_confidence, 1),
            reasoning=debate,
            key_factors=insights
        )
        predictions.append(synth_pred)

        # Record to track record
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
        """Verify predictions against actual results and update error log"""
        for result in results:
            match = result["match"]
            actual_result = result["result"]
            actual_score = result["score"]

            self.track_record.update_result(date, match, actual_result, actual_score)

            # Find the prediction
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
    """Generate enhanced multi-agent prediction report"""
    date_obj = datetime.strptime(date_str, "%Y-%m-%d")
    weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][date_obj.weekday()]

    matches = MATCH_SCHEDULE.get(date_str, [])
    if not matches:
        return f"# 2026世界杯多Agent预测报告\n\n**日期**: {date_str} ({weekday})\n\n今日无比赛。\n"

    # Get track record stats
    stats = predictor.track_record.get_stats()
    lessons = predictor.error_log.lessons

    report = f"""# 2026 FIFA世界杯多Agent预测报告 (v2.0)

**报告日期**: {date_str} ({weekday})  
**生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}  
**系统版本**: Multi-Agent Harness v2.0  
**架构**: 5 Agent并行分析 → 综合共识 → 自我进化闭环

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
            report += f"{i}. {lesson}\n"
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

        # Key insights
        if prediction.key_insights:
            report += "**核心洞察**:\n"
            for insight in prediction.key_insights:
                report += f"- {insight}\n"
            report += "\n"

        report += "---\n\n"

    # Group standings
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

    # Methodology
    report += """## 多Agent架构说明

本系统采用5个独立子Agent并行分析，每个Agent拥有不同视角：

| Agent | 角色 | 关注点 |
|-------|------|--------|
| 数据分析师 | 数据派 | FIFA排名、实力评分、进球数据、净胜球 |
| 战术分析师 | 战术派 | 阵型风格、战术克制、身体对抗、比赛节奏 |
| 状态分析师 | 状态派 | 小组排名、近期状态、出线形势、战意评估 |
| 风险官 | 风险派 | 爆冷可能、弱队韧性、强队轮换、平局风险 |
| 综合分析师 | 综合派 | 加权共识、分歧检测、信心校准 |

### 自我进化闭环

1. **战绩账本**: 记录每场预测和实际结果
2. **错题本**: 分析失误原因，提取教训
3. **反馈机制**: 历史教训自动注入次日分析
4. **闭环流程**: 预测 → 验证 → 复盘 → 学习 → 改进

> **免责声明**: 本预测仅供参考，足球比赛结果受多种不可预测因素影响，请理性看待。

---

*报告由多Agent预测系统 v2.0 自动生成*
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
    print("  2026 FIFA世界杯多Agent预测系统 v2.0")
    print("  Multi-Agent Harness with Self-Evolution Loop")
    print("=" * 60)

    predictor = MultiAgentPredictor()

    # Show current stats
    stats = predictor.track_record.get_stats()
    print(f"\n系统战绩: {stats['correct']}/{stats['total_verified']} 命中 ({stats['accuracy']}%)")
    if predictor.error_log.lessons:
        print(f"已积累教训: {len(predictor.error_log.lessons)} 条")

    # Generate reports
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
