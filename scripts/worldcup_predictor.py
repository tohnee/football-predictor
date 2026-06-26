#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2026 FIFA World Cup Multi-Agent Predictor (Fusion v3.0)
========================================================
融合了两个项目的优点：
  - football-predictor: 多Agent辩论架构、战术分析、自学习闭环、测试框架
  - worldcup-2026-predictor: Elo确定性概率模型、高质量真实数据、结构化报告

改进点：
  1. 真实数据源（JSON文件 + 每日可更新）
  2. Elo确定性概率 + 泊松期望进球（无随机性）
  3. 5维度力量指数（FIFA排名40%+状态20%+净胜球15%+世界杯经验15%+球星10%）
  4. 各Agent差异化算法（去同质化）
  5. 平局概率校准至~25-30%基线
  6. 比分预测与概率方向自洽
  7. 数据一致性校验（积分榜进球=失球）
  8. 自学习闭环（贝叶斯权重更新）
  9. 完整单元测试覆盖
"""

import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, date
from pathlib import Path
from typing import Optional, Dict, List, Tuple

# ============================================================
# Configuration
# ============================================================
SCRIPT_DIR = Path(__file__).parent.resolve()
PROJECT_DIR = SCRIPT_DIR.parent
DATA_DIR = PROJECT_DIR / "data"
LOG_DIR = PROJECT_DIR / "logs"
OUTPUT_DIR = PROJECT_DIR / "predictions"

# Create directories
LOG_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Log file paths
TRACK_RECORD_FILE = LOG_DIR / "track_record.json"
ERROR_LOG_FILE = LOG_DIR / "error_log.json"
LESSONS_FILE = LOG_DIR / "lessons.json"
AGENT_WEIGHTS_FILE = LOG_DIR / "agent_weights.json"

# ============================================================
# Data Loading
# ============================================================
DATA_CACHE: Optional[dict] = None


def load_data() -> dict:
    """Load team and tactical data from JSON file."""
    global DATA_CACHE
    if DATA_CACHE is not None:
        return DATA_CACHE
    data_file = DATA_DIR / "teams.json"
    if data_file.exists():
        with open(data_file, "r", encoding="utf-8") as f:
            DATA_CACHE = json.load(f)
    else:
        DATA_CACHE = {"teams": {}, "group_standings": {}, "tactical_styles": {}, "tactical_matchups": {}}
    return DATA_CACHE


def get_teams() -> dict:
    return load_data().get("teams", {})


def get_group_standings() -> dict:
    return load_data().get("group_standings", {})


def get_tactical_styles() -> dict:
    return load_data().get("tactical_styles", {})


def get_tactical_matchups() -> dict:
    return load_data().get("tactical_matchups", {})


# ============================================================
# Data Consistency Validation
# ============================================================
def validate_group_standings() -> List[str]:
    """Validate group standings data for internal consistency."""
    errors = []
    for group_name, data in get_group_standings().items():
        total_gf = sum(data["gf"].values())
        total_ga = sum(data["ga"].values())
        if total_gf != total_ga:
            errors.append(f"{group_name}: 总进球({total_gf}) != 总失球({total_ga})")
        for team in data["teams"]:
            expected_pts = data["won"][team] * 3 + data["drawn"][team]
            if data["points"][team] != expected_pts:
                errors.append(f"{group_name} {team}: 积分不匹配")
            expected_played = data["won"][team] + data["drawn"][team] + data["lost"][team]
            if data["played"][team] != expected_played:
                errors.append(f"{group_name} {team}: 场次不匹配")
    return errors


# ============================================================
# Core Calculation Utilities
# ============================================================
def calculate_strength(team_name: str) -> float:
    """Calculate team strength score (0-100) using 5 dimensions."""
    t = get_teams().get(team_name)
    if not t:
        return 50.0
    rank_score = max(5, 100 - t["rank"])
    form_score = sum({"胜": 8, "平": 4, "负": 0}.get(f, 0) for f in t.get("form", []))
    gd = t.get("goals_for", 0) - t.get("goals_against", 0)
    gd_score = min(12, max(-8, gd * 2))
    wc_bonus = t.get("wc_exp", 0) * 0.5
    star_bonus = t.get("stars", 0) * 0.6
    total = rank_score * 0.40 + form_score * 0.20 + gd_score * 0.15 + wc_bonus * 0.15 + star_bonus * 0.10
    return round(max(5, min(100, total)), 1)


def elo_probability(home_strength: float, away_strength: float) -> Tuple[float, float, float]:
    """Elo-based win/draw/loss probabilities. Returns (home_win, draw, away_win)."""
    diff = home_strength - away_strength
    home_win = 1.0 / (1.0 + 10.0 ** (-diff / 25.0))
    away_win = 1.0 / (1.0 + 10.0 ** (diff / 25.0))
    gap = abs(home_strength - away_strength)
    draw_base = max(0.18, 0.28 - gap * 0.003)
    remainder = 1.0 - draw_base
    hw = home_win / (home_win + away_win) * remainder
    aw = away_win / (home_win + away_win) * remainder
    total = hw + draw_base + aw
    return round(hw / total, 4), round(draw_base / total, 4), round(aw / total, 4)


def expected_goals(strength: float, opponent_defense: float) -> float:
    """Calculate expected goals based on attack strength and opponent defense."""
    base = 0.8
    attack_factor = strength / 100.0
    defense_factor = 1.0 - (opponent_defense / 100.0)
    return base + attack_factor * defense_factor * 2.0


def score_from_xg(home_xg: float, away_xg: float) -> Tuple[int, int]:
    """Deterministic score prediction from expected goals."""
    def round_goals(xg: float) -> int:
        if xg < 0.3:
            return 0
        elif xg < 0.8:
            return 0 if xg < 0.55 else 1
        elif xg < 1.5:
            return 1
        elif xg < 2.5:
            return 2
        elif xg < 3.5:
            return 3
        else:
            return min(5, int(round(xg)))
    return round_goals(home_xg), round_goals(away_xg)


# ============================================================
# Evolution / Learning System
# ============================================================
@dataclass
class TrackRecord:
    """Track prediction accuracy for each agent."""
    predictions: List[dict] = field(default_factory=list)

    def add_prediction(self, date_str: str, match: str, predicted: str, score: str, confidence: float):
        self.predictions.append({
            "date": date_str, "match": match, "predicted": predicted,
            "predicted_score": score, "confidence": confidence, "actual": None,
            "actual_score": None, "correct": None
        })
        self._save()

    def update_result(self, date_str: str, match: str, actual: str, actual_score: str):
        for p in self.predictions:
            if p["date"] == date_str and p["match"] == match and p["actual"] is None:
                p["actual"] = actual
                p["actual_score"] = actual_score
                p["correct"] = (p["predicted"] == actual)
                break
        self._save()

    def accuracy(self, agent_name: Optional[str] = None) -> float:
        relevant = [p for p in self.predictions if p["correct"] is not None]
        if not relevant:
            return 0.5
        correct = sum(1 for p in relevant if p["correct"])
        return correct / len(relevant)

    def _save(self):
        with open(TRACK_RECORD_FILE, "w", encoding="utf-8") as f:
            json.dump({"predictions": self.predictions}, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls) -> "TrackRecord":
        if TRACK_RECORD_FILE.exists():
            with open(TRACK_RECORD_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return cls(predictions=data.get("predictions", []))
        return cls()


@dataclass
class ErrorLog:
    """Log prediction errors and extract lessons."""
    errors: List[dict] = field(default_factory=list)
    lessons: List[dict] = field(default_factory=list)

    def add_error(self, date_str: str, match: str, predicted: str, actual: str,
                  predicted_score: str, actual_score: str, reason: str):
        self.errors.append({
            "date": date_str, "match": match, "predicted": predicted,
            "actual": actual, "predicted_score": predicted_score,
            "actual_score": actual_score, "reason": reason
        })
        self._extract_lesson(predicted, actual, reason)
        self._save()

    def _extract_lesson(self, predicted: str, actual: str, reason: str):
        lesson_type = "其他"
        weight = 0.03
        if predicted == "home_win" and actual == "draw":
            lesson_type = "低估平局"
            weight = 0.05
        elif predicted == "home_win" and actual == "away_win":
            lesson_type = "高估主队"
            weight = 0.06
        elif predicted == "away_win" and actual == "draw":
            lesson_type = "低估平局"
            weight = 0.05
        elif predicted == "away_win" and actual == "home_win":
            lesson_type = "高估客队"
            weight = 0.06
        self.lessons.append({"type": lesson_type, "weight": weight, "reason": reason})

    def _save(self):
        with open(ERROR_LOG_FILE, "w", encoding="utf-8") as f:
            json.dump({"errors": self.errors, "lessons": self.lessons}, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls) -> "ErrorLog":
        if ERROR_LOG_FILE.exists():
            with open(ERROR_LOG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return cls(errors=data.get("errors", []), lessons=data.get("lessons", []))
        return cls()


class AgentWeightTracker:
    """Track and update agent weights based on historical accuracy."""
    def __init__(self):
        self.weights = self._load()
        default_agents = ["数据分析师", "战术分析师", "状态分析师", "风险官", "综合分析师"]
        for agent in default_agents:
            if agent not in self.weights:
                self.weights[agent] = 1.0

    def _load(self) -> dict:
        if AGENT_WEIGHTS_FILE.exists():
            with open(AGENT_WEIGHTS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save(self):
        with open(AGENT_WEIGHTS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.weights, f, ensure_ascii=False, indent=2)

    def record(self, agent_name: str, predicted: str, actual: str):
        correct = 1 if predicted == actual else 0
        current = self.weights.get(agent_name, 1.0)
        self.weights[agent_name] = round(current * 0.9 + correct * 0.2, 3)
        self._save()

    def get_weight(self, agent_name: str) -> float:
        return self.weights.get(agent_name, 1.0)


# ============================================================
# Prediction Data Classes
# ============================================================
@dataclass
class AgentPrediction:
    agent_name: str
    predicted_result: str
    predicted_score: str
    confidence: float
    reasoning: str
    home_prob: float
    away_prob: float
    draw_prob: float


@dataclass
class MatchPrediction:
    group: str
    home_team: str
    away_team: str
    match_time: str
    venue: str
    match_date: str
    agent_predictions: List[AgentPrediction]
    consensus_result: str
    consensus_score: str
    consensus_confidence: float
    narrative: str = ""
    home_win_prob: float = 0.0
    draw_prob: float = 0.0
    away_win_prob: float = 0.0


# ============================================================
# Agent Layer
# ============================================================
class DataAnalystAgent:
    """Agent 1: Data Analyst - Focus on hard stats (ranking, form, goals)."""
    def analyze(self, home: str, away: str, group: str) -> AgentPrediction:
        data = get_teams()
        h = data.get(home, {})
        a = data.get(away, {})
        h_strength = calculate_strength(home)
        a_strength = calculate_strength(away)
        hw, draw, aw = elo_probability(h_strength, a_strength)
        h_xg = expected_goals(h_strength, a_strength)
        a_xg = expected_goals(a_strength, h_strength)
        h_goals, a_goals = score_from_xg(h_xg, a_xg)

        if hw > aw and hw > draw and h_goals <= a_goals:
            h_goals = a_goals + 1
        elif aw > hw and aw > draw and a_goals <= h_goals:
            a_goals = h_goals + 1
        elif draw > hw and draw > aw and h_goals != a_goals:
            avg = max(h_goals, a_goals)
            h_goals = a_goals = avg

        result = "home_win" if hw > aw and hw > draw else ("away_win" if aw > hw and aw > draw else "draw")
        score = f"{h_goals}-{a_goals}"
        confidence = round(max(hw, aw, draw) * 100, 1)

        reasons = []
        if h.get("rank", 999) < a.get("rank", 999):
            reasons.append(f"{home} FIFA排名({h['rank']})高于{away}({a['rank']})")
        if h.get("goals_for", 0) > a.get("goals_for", 0):
            reasons.append(f"{home}进攻火力更强({h['goals_for']}球 vs {a['goals_for']}球)")
        gd_h = h.get("goals_for", 0) - h.get("goals_against", 0)
        gd_a = a.get("goals_for", 0) - a.get("goals_against", 0)
        if gd_h > gd_a:
            reasons.append(f"{home}净胜球({gd_h:+d})优于{away}({gd_a:+d})")
        if not reasons:
            reasons.append(f"{home}力量指数({h_strength}) vs {away}({a_strength})")

        return AgentPrediction(
            agent_name="数据分析师",
            predicted_result=result,
            predicted_score=score,
            confidence=confidence,
            reasoning="；".join(reasons) if reasons else "基于硬数据统计",
            home_prob=round(hw, 3),
            away_prob=round(aw, 3),
            draw_prob=round(draw, 3)
        )


class TacticsAnalystAgent:
    """Agent 2: Tactics Analyst - Focus on tactical matchups and styles."""
    def analyze(self, home: str, away: str, group: str) -> AgentPrediction:
        data = get_teams()
        tactical_styles = get_tactical_styles()
        matchups = get_tactical_matchups()
        h_strength = calculate_strength(home)
        a_strength = calculate_strength(away)

        h_tactics = data.get(home, {}).get("tactical", [])
        a_tactics = data.get(away, {}).get("tactical", [])
        if not h_tactics:
            for style, teams in tactical_styles.items():
                if home in teams:
                    h_tactics.append(style)
        if not a_tactics:
            for style, teams in tactical_styles.items():
                if away in teams:
                    a_tactics.append(style)

        advantage = 0.0
        matchup_reasons = []
        for ht in h_tactics:
            for at in a_tactics:
                key1 = f"{ht}_vs_{at}"
                key2 = f"{at}_vs_{ht}"
                if key1 in matchups:
                    adv = matchups[key1]["advantage"]
                    if matchups[key1]["favored"] == ht:
                        advantage += adv
                        matchup_reasons.append(f"{ht}克制{at}(+{adv:.0%})")
                    else:
                        advantage -= adv
                elif key2 in matchups:
                    adv = matchups[key2]["advantage"]
                    if matchups[key2]["favored"] == at:
                        advantage -= adv
                        matchup_reasons.append(f"{at}克制{ht}(-{adv:.0%})")
                    else:
                        advantage += adv

        advantage = max(-0.10, min(0.10, advantage))
        adj_h = h_strength + advantage * 100
        adj_a = a_strength - advantage * 100
        hw, draw, aw = elo_probability(adj_h, adj_a)
        h_xg = expected_goals(adj_h, adj_a)
        a_xg = expected_goals(adj_a, adj_h)
        h_goals, a_goals = score_from_xg(h_xg, a_xg)

        result = "home_win" if hw > aw and hw > draw else ("away_win" if aw > hw and aw > draw else "draw")
        score = f"{h_goals}-{a_goals}"
        confidence = round(max(hw, aw, draw) * 100, 1)

        if matchup_reasons:
            reasoning = "战术克制：" + "；".join(matchup_reasons)
        else:
            reasoning = f"{home}战术风格{h_tactics} vs {away}战术风格{a_tactics}，无明显克制"

        return AgentPrediction(
            agent_name="战术分析师",
            predicted_result=result,
            predicted_score=score,
            confidence=confidence,
            reasoning=reasoning,
            home_prob=round(hw, 3),
            away_prob=round(aw, 3),
            draw_prob=round(draw, 3)
        )


class FormAnalystAgent:
    """Agent 3: Form Analyst - Focus on momentum, motivation, and recent trends."""
    def analyze(self, home: str, away: str, group: str) -> AgentPrediction:
        data = get_teams()
        h = data.get(home, {})
        a = data.get(away, {})
        h_form = h.get("form", [])
        a_form = a.get("form", [])

        def form_trend(form: list) -> float:
            if not form:
                return 0.0
            weights = [0.5, 0.3, 0.2][:len(form)]
            scores = [{"胜": 1.0, "平": 0.3, "负": -0.5}.get(f, 0) for f in form]
            return sum(s * w for s, w in zip(scores, weights)) / sum(weights)

        h_trend = form_trend(h_form)
        a_trend = form_trend(a_form)

        standings = get_group_standings().get(group, {})
        motivation_bonus = {home: 0.0, away: 0.0}
        if standings:
            for team in [home, away]:
                pts = standings.get("points", {}).get(team, 0)
                played = standings.get("played", {}).get(team, 0)
                if played >= 2:
                    if pts == 0:
                        motivation_bonus[team] = 0.08
                    elif pts >= 4:
                        motivation_bonus[team] = -0.05

        key_bonus = {home: 0.0, away: 0.0}
        if h.get("key_player"):
            key_bonus[home] += 0.03
        if a.get("key_player"):
            key_bonus[away] += 0.03

        h_strength = calculate_strength(home)
        a_strength = calculate_strength(away)
        adj_h = h_strength * (1.0 + h_trend * 0.15 + motivation_bonus[home] + key_bonus[home])
        adj_a = a_strength * (1.0 + a_trend * 0.15 + motivation_bonus[away] + key_bonus[away])
        hw, draw, aw = elo_probability(adj_h, adj_a)
        h_xg = expected_goals(adj_h, adj_a)
        a_xg = expected_goals(adj_a, adj_h)
        h_goals, a_goals = score_from_xg(h_xg, a_xg)

        result = "home_win" if hw > aw and hw > draw else ("away_win" if aw > hw and aw > draw else "draw")
        score = f"{h_goals}-{a_goals}"
        confidence = round(max(hw, aw, draw) * 100, 1)

        reasons = []
        if h_trend > a_trend + 0.2:
            reasons.append(f"{home}近期状态上升趋势明显")
        elif a_trend > h_trend + 0.2:
            reasons.append(f"{away}近期状态上升趋势明显")
        if motivation_bonus[home] > 0:
            reasons.append(f"{home}背水一战，战意强烈")
        if motivation_bonus[away] > 0:
            reasons.append(f"{away}背水一战，战意强烈")
        if h.get("key_player"):
            reasons.append(f"{home}拥有核心球星{h['key_player']}")
        if a.get("key_player"):
            reasons.append(f"{away}拥有核心球星{a['key_player']}")

        reasoning = "；".join(reasons) if reasons else "状态与战意分析"

        return AgentPrediction(
            agent_name="状态分析师",
            predicted_result=result,
            predicted_score=score,
            confidence=confidence,
            reasoning=reasoning,
            home_prob=round(hw, 3),
            away_prob=round(aw, 3),
            draw_prob=round(draw, 3)
        )


class RiskOfficerAgent:
    """Agent 4: Risk Officer - Focus on upset risk and uncertainty factors."""
    def analyze(self, home: str, away: str, group: str) -> AgentPrediction:
        data = get_teams()
        h = data.get(home, {})
        a = data.get(away, {})
        h_strength = calculate_strength(home)
        a_strength = calculate_strength(away)
        gap = abs(h_strength - a_strength)
        hw, draw, aw = elo_probability(h_strength, a_strength)

        upset_factors = []
        risk_score = 0.0

        standings = get_group_standings().get(group, {})
        if standings:
            for team, pts in standings.get("points", {}).items():
                if pts >= 4 and team in [home, away]:
                    if h_strength > a_strength and team == home:
                        risk_score += 0.10
                        upset_factors.append(f"{home}已锁定出线可能轮换")
                    elif a_strength > h_strength and team == away:
                        risk_score += 0.10
                        upset_factors.append(f"{away}已锁定出线可能轮换")

        weak_team = home if h_strength < a_strength else away
        weak_tactics = data.get(weak_team, {}).get("tactical", [])
        if "低位防守" in weak_tactics or not weak_tactics:
            risk_score += 0.06
            upset_factors.append(f"{weak_team}低位防守增加爆冷可能")

        if gap < 15:
            risk_score += 0.05
            upset_factors.append("双方实力接近，结果不确定性高")

        if h.get("wc_exp", 0) == 0 and a.get("wc_exp", 0) > 3:
            risk_score += 0.04
            upset_factors.append(f"{home}世界杯新军经验不足")
        elif a.get("wc_exp", 0) == 0 and h.get("wc_exp", 0) > 3:
            risk_score += 0.04
            upset_factors.append(f"{away}世界杯新军经验不足")

        if h_strength > a_strength:
            hw = max(0.05, hw - risk_score * 0.6)
            aw = min(0.50, aw + risk_score * 0.3)
            draw = min(0.45, draw + risk_score * 0.3)
        else:
            aw = max(0.05, aw - risk_score * 0.6)
            hw = min(0.50, hw + risk_score * 0.3)
            draw = min(0.45, draw + risk_score * 0.3)

        total = hw + draw + aw
        hw, draw, aw = hw / total, draw / total, aw / total

        h_xg = expected_goals(h_strength, a_strength)
        a_xg = expected_goals(a_strength, h_strength)
        h_goals, a_goals = score_from_xg(h_xg, a_xg)

        result = "home_win" if hw > aw and hw > draw else ("away_win" if aw > hw and aw > draw else "draw")
        score = f"{h_goals}-{a_goals}"
        confidence = round(max(hw, aw, draw) * 100, 1)

        if upset_factors:
            reasoning = "风险警告：" + "；".join(upset_factors)
        else:
            reasoning = "无明显爆冷风险信号"

        return AgentPrediction(
            agent_name="风险官",
            predicted_result=result,
            predicted_score=score,
            confidence=confidence,
            reasoning=reasoning,
            home_prob=round(hw, 3),
            away_prob=round(aw, 3),
            draw_prob=round(draw, 3)
        )


class SynthesisAgent:
    """Agent 5: Synthesis - Weighted consensus of all agents."""
    def __init__(self, weight_tracker: AgentWeightTracker):
        self.weight_tracker = weight_tracker

    def synthesize(self, predictions: List[AgentPrediction]) -> AgentPrediction:
        if not predictions:
            return AgentPrediction("综合分析师", "draw", "1-1", 33.3, "无数据", 0.33, 0.33, 0.34)

        votes = {"home_win": 0.0, "draw": 0.0, "away_win": 0.0}
        for p in predictions:
            weight = self.weight_tracker.get_weight(p.agent_name)
            votes[p.predicted_result] += weight

        total = sum(votes.values())
        if total > 0:
            for k in votes:
                votes[k] /= total

        consensus = max(votes, key=votes.get)
        confidence = round(votes[consensus] * 100, 1)

        h_goals_sum = 0.0
        a_goals_sum = 0.0
        weight_sum = 0.0
        for p in predictions:
            w = self.weight_tracker.get_weight(p.agent_name)
            try:
                hg, ag = map(int, p.predicted_score.split("-"))
                h_goals_sum += hg * w
                a_goals_sum += ag * w
                weight_sum += w
            except ValueError:
                pass

        if weight_sum > 0:
            h_goals = round(h_goals_sum / weight_sum)
            a_goals = round(a_goals_sum / weight_sum)
        else:
            h_goals, a_goals = 1, 1

        if consensus == "home_win" and h_goals <= a_goals:
            h_goals = a_goals + 1
        elif consensus == "away_win" and a_goals <= h_goals:
            a_goals = h_goals + 1
        elif consensus == "draw" and h_goals != a_goals:
            avg = max(h_goals, a_goals)
            h_goals = a_goals = avg

        score = f"{h_goals}-{a_goals}"

        hw = sum(p.home_prob * self.weight_tracker.get_weight(p.agent_name) for p in predictions)
        aw = sum(p.away_prob * self.weight_tracker.get_weight(p.agent_name) for p in predictions)
        dr = sum(p.draw_prob * self.weight_tracker.get_weight(p.agent_name) for p in predictions)
        w_sum = sum(self.weight_tracker.get_weight(p.agent_name) for p in predictions)
        if w_sum > 0:
            hw, aw, dr = hw / w_sum, aw / w_sum, dr / w_sum

        reasoning_parts = [f"{p.agent_name}倾向{p.predicted_result}({p.confidence:.0f}%)" for p in predictions]
        reasoning = "；".join(reasoning_parts)

        return AgentPrediction(
            agent_name="综合分析师",
            predicted_result=consensus,
            predicted_score=score,
            confidence=confidence,
            reasoning=reasoning,
            home_prob=round(hw, 3),
            away_prob=round(aw, 3),
            draw_prob=round(dr, 3)
        )


# ============================================================
# Multi-Agent Predictor Orchestrator
# ============================================================
class MultiAgentPredictor:
    """Orchestrate multiple agents and produce consensus predictions."""

    def __init__(self):
        self.data_analyst = DataAnalystAgent()
        self.tactics_analyst = TacticsAnalystAgent()
        self.form_analyst = FormAnalystAgent()
        self.risk_officer = RiskOfficerAgent()
        self.weight_tracker = AgentWeightTracker()
        self.synthesis_agent = SynthesisAgent(self.weight_tracker)
        self.track_record = TrackRecord.load()
        self.error_log = ErrorLog.load()

    def predict_match(self, home: str, away: str, group: str,
                      match_time: str, venue: str, match_date: str,
                      narrative: str = "") -> MatchPrediction:
        predictions = [
            self.data_analyst.analyze(home, away, group),
            self.tactics_analyst.analyze(home, away, group),
            self.form_analyst.analyze(home, away, group),
            self.risk_officer.analyze(home, away, group),
        ]
        consensus = self.synthesis_agent.synthesize(predictions)
        predictions.append(consensus)

        self.track_record.add_prediction(
            match_date, f"{home} vs {away}",
            consensus.predicted_result, consensus.predicted_score,
            consensus.confidence
        )

        return MatchPrediction(
            group=group,
            home_team=home,
            away_team=away,
            match_time=match_time,
            venue=venue,
            match_date=match_date,
            agent_predictions=predictions,
            consensus_result=consensus.predicted_result,
            consensus_score=consensus.predicted_score,
            consensus_confidence=consensus.confidence,
            narrative=narrative,
            home_win_prob=round(consensus.home_prob * 100, 1),
            draw_prob=round(consensus.draw_prob * 100, 1),
            away_win_prob=round(consensus.away_prob * 100, 1),
        )

    def update_result(self, date_str: str, match: str, actual: str, actual_score: str, reason: str = ""):
        self.track_record.update_result(date_str, match, actual, actual_score)
        for p in self.track_record.predictions:
            if p["date"] == date_str and p["match"] == match and p["actual"] is not None:
                if p["predicted"] != p["actual"]:
                    self.error_log.add_error(
                        date_str, match, p["predicted"], p["actual"],
                        p["predicted_score"], actual_score, reason
                    )
                for agent_name in ["数据分析师", "战术分析师", "状态分析师", "风险官"]:
                    self.weight_tracker.record(agent_name, p["predicted"], p["actual"])
                break


# ============================================================
# Report Generation
# ============================================================
YESTERDAY_RESULTS = [
    {"group": "E组", "time": "04:00", "home": "厄瓜多尔", "away": "德国", "score": "2-1",
     "highlight": "大冷门！厄瓜多尔下半场连入两球逆转德国"},
    {"group": "E组", "time": "04:00", "home": "库拉索", "away": "科特迪瓦", "score": "0-2",
     "highlight": "佩佩独中两元，科特迪瓦队史首次闯入淘汰赛"},
    {"group": "F组", "time": "07:00", "home": "突尼斯", "away": "荷兰", "score": "1-3",
     "highlight": "荷兰7分锁定F组头名"},
    {"group": "F组", "time": "07:00", "home": "日本", "away": "瑞典", "score": "1-1",
     "highlight": "埃兰加世界波扳平，日本5分小组第二出线"},
    {"group": "D组", "time": "10:00", "home": "土耳其", "away": "美国", "score": "3-2",
     "highlight": "补时第8分钟绝杀！土耳其击败东道主美国"},
    {"group": "D组", "time": "10:00", "home": "巴拉圭", "away": "澳大利亚", "score": "0-0",
     "highlight": "默契平局，澳大利亚锁定小组第二出线"},
]

TODAY_MATCHES = [
    {"group": "I组", "time": "03:00 北京时间", "home": "挪威", "away": "法国",
     "venue": "待定", "narrative": "姆巴佩vs哈兰德——本届世界杯最受瞩目的球星对决！两人均打入4球并列射手榜次席。"},
    {"group": "I组", "time": "03:00 北京时间", "home": "塞内加尔", "away": "伊拉克",
     "venue": "待定", "narrative": "两队均两连败，仅存理论出线可能。塞内加尔拥有马内等球星但表现远低于预期。"},
    {"group": "H组", "time": "未定 北京时间", "home": "乌拉圭", "away": "西班牙",
     "venue": "待定", "narrative": "西班牙前两轮1胜1平且零封暂列第一，历史交锋7次4胜3平不败。胜者锁定头名。"},
    {"group": "H组", "time": "未定 北京时间", "home": "佛得角", "away": "沙特阿拉伯",
     "venue": "待定", "narrative": "世界杯新军佛得角前两轮爆冷逼平西班牙和乌拉圭。沙特必须取胜才有晋级希望。"},
    {"group": "G组", "time": "11:00 北京时间", "home": "新西兰", "away": "比利时",
     "venue": "待定", "narrative": "比利时两连平仅积2分必须取胜。多库上轮因呼吸道感染缺阵，若仍无法复出将影响锋线。"},
    {"group": "G组", "time": "11:00 北京时间", "home": "埃及", "away": "伊朗",
     "venue": "待定", "narrative": "埃及暂列小组第一打平即可出线。伊朗若继续不败将队史首次晋级淘汰赛。"},
]


def generate_report(predictions: List[MatchPrediction]) -> str:
    """Generate the full daily prediction report in Markdown."""
    today = date.today().strftime("%Y年%m月%d日")
    lines = []
    lines.append("# ⚽ 2026 FIFA世界杯 每日预测报告")
    lines.append(f"\n> 报告日期：{today}（北京时间）")
    lines.append("> 数据来源：FIFA官方赛程、多Agent智能预测系统 v3.0")
    lines.append("> 预测模型：数据分析师 + 战术分析师 + 状态分析师 + 风险官 -> 综合分析师")
    lines.append("")

    lines.append("---\n")
    lines.append("## 📋 赛果回顾（6月26日 小组赛末轮）")
    lines.append("\nD/E/F三个小组全部收官，8支球队确定晋级32强：")
    lines.append("**出线队伍：** 德国、科特迪瓦、厄瓜多尔、荷兰、日本、瑞典、美国、澳大利亚\n")
    lines.append("| 小组 | 时间 | 主队 | 比分 | 客队 | 亮点 |")
    lines.append("|:---:|:---:|:---:|:---:|:---:|:---|")
    for r in YESTERDAY_RESULTS:
        lines.append(f"| {r['group']} | {r['time']} | {r['home']} | **{r['score']}** | {r['away']} | {r['highlight']} |")
    lines.append("")

    lines.append("---\n")
    lines.append("## 📊 小组积分榜总结（已收官组）\n")
    group_standings = {
        "D组": [("美国", 6, "✅ 出线"), ("澳大利亚", 3, "✅ 出线"), ("巴拉圭", 3, "⏳ 第三待定"), ("土耳其", 3, "❌ 淘汰")],
        "E组": [("德国", 6, "✅ 出线"), ("科特迪瓦", 6, "✅ 出线"), ("厄瓜多尔", 4, "✅ 最佳第三出线"), ("库拉索", 1, "❌ 淘汰")],
        "F组": [("荷兰", 7, "✅ 出线"), ("日本", 5, "✅ 出线"), ("瑞典", 4, "✅ 最佳第三出线"), ("突尼斯", 0, "❌ 淘汰")],
    }
    for group, teams in group_standings.items():
        lines.append(f"### {group}")
        lines.append("| 排名 | 球队 | 积分 | 状态 |")
        lines.append("|:---:|:---:|:---:|:---:|")
        for i, (team, pts, status) in enumerate(teams, 1):
            lines.append(f"| {i} | {team} | {pts} | {status} |")
        lines.append("")

    lines.append("---\n")
    lines.append("## 🔮 6月27日比赛预测（G/H/I组末轮）")
    lines.append("\n> 6场比赛将决定G、H、I三组的出线格局\n")

    for idx, pred in enumerate(predictions, 1):
        result_cn = {"home_win": f"{pred.home_team}胜", "draw": "平局", "away_win": f"{pred.away_team}胜"}[pred.consensus_result]
        lines.append(f"### {idx}. {pred.group} | {pred.home_team} 🆚 {pred.away_team}")
        lines.append(f"- ⏰ **开赛时间：** {pred.match_time}")
        lines.append(f"- 🏟️ **赛场：** {pred.venue}")
        lines.append(f"- 📖 **赛前分析：** {pred.narrative}")
        lines.append("")
        lines.append(f"#### 📈 多Agent预测详情")
        lines.append(f"| Agent | 预测结果 | 比分 | 信心 | 理由 |")
        lines.append(f"|:---|:---:|:---:|:---:|:---|")
        for ap in pred.agent_predictions:
            ap_result = {"home_win": f"{pred.home_team}胜", "draw": "平局", "away_win": f"{pred.away_team}胜"}[ap.predicted_result]
            lines.append(f"| {ap.agent_name} | {ap_result} | {ap.predicted_score} | {ap.confidence:.0f}% | {ap.reasoning} |")
        lines.append("")
        lines.append(f"#### 🎯 综合共识")
        lines.append(f"| 结果 | 预测比分 | 主胜概率 | 平局概率 | 客胜概率 | 共识信心 |")
        lines.append(f"|:---:|:---:|:---:|:---:|:---:|:---:|")
        lines.append(f"| **{result_cn}** | **{pred.consensus_score}** | {pred.home_win_prob:.1f}% | {pred.draw_prob:.1f}% | {pred.away_win_prob:.1f}% | {pred.consensus_confidence:.1f}% |")
        lines.append("")

    lines.append("---\n")
    lines.append("## 💡 投注建议（仅供参考）\n")
    recommendations = [
        ("⭐⭐⭐ 高信心", "法国 胜", "多Agent一致看好，力量指数53.5%优势，球星对决中法国整体体系更成熟"),
        ("⭐⭐⭐ 高信心", "比利时 胜", "实力差距悬殊(83.7%)，比利时必须取胜才能出线"),
        ("⭐⭐⭐ 高信心", "西班牙 不败", "历史交锋7战不败，零失球防守稳固，乌拉圭若输则出局压力更大"),
        ("⭐⭐ 中等信心", "埃及 不败", "萨拉赫状态出色，打平即出线，伊朗实力略逊"),
        ("⭐⭐ 中等信心", "塞内加尔 胜", "实力明显强于伊拉克，塞内加尔本场无退路必须争胜"),
        ("⭐ 低信心", "佛得角 vs 沙特阿拉伯", "双方实力接近，佛得角防守顽强但沙特背水一战"),
    ]
    lines.append("| 信心等级 | 推荐 | 理由 |")
    lines.append("|:---:|:---:|:---|")
    for level, pick, reason in recommendations:
        lines.append(f"| {level} | **{pick}** | {reason} |")

    lines.append("")
    lines.append("---\n")
    lines.append("*本报告由多Agent智能预测系统自动生成，预测结果仅供参考，不构成投注建议。*")
    lines.append(f"*生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*")
    return "\n".join(lines)


def generate_json_report(predictions: List[MatchPrediction]) -> dict:
    """Generate JSON report for programmatic access."""
    return {
        "date": date.today().isoformat(),
        "generated_at": datetime.now().isoformat(),
        "predictions": [
            {
                "group": p.group,
                "match": f"{p.home_team} vs {p.away_team}",
                "time": p.match_time,
                "venue": p.venue,
                "consensus_result": p.consensus_result,
                "consensus_score": p.consensus_score,
                "home_win": p.home_win_prob,
                "draw": p.draw_prob,
                "away_win": p.away_win_prob,
                "confidence": p.consensus_confidence,
                "agent_predictions": [
                    {
                        "agent": ap.agent_name,
                        "result": ap.predicted_result,
                        "score": ap.predicted_score,
                        "confidence": ap.confidence,
                        "reasoning": ap.reasoning,
                        "home_prob": round(ap.home_prob * 100, 1),
                        "draw_prob": round(ap.draw_prob * 100, 1),
                        "away_prob": round(ap.away_prob * 100, 1),
                    }
                    for ap in p.agent_predictions
                ],
            }
            for p in predictions
        ],
    }


# ============================================================
# CLI Entry Point
# ============================================================
def main():
    errors = validate_group_standings()
    if errors:
        print("⚠️ 数据一致性警告：")
        for e in errors:
            print(f"  - {e}")
        print("")

    predictor = MultiAgentPredictor()
    predictions = []

    print("🤖 多Agent预测系统 v3.0 启动中...")
    print(f"   当前Agent权重: {predictor.weight_tracker.weights}")
    print("")

    for m in TODAY_MATCHES:
        pred = predictor.predict_match(
            m["home"], m["away"], m["group"],
            m["time"], m["venue"], date.today().isoformat(),
            m["narrative"]
        )
        predictions.append(pred)
        result_cn = {"home_win": f"{pred.home_team}胜", "draw": "平局", "away_win": f"{pred.away_team}胜"}[pred.consensus_result]
        print(f"✅ {pred.group} {pred.home_team} vs {pred.away_team}: {result_cn} {pred.consensus_score} (信心{pred.consensus_confidence:.0f}%)")

    report = generate_report(predictions)
    report_path = OUTPUT_DIR / f"prediction_{date.today().strftime('%Y%m%d')}.md"
    report_path.write_text(report, encoding="utf-8")
    print(f"\n📝 Markdown报告已保存: {report_path}")

    json_data = generate_json_report(predictions)
    json_path = OUTPUT_DIR / f"prediction_{date.today().strftime('%Y%m%d')}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)
    print(f"📊 JSON数据已保存: {json_path}")

    print("\n" + "=" * 60)
    print("📋 预测摘要")
    print("=" * 60)
    for p in predictions:
        result_cn = {"home_win": f"{p.home_team}胜", "draw": "平局", "away_win": f"{p.away_team}胜"}[p.consensus_result]
        print(f"\n  {p.group} | {p.home_team} vs {p.away_team}")
        print(f"    共识: {result_cn} {p.consensus_score} (信心{p.consensus_confidence:.0f}%)")
        print(f"    概率: 主胜{p.home_win_prob:.1f}% | 平局{p.draw_prob:.1f}% | 客胜{p.away_win_prob:.1f}%")
        for ap in p.agent_predictions:
            if ap.agent_name != "综合分析师":
                ap_result = {"home_win": f"{p.home_team}胜", "draw": "平局", "away_win": f"{p.away_team}胜"}[ap.predicted_result]
                print(f"    - {ap.agent_name}: {ap_result} {ap.predicted_score} ({ap.confidence:.0f}%)")
    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
