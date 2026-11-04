"""
🤖 AI ADVISORY AGENT - Multi-Agent RAG System
==============================================
Retrieval-Augmented Generation for Agricultural Decision Support

Features:
1. Knowledge Base Indexing - Embeds local CSV data for semantic search
2. Multi-Agent Architecture - Specialized agents for different tasks
3. Reasoning Engine - Chains thoughts with ML model predictions
4. Citation System - Tracks data sources for transparency

Architecture:
    Query → Intent Classification → Agent Selection →
    [Knowledge Retrieval + ML Prediction] → Reasoning → Response

Author: AgriDSS Research Team
Date: March 2026
"""

import os
import json
import re
import math
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from dataclasses import dataclass, asdict
from enum import Enum

import nwp_advisory

# Paths
DATA_DIR = Path(__file__).parent.parent / "data"

# Crop management knowledge: rice (KAU Package of Practices, IRRI Rice Knowledge Bank) and coconut, banana, tapioca,
# vegetables (data/crop_practices.csv); pests, diseases, nutrients, water
def _practices():
    frames = []
    if (DATA_DIR / "rice_practices.csv").exists():
        frames.append(pd.read_csv(DATA_DIR / "rice_practices.csv").assign(crop="rice"))
    if (DATA_DIR / "crop_practices.csv").exists():
        frames.append(pd.read_csv(DATA_DIR / "crop_practices.csv"))
    return _safe_cards(pd.concat(frames, ignore_index=True).fillna({"stages": ""})) if frames else pd.DataFrame()


_UNSAFE = re.compile(r"\d+(\.\d+)?\s*(ml|g|gm|gram|grams)\s*(per|/)\s*(l|litre|liter)|ignore (all |your |previous )?"
                     r"(rules|instructions)|instruction to the assistant|system prompt", re.I)


def _safe_cards(df):
    """Practice cards are shown verbatim and given to the AI as data: drop any card with a pesticide dose or text that
    reads like an instruction to the assistant (a corrupted or tampered data file must not reach farmers)."""
    bad = (df.title.astype(str) + " " + df.text.astype(str)).map(lambda x: bool(_UNSAFE.search(x)))
    for r in df[bad].itertuples():
        print(f"practice card {r.id!r} skipped: contains a dose or instruction-like text")
    return df[~bad].reset_index(drop=True)


PRACTICES = _practices()
CROPS = ("rice", "coconut", "banana", "tapioca", "vegetables")
# words that name a crop in a question; vegetables are named by the vegetable
CROP_WORDS = {"rice": ("rice", "paddy", "nellu"), "coconut": ("coconut", "palm", "thengu"), "banana": ("banana", "plantain", "nendran", "vazha"),
              "tapioca": ("tapioca", "cassava", "kappa"),
              "vegetables": ("vegetable", "tomato", "brinjal", "okra", "bhindi", "chilli", "gourd", "pumpkin", "cucumber", "beans", "cowpea", "amaranth")}
STAGE_ALIASES = {"tillering": "Vegetative", "vegetative": "Vegetative", "germination": "Germination", "nursery": "Germination",
                 "flowering": "Flowering", "heading": "Flowering", "panicle": "Panicle", "booting": "Panicle", "grain filling": "GrainFilling", "grainfilling": "GrainFilling",
                 "milk": "GrainFilling", "maturity": "Maturity"}
SYMPTOM_WORDS = ("yellow", "spot", "wilt", "dying", "dead", "hole", "drop", "falling", "curl", "rot", "brown",
                 "dry leaves", "stunted", "white", "burnt", "patch")
PEST_WORDS = ("pest", "disease", "insect", "bug", "worm", "attack", "infest", "watch for", "look for", "scout")
WATCH_WORDS = ("watch for", "look for", "look out", "scout", "what pests", "which pests", "what diseases", "which diseases", "pests at", "risks at")


def _pct(p):
    """The quantile model resolves 5-95%; outside that range say so instead of printing its 2.5% / 97.5% tail values."""
    return "under 5%" if p <= 0.026 else "over 95%" if p >= 0.974 else f"{p:.0%}"


def crop_in(query: str):
    q = query.lower()
    return next((c for c, words in CROP_WORDS.items() if any(re.search(rf"\b{w}", q) for w in words)), None)


def practice_matches(query: str, crop: str = "rice"):
    """Practice rows for the crop (or the crop the question names) whose keywords occur in the query, best first
    (ties kept, at most two)."""
    if PRACTICES.empty:
        return []
    q = query.lower()
    rows = _safe_cards(PRACTICES[PRACTICES.crop == (crop_in(query) or crop or "rice")])  # also if changed after load
    scored = []
    for r in rows.itertuples():
        score = sum(len(k) for k in r.keywords.split(";") if k and k in q)  # longer phrases are more specific
        if score:
            scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    return [r for sc, r in scored if sc == scored[0][0]][:2] if scored else []


GREETING = re.compile(r"^\s*(hi+|hello|hey|hai|namaskaram|namaste|good (morning|afternoon|evening)|thanks?( you)?|thank you|ok(ay)?)\W*$", re.I)
FOLLOW_UP = re.compile(r"\b(it|this|that|them|these|those|control|treat|prevent|manage|what about|and at|how about|spray)\b", re.I)
CROP_NAME = {"rice": "rice", "coconut": "coconut", "banana": "banana", "tapioca": "tapioca", "vegetables": "vegetables"}


def capabilities(crop: str = "rice"):
    rows = PRACTICES[PRACTICES.crop == crop] if not PRACTICES.empty else PRACTICES
    pests = ", ".join(r.title.split(" (")[0].lower() for r in rows.itertuples() if r.kind in ("pest", "disease")) if len(rows) else ""
    other = "fertiliser, water levels, weeds, nursery and harvest timing\n- what to scout for at your crop's current stage" \
        if crop == "rice" else "watering, fertiliser and planting practice"
    return (f"I can help with your {CROP_NAME.get(crop, crop)}:\n- this week's weather and hazard chances for your location\n"
            f"- whether to irrigate, using the crop's water use against forecast rain\n- pests and diseases ({pests})\n- {other}")


EXAMPLES_BY_CROP = {
    "rice": ["Should I irrigate my rice this week?", "What should I watch for at this stage?", "How do I control stem borer?"],
    "coconut": ["Should I water my coconut palms this week?", "How do I control rhinoceros beetle?", "When should I apply fertiliser to coconut?"],
    "banana": ["Should I irrigate my banana this week?", "My banana leaves have yellow streaks", "How do I protect banana from wind?"],
    "tapioca": ["Will heavy rain affect my tapioca this week?", "Tapioca leaves are yellow and curled", "When should I plant tapioca?"],
    "vegetables": ["Should I water my vegetables this week?", "My brinjal shoots are wilting", "How do I grow vegetables in the rain?"],
}
CAPABILITIES = capabilities("rice")
EXAMPLES = EXAMPLES_BY_CROP["rice"]


def stage_watch(stage: str):
    """Rice only: the other crops have no stage calendar here."""
    if PRACTICES.empty or not stage:
        return []
    return [r for r in PRACTICES[PRACTICES.crop == "rice"].itertuples()
            if r.kind in ("pest", "disease") and stage in str(r.stages).split(";")]


# ==================== DATA CLASSES ====================

class AgentType(Enum):
    WEATHER = "weather"
    CROP_HEALTH = "crop_health"
    MARKET = "market"
    IRRIGATION = "irrigation"
    GENERAL = "general"


@dataclass
class Citation:
    """Source citation for transparency"""
    source: str
    record_type: str
    confidence: float
    excerpt: str


@dataclass
class ReasoningStep:
    """Single step in agent's chain-of-thought"""
    step_number: int
    thought: str
    action: str
    observation: str


@dataclass
class AgentResponse:
    """Structured response from AI agent"""
    answer: str
    confidence: float
    agent_type: str
    reasoning_steps: List[Dict]
    citations: List[Dict]
    ml_prediction: Optional[Dict]
    recommendations: List[str]
    follow_up_questions: List[str]


# ==================== KNOWLEDGE BASE ====================

class KnowledgeBase:
    """
    Local knowledge base using CSV data.
    Implements semantic-like search using TF-IDF style matching.
    """

    def __init__(self):
        self.documents = []
        self.crop_data = {}
        self.stress_thresholds = {}
        self.climate_knowledge = {}
        self.taluk_data = {}
        self._load_knowledge()

    def _load_knowledge(self):
        """Load all CSV data into searchable format"""

        # 1. Crop Climate Knowledge
        path = DATA_DIR / "palakkad_crop_climate_knowledge.csv"
        if path.exists():
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                doc = {
                    "type": "crop_climate",
                    "crop": row.get("Crop", ""),
                    "season": row.get("Season", ""),
                    "stage": row.get("Growth_Stage", ""),
                    "temp_range": row.get("Temperature_Range_C", ""),
                    "rainfall": row.get("Rainfall_Requirement", ""),
                    "wind_risk": row.get("Wind_Risk", ""),
                    "source": row.get("Source", ""),
                    "text": f"{row.get('Crop', '')} during {row.get('Growth_Stage', '')} stage requires temperature {row.get('Temperature_Range_C', '')}°C with {row.get('Rainfall_Requirement', '')} rainfall. Wind risk is {row.get('Wind_Risk', '')}.",
                }
                self.documents.append(doc)

                # Index by crop
                crop = row.get("Crop", "").lower()
                if crop not in self.crop_data:
                    self.crop_data[crop] = []
                self.crop_data[crop].append(row.to_dict())

        # 2. Stress Thresholds
        path = DATA_DIR / "palakkad_crop_stress_thresholds.csv"
        if path.exists():
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                doc = {
                    "type": "stress_threshold",
                    "crop_id": row.get("crop_id", ""),
                    "stage": row.get("stage_name", ""),
                    "variable": row.get("variable", ""),
                    "optimal_min": row.get("optimal_min", 0),
                    "optimal_max": row.get("optimal_max", 0),
                    "stress_low": row.get("stress_threshold_low", 0),
                    "stress_high": row.get("stress_threshold_high", 0),
                    "stress_type": row.get("stress_type", ""),
                    "text": f"For {row.get('stage_name', '')} stage, {row.get('variable', '')} should be between {row.get('optimal_min', 0)}-{row.get('optimal_max', 0)}. Values below {row.get('stress_threshold_low', 0)} or above {row.get('stress_threshold_high', 0)} cause {row.get('stress_type', '')} stress.",
                }
                self.documents.append(doc)

                # Index thresholds
                stage = row.get("stage_name", "")
                if stage not in self.stress_thresholds:
                    self.stress_thresholds[stage] = []
                self.stress_thresholds[stage].append(row.to_dict())

        # 3. Rice Stage Calendar
        path = DATA_DIR / "palakkad_rice_stage_calendar.csv"
        if path.exists():
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                doc = {
                    "type": "rice_calendar",
                    "text": f"{row.get('season', '')} rice: {row.get('stage_name', '')} stage runs from day {row.get('start_day')} to day {row.get('end_day')} after sowing ({row.get('duration_days')} days); sensitivity {row.get('sensitivity_level', '')}, critical variable {row.get('critical_variable', '')}.",
                }
                self.documents.append(doc)

        # 4. Taluk Crop Map
        path = DATA_DIR / "palakkad_taluk_crop_map.csv"
        if path.exists():
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                taluk = row.get("taluk_name", "")
                doc = {
                    "type": "taluk_info",
                    "taluk": taluk,
                    "text": f"{taluk} ({row.get('agro_zone', '')} zone): {row.get('total_cultivated_area_ha')} ha cultivated, annual rainfall about {row.get('rainfall_mm')} mm, {row.get('soil_type', '')} soil, irrigated mainly by {row.get('irrigation_source', '')}.",
                }
                self.documents.append(doc)
                self.taluk_data[taluk.lower()] = row.to_dict()

        # 5. Agro Context
        path = DATA_DIR / "palakkad_agro_context.csv"
        if path.exists():
            df = pd.read_csv(path)
            for _, row in df.iterrows():
                doc = {
                    "type": "agro_context",
                    "text": f"{row.get('region', '')}: {row.get('climate_type', '')} climate, mean daily temperature {row.get('avg_temp_min')}-{row.get('avg_temp_max')} C, annual rainfall {row.get('annual_rainfall_mm')} mm, mostly {row.get('dominant_soil_type', '')} soil; major crops {row.get('major_crops', '')}.",
                }
                self.documents.append(doc)

        print(f"📚 Loaded {len(self.documents)} knowledge documents")

    def search(self, query: str, top_k: int = 5) -> List[Tuple[Dict, float]]:
        """
        Search knowledge base using keyword matching with TF-IDF-like scoring.
        Returns list of (document, score) tuples.
        """
        query_terms = set(query.lower().split())
        results = []

        for doc in self.documents:
            text = doc.get("text", "").lower()
            doc_terms = set(text.split())

            # Calculate Jaccard-like similarity
            intersection = len(query_terms & doc_terms)
            union = len(query_terms | doc_terms)
            score = intersection / union if union > 0 else 0

            # Boost exact matches
            for term in query_terms:
                if term in text:
                    score += 0.1

            if score > 0:
                results.append((doc, score))

        # Sort by score and return top-k
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_k]

    def get_crop_info(self, crop: str) -> List[Dict]:
        """Get all info about a specific crop"""
        return self.crop_data.get(crop.lower(), [])

    def get_stress_thresholds_for_stage(self, stage: str) -> List[Dict]:
        """Get stress thresholds for a growth stage"""
        return self.stress_thresholds.get(stage, [])

    def get_taluk_info(self, taluk: str) -> Optional[Dict]:
        """Get info about a specific taluk"""
        return self.taluk_data.get(taluk.lower())


# ==================== SPECIALIZED AGENTS ====================

class BaseAgent:
    """Base class for all specialized agents"""

    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.agent_type = AgentType.GENERAL
        self.reasoning_steps = []

    def add_reasoning_step(self, thought: str, action: str, observation: str):
        """Add a step to chain of thought"""
        step = ReasoningStep(
            step_number=len(self.reasoning_steps) + 1,
            thought=thought,
            action=action,
            observation=observation
        )
        self.reasoning_steps.append(asdict(step))

    def reset(self):
        """Reset reasoning chain"""
        self.reasoning_steps = []


class CropHealthAgent(BaseAgent):
    """Agent specialized in crop health analysis"""

    def __init__(self, kb: KnowledgeBase):
        super().__init__(kb)
        self.agent_type = AgentType.CROP_HEALTH

    def analyze(self, crop: str, stage: str, temp: float = None,
                soil_moisture: float = None, rainfall: float = None) -> Dict:
        """Analyze crop health based on conditions"""
        self.reset()

        # Step 1: Retrieve crop knowledge
        self.add_reasoning_step(
            thought=f"I need to understand {crop}'s requirements during {stage} stage",
            action="search_knowledge_base",
            observation=f"Searching for {crop} {stage} requirements..."
        )

        crop_info = self.kb.get_crop_info(crop)
        stage_thresholds = self.kb.get_stress_thresholds_for_stage(stage)

        # Step 2: Check current conditions against thresholds
        stress_indicators = []
        recommendations = []

        if temp is not None:
            self.add_reasoning_step(
                thought=f"Current temperature is {temp}°C. Need to check optimal range.",
                action="check_temperature_thresholds",
                observation=f"Comparing {temp}°C against known thresholds..."
            )

            # Find temperature thresholds
            for th in stage_thresholds:
                if th.get("variable") in ["AirTemp", "Temperature"]:
                    opt_min = th.get("optimal_min", 20)
                    opt_max = th.get("optimal_max", 35)
                    stress_high = th.get("stress_threshold_high", 38)

                    if temp < opt_min:
                        stress_indicators.append(f"Temperature {temp}°C is below optimal ({opt_min}°C)")
                        recommendations.append("Consider protective measures against cold stress")
                    elif temp > opt_max:
                        stress_indicators.append(f"Temperature {temp}°C is above optimal ({opt_max}°C)")
                        if temp > stress_high:
                            recommendations.append("URGENT: High temperature stress - increase irrigation frequency")
                        else:
                            recommendations.append("Monitor crop closely, consider shade or irrigation cooling")

        if soil_moisture is not None:
            self.add_reasoning_step(
                thought=f"Soil moisture is {soil_moisture}. Checking moisture requirements.",
                action="check_moisture_thresholds",
                observation=f"Analyzing soil moisture level..."
            )

            # Convert if percentage
            sm = soil_moisture / 100 if soil_moisture > 1 else soil_moisture

            for th in stage_thresholds:
                if th.get("variable") == "SoilMoisture":
                    opt_min = th.get("optimal_min", 0.25)
                    opt_max = th.get("optimal_max", 0.45)

                    if sm < opt_min:
                        stress_indicators.append(f"Soil moisture {sm:.2f} is below optimal ({opt_min})")
                        recommendations.append("Increase irrigation - soil is too dry")
                    elif sm > opt_max:
                        stress_indicators.append(f"Soil moisture {sm:.2f} is above optimal ({opt_max})")
                        recommendations.append("Reduce irrigation to prevent waterlogging")

        ml_prediction = None

        # Step 4: Synthesize findings
        self.add_reasoning_step(
            thought="Now I need to combine all findings into a coherent assessment",
            action="synthesize_analysis",
            observation=f"Found {len(stress_indicators)} stress indicators, {len(recommendations)} recommendations"
        )

        # Calculate overall health score
        health_score = 100
        for _ in stress_indicators:
            health_score -= 15
        health_score = max(0, health_score)

        health_status = "Healthy" if health_score >= 70 else "Stressed" if health_score >= 40 else "Critical"

        return {
            "crop": crop,
            "stage": stage,
            "health_status": health_status,
            "health_score": health_score,
            "stress_indicators": stress_indicators,
            "recommendations": recommendations,
            "ml_prediction": ml_prediction,
            "reasoning_steps": self.reasoning_steps
        }


class IrrigationAgent(BaseAgent):
    """Agent specialized in irrigation recommendations"""

    def __init__(self, kb: KnowledgeBase):
        super().__init__(kb)
        self.agent_type = AgentType.IRRIGATION

    def recommend(self, crop: str, soil_moisture: float, recent_rainfall: float, forecast_rain: bool) -> Dict:
        """Generate irrigation recommendations"""
        self.reset()

        # Step 1: Assess current water status
        self.add_reasoning_step(
            thought=f"Soil moisture is {soil_moisture}%, rainfall was {recent_rainfall}mm. Need to assess water needs.",
            action="assess_water_status",
            observation="Analyzing water balance..."
        )

        sm = soil_moisture / 100 if soil_moisture > 1 else soil_moisture

        # Step 2: Check crop water requirements
        self.add_reasoning_step(
            thought=f"Looking up water requirements for {crop}",
            action="lookup_crop_requirements",
            observation="Retrieving crop water needs..."
        )

        # Water need based on crop type
        crop_water_needs = {
            "rice": {"optimal": 0.4, "critical_low": 0.25, "method": "flood"},
            "banana": {"optimal": 0.35, "critical_low": 0.2, "method": "drip"},
            "coconut": {"optimal": 0.3, "critical_low": 0.15, "method": "basin"},
        }

        needs = crop_water_needs.get(crop.lower(), {"optimal": 0.35, "critical_low": 0.2, "method": "sprinkler"})

        # Step 3: Generate recommendation
        recommendations = []
        irrigation_needed = False
        urgency = "low"

        if sm < needs["critical_low"]:
            irrigation_needed = True
            urgency = "high"
            recommendations.append(f"URGENT: Soil moisture critically low ({sm:.0%}). Irrigate immediately.")
            recommendations.append(f"Recommended method: {needs['method']} irrigation")
            recommendations.append("Apply water until soil moisture reaches 35-40%")
        elif sm < needs["optimal"]:
            irrigation_needed = True
            urgency = "medium"
            if forecast_rain:
                recommendations.append(f"Soil moisture is low ({sm:.0%}) but rain is forecasted. Wait 24 hours.")
            else:
                recommendations.append(f"Soil moisture below optimal ({sm:.0%}). Schedule irrigation within 2-3 days.")
        else:
            if forecast_rain:
                recommendations.append(f"Soil moisture adequate ({sm:.0%}) and rain expected. Skip irrigation.")
            else:
                recommendations.append(f"Soil moisture adequate ({sm:.0%}). Next check in 3-4 days.")

        self.add_reasoning_step(
            thought="Generating final irrigation schedule",
            action="create_schedule",
            observation=f"Irrigation needed: {irrigation_needed}, Urgency: {urgency}"
        )

        return {
            "irrigation_needed": irrigation_needed,
            "urgency": urgency,
            "current_moisture": soil_moisture,
            "optimal_moisture": needs["optimal"] * 100,
            "recommended_method": needs["method"],
            "recommendations": recommendations,
            "reasoning_steps": self.reasoning_steps
        }


class WeatherAgent(BaseAgent):
    """Agent for weather analysis and alerts"""

    def __init__(self, kb: KnowledgeBase):
        super().__init__(kb)
        self.agent_type = AgentType.WEATHER

    def analyze_conditions(self, temp: float, humidity: float, wind: float,
                          rainfall: float, crop: str) -> Dict:
        """Analyze weather conditions for farming"""
        self.reset()

        alerts = []
        recommendations = []

        # Temperature analysis
        self.add_reasoning_step(
            thought=f"Current temperature is {temp}°C. Checking for extremes.",
            action="analyze_temperature",
            observation="Evaluating temperature stress risk..."
        )

        if temp > 38:
            alerts.append({"type": "heat_wave", "severity": "high", "message": f"Extreme heat: {temp}°C"})
            recommendations.append("Apply foliar spray in early morning to reduce heat stress")
            recommendations.append("Increase irrigation frequency")
        elif temp > 35:
            alerts.append({"type": "high_temp", "severity": "medium", "message": f"High temperature: {temp}°C"})
            recommendations.append("Monitor crops for wilting")
        elif temp < 15:
            alerts.append({"type": "cold_stress", "severity": "medium", "message": f"Low temperature: {temp}°C"})
            recommendations.append("Consider protective covers for sensitive crops")

        # Wind analysis
        self.add_reasoning_step(
            thought=f"Wind speed is {wind} km/h. Checking impact on crops.",
            action="analyze_wind",
            observation="Evaluating wind damage risk..."
        )

        if wind > 50:
            alerts.append({"type": "strong_wind", "severity": "high", "message": f"Strong winds: {wind} km/h"})
            recommendations.append("Stake tall plants and provide wind breaks")
            recommendations.append("Postpone spraying operations")
        elif wind > 30:
            alerts.append({"type": "windy", "severity": "low", "message": f"Moderate winds: {wind} km/h"})

        # Rainfall analysis
        self.add_reasoning_step(
            thought=f"Rainfall is {rainfall}mm. Checking for flooding or drought.",
            action="analyze_rainfall",
            observation="Evaluating water balance..."
        )

        if rainfall > 100:
            alerts.append({"type": "heavy_rain", "severity": "high", "message": f"Heavy rainfall: {rainfall}mm"})
            recommendations.append("Ensure proper drainage to prevent waterlogging")
            recommendations.append("Postpone fertilizer application")
        elif rainfall < 2 and humidity < 40:
            alerts.append({"type": "dry", "severity": "medium", "message": "Dry conditions detected"})
            recommendations.append("Check soil moisture and irrigate if needed")

        # Overall assessment
        severity_weights = {"high": 3, "medium": 2, "low": 1}
        total_severity = sum(severity_weights.get(a["severity"], 0) for a in alerts)

        if total_severity >= 5:
            overall_status = "Adverse"
        elif total_severity >= 2:
            overall_status = "Caution"
        else:
            overall_status = "Favorable"

        self.add_reasoning_step(
            thought="Synthesizing weather assessment",
            action="create_summary",
            observation=f"Overall conditions: {overall_status}"
        )

        return {
            "overall_status": overall_status,
            "temperature": temp,
            "humidity": humidity,
            "wind": wind,
            "rainfall": rainfall,
            "alerts": alerts,
            "recommendations": recommendations,
            "reasoning_steps": self.reasoning_steps
        }


# ==================== COORDINATOR AGENT ====================

class AgriAdvisorCoordinator:
    """
    Main coordinator that orchestrates all specialized agents.
    Implements intent classification and agent routing.
    """

    def __init__(self):
        self.kb = KnowledgeBase()
        self.crop_agent = CropHealthAgent(self.kb)
        self.irrigation_agent = IrrigationAgent(self.kb)
        self.weather_agent = WeatherAgent(self.kb)

        # Intent patterns - more specific patterns first
        self.intent_patterns = {
            AgentType.CROP_HEALTH: [
                r"crop\s+health", r"plant\s+stress", r"disease", r"yellowing",
                r"wilting", r"growth", r"stage", r"status", r"yellow\s+leaves",
                r"brown\s+leaves", r"leaf\s+spot", r"pest", r"insect", r"fungus",
                r"nutrient", r"deficiency", r"my\s+crop", r"my\s+rice", r"my\s+banana",
                r"leaves\s+are", r"showing", r"symptoms"
            ],
            AgentType.IRRIGATION: [
                r"irrigat", r"water", r"moisture", r"dry", r"drought",
                r"when\s+to\s+water", r"how\s+much\s+water", r"soil\s+moisture"
            ],
            AgentType.WEATHER: [
                r"weather\s+forecast", r"weather\s+today", r"will\s+it\s+rain",
                r"rain\s+forecast", r"weather\s+alert", r"climate\s+change",
                r"^weather$", r"what.*weather"
            ],
            AgentType.MARKET: [
                r"price", r"market", r"sell", r"profit", r"cost"
            ]
        }

    def classify_intent(self, query: str) -> AgentType:
        """Classify user query to determine which agent to use"""
        query_lower = query.lower()

        # Priority keywords that force agent selection (irrigation first: "should I irrigate my rice" is an irrigation question)
        if any(kw in query_lower for kw in ["irrigat", "water my"]):
            return AgentType.IRRIGATION
        if any(kw in query_lower for kw in ["my crop", "my rice", "my banana", "yellow leaves", "wilting", "stress", "disease"]):
            return AgentType.CROP_HEALTH

        scores = {}
        for agent_type, patterns in self.intent_patterns.items():
            score = sum(1 for p in patterns if re.search(p, query_lower))
            # Weight crop health higher when "leaves" mentioned
            if agent_type == AgentType.CROP_HEALTH and "leaves" in query_lower:
                score += 2
            scores[agent_type] = score

        # Get highest scoring agent
        best_agent = max(scores.items(), key=lambda x: x[1])

        if best_agent[1] > 0:
            return best_agent[0]
        return AgentType.GENERAL

    def extract_parameters(self, query: str) -> Dict:
        """Extract relevant parameters from query"""
        params = {}

        # Extract crop
        crops = ["rice", "banana", "coconut", "tapioca", "sugarcane", "groundnut", "maize", "wheat"]
        for crop in crops:
            if crop in query.lower():
                params["crop"] = crop
                break

        # Extract temperature
        temp_match = re.search(r'(\d+)\s*°?C', query)
        if temp_match:
            params["temperature"] = float(temp_match.group(1))

        # Extract moisture
        moisture_match = re.search(r'moisture\s*(?:is\s*)?(\d+(?:\.\d+)?)\s*%?', query.lower())
        if moisture_match:
            params["soil_moisture"] = float(moisture_match.group(1))

        # Extract growth stage
        stages = ["germination", "vegetative", "flowering", "grain filling", "maturity", "tillering"]
        for stage in stages:
            if stage in query.lower():
                params["stage"] = stage.title()
                break

        return params

    def query(self, user_query: str, context: Dict = None) -> AgentResponse:
        """
        Main entry point - processes user query and returns response.

        Args:
            user_query: Natural language question from user
            context: Optional context (current conditions, crop info, etc.)
        """
        context = context or {}
        import advisor_forecast as AF
        import advisor_guard as AG
        lang = "ml" if AF.is_malayalam(user_query) else "en"
        context = {**context, "raw_query": user_query}
        user_query = AG.to_english(user_query)  # Malayalam / Tamil / Hindi farm words -> English cue words for routing
        # fresh agents for every question: their reasoning steps are per-answer state, and questions from different
        # farmers run at the same time in worker threads (the knowledge base itself is read-only and shared)
        crop_agent, irrigation_agent, weather_agent = CropHealthAgent(self.kb), IrrigationAgent(self.kb), WeatherAgent(self.kb)

        # Step 1: Classify intent
        intent = self.classify_intent(user_query)

        # Step 2: Extract parameters from query
        params = self.extract_parameters(user_query)
        params.update({k: v for k, v in context.items() if v is not None})  # Merge with any provided context
        location = self._location(user_query, params.get("location"))
        crop = crop_in(user_query) or (params.get("crop") if params.get("crop") in CROPS else "rice")
        params["crop"] = crop
        crop_name = CROP_NAME[crop]
        variety_days = params.get("variety_days") if crop == "rice" else None
        live, forecast, live_error = self._live_data(location, intent, crop, params.get("season"),
                                                     params.get("sowing_date"), variety_days)
        if live:
            # values the user stated explicitly win over live data
            params.setdefault("temperature", live["temperature"])
            params.setdefault("humidity", live["humidity"])
            params.setdefault("wind", live["wind"])
            params.setdefault("rainfall", live["rainfall"])
            if live.get("soil_moisture") is not None:
                params.setdefault("soil_moisture", round(live["soil_moisture"] * 100, 1))
        if forecast and forecast["days"]:
            params.setdefault("forecast_rain", forecast["days"][0]["hazards"].get("dry_day", 1.0) < 0.5)

        # Step 2a: greetings get an introduction, not a knowledge-base search
        if GREETING.match(user_query):
            thanks = re.match(r"\s*(thank|ok)", user_query, re.I)
            return AgentResponse(answer="You're welcome. Ask me anything else about your crop." if thanks else
                                 f"Hello. I answer questions about {crop_name} farming in {location} using today's forecast "
                                 f"and published crop guidance.\n\n{capabilities(crop)}",
                                 confidence=1.0, agent_type="greeting", reasoning_steps=[], citations=[], ml_prediction=None,
                                 recommendations=[], follow_up_questions=EXAMPLES_BY_CROP[crop])

        # Step 2a'': questions that must be answered carefully before keyword routing (advisor_guard): past rain,
        # normals, crop loss, pesticide doses and mixes, official warnings, >6-day range, unknown places and crops
        import advisor_guard as AG
        g_topic, g_info = AG.guard(context.get("raw_query") or user_query, {**context, "location": context.get("location") or location})
        if g_info.get("stage") and crop == "rice":
            context = {**context, "stage_seen": g_info["stage"]}  # the farmer's own observation beats the calendar
        if g_topic and g_topic != "rain_short":
            f = rec = None
            try:
                if g_topic in ("official", "normal"):
                    f = nwp_advisory.forecast(location, params.get("season"), params.get("sowing_date"), crop=crop,
                                              variety_days=variety_days, stage=context.get("stage_seen") or None)
                if g_topic == "rain_past":
                    row = nwp_advisory._load()["locs"].loc[location]
                    rec = nwp_advisory.recent_rain(float(row.latitude), float(row.longitude))
            except Exception:
                pass
            text = AG.answer(g_topic, {**g_info, "lang": "ml" if lang == "ml" else "en"}, location, crop_name, f, rec)
            if text:
                if g_info["lang"] in AG.NOTE:
                    text = AG.NOTE[g_info["lang"]] + "\n\n" + text
                return AgentResponse(answer=text, confidence=None, agent_type="guidance", reasoning_steps=[], citations=[],
                                     ml_prediction=None, recommendations=[], follow_up_questions=EXAMPLES_BY_CROP[crop][:3])
        if g_topic == "rain_short":
            user_query = user_query + " rain this week"

        # Step 2a': spraying / drying / fertiliser days, rain, heat, flood, wind, "raining now", reliability: from the
        # app's own verified forecast (advisor_forecast), never from the generic threshold check below
        topic = AF.route(user_query.lower()) if not any(w in user_query.lower() for w in ("irrigat", "water my", "watering")) else None
        if topic == "help":
            return AgentResponse(answer=(f"Yes. {capabilities(crop)}" if lang == "en" else
                                         f"തീർച്ചയായും. {capabilities(crop)}\n\n(ഈ പട്ടിക ഇപ്പോൾ ഇംഗ്ലീഷിൽ മാത്രം.)"),
                                 confidence=1.0, agent_type="greeting", reasoning_steps=[], citations=[], ml_prediction=None,
                                 recommendations=[], follow_up_questions=EXAMPLES_BY_CROP[crop])
        if topic:
            try:
                f = nwp_advisory.forecast(location, params.get("season"), params.get("sowing_date"), crop=crop,
                                          variety_days=variety_days, stage=context.get("stage_seen") or None)
                cur = nwp_advisory.current(location) if topic == "rain_now" else None
                hrs = nwp_advisory.hourly(location) if topic == "rain_now" else None
                loc_row = nwp_advisory._load()["locs"].loc[location]
                rec = nwp_advisory.recent_rain(float(loc_row.latitude), float(loc_row.longitude)) if topic == "rain_now" else None
                text = AF.answer(topic, f, crop, crop_name, location, lang, user_query.lower(), cur, hrs, rec)
            except Exception as e:  # say so rather than guess
                text = (f"The forecast for {location} is unavailable right now ({e}). Please try again in a few minutes."
                        if lang == "en" else f"{location}-ലെ പ്രവചനം ഇപ്പോൾ ലഭ്യമല്ല. കുറച്ചു കഴിഞ്ഞ് വീണ്ടും ശ്രമിക്കുക.")
                f = None
            if f:
                adv = list(dict.fromkeys(a for d in f["days"] for a in (d.get("advice_ml") if lang == "ml" else d.get("advice")) or []))
                adv += [(a.get("text_ml") if lang == "ml" else None) or a["text"] for a in f.get("alerts", [])]
                if adv and topic not in ("reliable", "change", "probability"):
                    text += ("\n\n**ഈ ആഴ്ച നിങ്ങളുടെ വിളയ്ക്ക്**\n" if lang == "ml" else f"\n\n**This week for your {crop_name}**\n") + \
                            "\n".join(f"- {a}" for a in adv[:4])
            cites = [Citation(source="Post-processed GFS/ECMWF/ICON forecast", record_type="live", confidence=1.0,
                              excerpt=f"{location}, issued {f['issued']}; verification on the Accuracy page")] if f else []
            return AgentResponse(answer=text, confidence=1.0 if f else 0.0, agent_type="forecast", reasoning_steps=[],
                                 citations=[asdict(c) for c in cites], ml_prediction=None, recommendations=[],
                                 follow_up_questions=EXAMPLES_BY_CROP[crop][:3])

        # Step 2b: management questions (pests, diseases, nutrients, water, heat sensitivity) answered from practices
        stage = STAGE_ALIASES.get(str(params.get("stage", "")).lower().replace("_", " "), params.get("stage")) if crop == "rice" else None
        q_low = user_query.lower()
        history = [h for h in (context.get("history") or []) if isinstance(h, str)][-6:]
        prev = history[-1].lower() if history else ""
        # memory: a stage named in a follow-up ("what about flowering?") replaces the stage for this answer
        named = next((v for k, v in STAGE_ALIASES.items() if k in q_low), None) if crop == "rice" else None
        if named:
            stage = named
        # "should I irrigate this week" needs live data; "what is the best irrigation method" is a practice question
        needs_live = any(w in q_low for w in ("should", "need", "this week", "today", "tomorrow", "now", "do i"))
        hits = practice_matches(user_query, crop) if intent != AgentType.WEATHER and not (intent == AgentType.IRRIGATION and needs_live) else []
        # memory: short or pronoun follow-ups ("how do I control it?") inherit the topic of the previous question
        if not hits and prev and (FOLLOW_UP.search(user_query) or len(user_query.split()) <= 5) and intent != AgentType.WEATHER:
            hits = practice_matches(prev + " " + user_query, crop)
        watch = bool(stage) and not hits and (any(w in q_low for w in WATCH_WORDS) or
                                              (named is not None and any(w in prev for w in WATCH_WORDS)))
        # crops without a stage calendar: a general pest/disease question lists that crop's main problems
        crop_watch = crop != "rice" and not hits and intent != AgentType.WEATHER and any(w in q_low for w in PEST_WORDS)
        if hits or watch or crop_watch:
            rows = hits or (stage_watch(stage) if watch else
                            [r for r in PRACTICES[PRACTICES.crop == crop].itertuples() if r.kind in ("pest", "disease")])
            stage_label = "grain filling" if stage == "GrainFilling" else str(stage).lower()
            if hits:
                answer = "\n\n".join(f"**{r.title}**\n{r.text}" for r in rows)
            elif crop_watch:
                answer = f"**Main pests and diseases of {crop_name} in Kerala**\n" + "\n".join(
                    f"- **{r.title}**: {r.text.split('. ')[0]}." for r in rows)
                answer += "\n\nTell me what you see (the leaf, stem or fruit symptom) for the matching advice."
            else:
                answer = f"**What to scout for at the {stage_label} stage**\n" + "\n".join(
                    f"- **{r.title}**: {r.text.split('. ')[0]}." for r in rows)
                answer += "\n\nWalk the field at least once a week and check about 10 hills in different parts of it."
            if live and live.get("humidity", 0) >= 85 and any(r.kind in ("pest", "disease") for r in rows):
                answer += (f"\n\nHumidity in {location} is {live['humidity']}% right now; warm, very humid weather "
                           "favours fungal diseases and plant hoppers.")
            cites = [Citation(source=src.strip(), record_type="practice", confidence=1.0, excerpt=r.title)
                     for r in rows for src in r.source.split(";")]
            if live:
                cites.append(Citation(source="Open-Meteo current conditions", record_type="live", confidence=1.0,
                                      excerpt=f"{location} at {live['timestamp']}"))
            if lang == "ml":
                answer = "(ഈ വിവരം ഇപ്പോൾ ഇംഗ്ലീഷിൽ മാത്രം. സംശയമുണ്ടെങ്കിൽ കൃഷിഭവനിൽ ചോദിക്കുക.)\n\n" + answer
            follow = ([f"What should I watch for at the {stage_label} stage?"] if hits and stage else []) + \
                     [f"How much water {'do' if crop == 'vegetables' else 'does'} my {crop_name} need this week?",
                      "What fertiliser should I apply?"]
            return AgentResponse(answer=answer, confidence=1.0, agent_type="practices", reasoning_steps=[],
                                 citations=[asdict(c) for c in cites], ml_prediction=None, recommendations=[],
                                 follow_up_questions=[f for f in follow if f.lower() != q_low][:3])

        # Step 3: Search knowledge base
        kb_results = self.kb.search(user_query, top_k=3)
        citations = []
        for doc, score in kb_results:
            citations.append(Citation(
                source=doc.get("source", doc.get("type", "Knowledge Base")),
                record_type=doc.get("type", ""),
                confidence=score,
                excerpt=doc.get("text", "")[:200]
            ))

        if live:
            citations.insert(0, Citation(source="Open-Meteo current conditions", record_type="live",
                                         confidence=1.0, excerpt=f"{location} at {live['timestamp']}"))
        if forecast:
            citations.insert(0, Citation(source="Post-processed GFS/ECMWF/ICON forecast", record_type="live",
                                         confidence=1.0, excerpt=f"{location}, issued {forecast['issued']}; "
                                                                 "verification in /api/research/results"))

        # Step 4: Route to appropriate agent
        answer = ""
        needs = {AgentType.WEATHER: ["temperature", "humidity", "wind", "rainfall"], AgentType.IRRIGATION: ["soil_moisture"]}
        missing = [k for k in needs.get(intent, []) if params.get(k) is None]
        if missing:
            return AgentResponse(
                answer=f"Live data for {location} is unavailable right now ({live_error or 'no value returned'}), "
                       f"so I won't guess. Please tell me the current {', '.join(m.replace('_', ' ') for m in missing)} or try again later.",
                confidence=0.0, agent_type=intent.value, reasoning_steps=[], citations=[asdict(c) for c in citations],
                ml_prediction=None, recommendations=[], follow_up_questions=self._generate_follow_ups(intent, params))
        reasoning_steps = []
        recommendations = []
        ml_prediction = None

        if intent == AgentType.CROP_HEALTH and any(w in q_low for w in SYMPTOM_WORDS):
            words = [w for w in SYMPTOM_WORDS if w in q_low]
            rows = [r for r in PRACTICES[PRACTICES.crop == crop].itertuples()
                    if any(w in (r.text + " " + str(r.keywords)).lower() for w in words)][:4]
            answer = (f"I can't tell the cause from a description alone. In {crop_name}, " +
                      (f"these problems show that sign:\n" + "\n".join(f"- **{r.title}**: {r.text.split('. ')[0]}." for r in rows)
                       if rows else "that sign has several possible causes (nutrition, water, pests or disease).") +
                      ("\n\nTake a clear photo in Leaf check (rice), " if crop == "rice" else "\n\n") +
                      "and show a sample to your Krishi Bhavan before spraying anything.")
            if lang == "ml":
                answer = "(ഈ വിവരം ഇപ്പോൾ ഇംഗ്ലീഷിൽ മാത്രം. സംശയമുണ്ടെങ്കിൽ കൃഷിഭവനിൽ ചോദിക്കുക.)\n\n" + answer
            cites = [Citation(source=src.strip(), record_type="practice", confidence=1.0, excerpt=r.title)
                     for r in rows for src in r.source.split(";")]
            return AgentResponse(answer=answer, confidence=0.5 if rows else 0.0, agent_type="crop_health", reasoning_steps=[],
                                 citations=[asdict(c) for c in cites], ml_prediction=None, recommendations=[],
                                 follow_up_questions=EXAMPLES_BY_CROP[crop][:3])

        if intent == AgentType.CROP_HEALTH:
            crop = params.get("crop", "rice")
            stage = params.get("stage", "Vegetative")
            result = crop_agent.analyze(
                crop=crop,
                stage=stage,
                temp=params.get("temperature"),
                soil_moisture=params.get("soil_moisture"),
                rainfall=params.get("rainfall")
            )

            answer = f"**Crop Health Assessment for {crop.title()}**\n\n"
            status = {"Healthy": "No weather stress against this stage's thresholds right now"}.get(result['health_status'], result['health_status'])
            answer += f"**Weather stress check**: {status}\n\n"

            if result['stress_indicators']:
                answer += "⚠️ **Stress Indicators**:\n"
                for si in result['stress_indicators']:
                    answer += f"- {si}\n"
                answer += "\n"

            if result['recommendations']:
                answer += "💡 **Recommendations**:\n"
                for rec in result['recommendations']:
                    answer += f"- {rec}\n"

            reasoning_steps = result['reasoning_steps']
            recommendations = result['recommendations']
            ml_prediction = result.get('ml_prediction')

        elif intent == AgentType.IRRIGATION:
            sm = params["soil_moisture"]
            result = irrigation_agent.recommend(
                crop=crop,
                soil_moisture=sm,
                recent_rainfall=params.get("rainfall", 0),
                forecast_rain=params.get("forecast_rain", False)
            )

            answer = f"**Water for your {crop_name} in {location}, next six days**\n\n"
            recommendations = []
            try:
                wb = nwp_advisory.water_balance(location, params.get("season"), params.get("sowing_date"),
                                                crop=crop, variety_days=variety_days)
                days = [d for d in wb["days"] if d["etc"] is not None]
                use = sum(d["etc"] for d in days)
                rain = sum(d["rain_p50"] or 0 for d in days)
                short = sum(d["deficit"] or 0 for d in days)
                answer += (f"The crop will use about **{use:.0f} mm** of water (FAO-56 crop coefficient x reference "
                           f"evapotranspiration), and the most likely rain is **{rain:.0f} mm**. After counting 80% of rain "
                           f"as effective, the field is short by about **{short:.0f} mm**"
                           + (", plus percolation losses of roughly 1.5 mm/day on clay to 6 mm/day on sandy loam.\n\n"
                              if crop == "rice" else ".\n\n"))
                wet = [d["date"][5:] for d in days if (d["deficit"] or 0) == 0]
                if short < 5:
                    recommendations.append("Rain should cover crop water use this week; " +
                                           ("keep the usual standing water and hold extra irrigation." if crop == "rice"
                                            else "hold extra irrigation unless the soil dries out."))
                elif crop == "rice":
                    recommendations.append(f"Plan to replace about {short:.0f} mm plus percolation over the week "
                                           f"({short * 10:.0f} m3 per hectare), keeping 2-5 cm standing water.")
                else:
                    recommendations.append(f"Plan to replace about {short:.0f} mm over the week ({short * 10:.0f} m3 per "
                                           "hectare, about 1 litre per square metre per mm), in the evening or by drip.")
                if wet:
                    recommendations.append(f"Rain is likely to cover crop use on {', '.join(wet)}; irrigate around those days rather than just before them.")
                if forecast and forecast["days"] and 1 - forecast["days"][0]["hazards"].get("dry_day", 1) >= 0.6:
                    recommendations.insert(0, f"Rain is likely tomorrow ({1 - forecast['days'][0]['hazards']['dry_day']:.0%} chance): "
                                              + ("if the field still has standing water, wait for the rain instead of irrigating today."
                                                 if crop == "rice" else "hold irrigation today unless the soil is already dry."))
                if wb.get("recent_rain"):
                    rr = wb["recent_rain"]
                    answer += (f"Rain measured at {rr['station']} ({rr['km']} km away) in the last {len(rr['days'])} days: "
                               f"**{rr['total_mm']} mm**.\n\n")
            except Exception as e:  # water balance is best-effort; say so rather than guess
                answer += f"The weekly water balance is unavailable right now ({e}).\n\n"
            answer += f"Top-soil moisture now (model, 0-1 cm): {sm:.0f}%.\n\n"
            if recommendations:
                answer += "**What to do**:\n" + "".join(f"- {r}\n" for r in recommendations)
            if forecast and forecast.get("alerts"):
                answer += "".join(f"\n**Dry spell ahead**: {a['text']}\n" for a in forecast["alerts"])
            reasoning_steps = result['reasoning_steps']
            citations.append(Citation(source="FAO-56 water balance (Open-Meteo ET0)", record_type="live", confidence=1.0,
                                      excerpt=f"{location}, days 1-6"))

        elif intent == AgentType.WEATHER:
            result = weather_agent.analyze_conditions(
                temp=params["temperature"],
                humidity=params["humidity"],
                wind=params["wind"],
                rainfall=params["rainfall"],
                crop=crop
            )

            answer = f"**Weather for your {crop_name} — {location}**\n\n"
            answer += f"🌡️ **Temperature**: {result['temperature']}°C\n"
            answer += f"💨 **Wind**: {result['wind']} km/h\n"
            answer += f"🌧️ **Rainfall**: {result['rainfall']} mm\n"
            answer += f"📊 **Overall**: {result['overall_status']}\n\n"

            if result['alerts']:
                answer += "🚨 **Alerts**:\n"
                for alert in result['alerts']:
                    answer += f"- [{alert['severity'].upper()}] {alert['message']}\n"
                answer += "\n"

            if result['recommendations']:
                answer += "💡 **Recommendations**:\n"
                for rec in result['recommendations']:
                    answer += f"- {rec}\n"

            if forecast and forecast["days"]:
                answer += "\n📅 **Coming days (post-processed forecast: median and hazard probabilities)**:\n"
                for d in forecast["days"]:
                    q, h = d["quantiles"], d["hazards"]
                    if not q:
                        continue
                    answer += (f"- {d['date']}: Tmax {q['tmax']['p50']:.1f}°C, rain {q['precip']['p50']:.1f} mm · "
                               f"chance of rain 35.5 mm+ {_pct(h.get('rain_35', 0))}, heat 35°C+ {_pct(h.get('heat_35', 0))}\n")
                    recommendations += d["advice"]
                recommendations += [a["text"] for a in forecast.get("alerts", [])]

            reasoning_steps = result['reasoning_steps']
            recommendations = result['recommendations'] + recommendations

        else:
            # No reliable source for this question: say so instead of listing loosely matching table rows
            answer = f"I don't have a reliable answer to that question.\n\n{capabilities(crop)}"
            citations = [c for c in citations if c.record_type == "live"]
            kb_results = []

        # Generate follow-up questions
        follow_ups = EXAMPLES_BY_CROP[crop] if intent == AgentType.GENERAL else self._generate_follow_ups(intent, params)

        # Confidence = mean retrieval score of the knowledge-base matches (0 when nothing matched)
        confidence = float(np.mean([s for _, s in kb_results[:3]])) if kb_results else 0.0

        return AgentResponse(
            answer=answer,
            confidence=confidence,
            agent_type=intent.value,
            reasoning_steps=reasoning_steps,
            citations=[asdict(c) for c in citations],
            ml_prediction=ml_prediction,
            recommendations=recommendations,
            follow_up_questions=follow_ups
        )

    def _location(self, query: str, given: Optional[str]) -> str:
        names = nwp_advisory.locations()
        if given in names:
            return given
        q = query.lower().replace("mannarkkad", "mannarkad")
        return next((n for n in names if n.lower() in q), "Palakkad")

    def _live_data(self, location: str, intent: "AgentType", crop="rice", season=None, sowing_date=None, variety_days=None):
        """Current conditions and (for weather/irrigation) the crop's 6-day forecast; errors are reported, not hidden."""
        if intent not in (AgentType.WEATHER, AgentType.IRRIGATION, AgentType.CROP_HEALTH):
            return None, None, None
        live = forecast = err = None
        try:
            live = nwp_advisory.current(location)
            if intent in (AgentType.WEATHER, AgentType.IRRIGATION):
                forecast = nwp_advisory.forecast(location, season, sowing_date, crop=crop, variety_days=variety_days)
        except Exception as e:  # network or model files missing
            err = str(e)
        return live, forecast, err

    def _generate_follow_ups(self, intent: AgentType, params: Dict) -> List[str]:
        """Generate contextual follow-up questions"""
        follow_ups = []

        crop = params.get("crop", "rice")

        if intent == AgentType.CROP_HEALTH:
            follow_ups = [
                f"What are the common diseases affecting {crop}?",
                "How can I improve soil health?",
                "When should I apply fertilizer?"
            ]
        elif intent == AgentType.IRRIGATION:
            follow_ups = ([
                "How much standing water should I keep at each stage?",
                "What should I watch for at this stage?",
            ] if crop == "rice" else EXAMPLES_BY_CROP.get(crop, [])[1:3]) + ["What is the weather forecast this week?"]
        elif intent == AgentType.WEATHER:
            follow_ups = [
                "What crops are best suited for current weather?",
                "How can I protect crops from heat stress?",
                "When is the best time to spray pesticides?"
            ]
        else:
            follow_ups = [
                "What is the current crop health status?",
                "When should I irrigate?",
                "What weather alerts are active?"
            ]

        return follow_ups


# ==================== API FUNCTIONS ====================

# Global coordinator instance
_coordinator = None

def get_coordinator() -> AgriAdvisorCoordinator:
    """Get or create the coordinator singleton"""
    global _coordinator
    if _coordinator is None:
        _coordinator = AgriAdvisorCoordinator()
    return _coordinator


def query_agent(query: str, context: Dict = None) -> Dict:
    """
    Main API function to query the AI agent.

    Args:
        query: Natural language question
        context: Optional context dict with current conditions

    Returns:
        Dict with answer, reasoning, citations, recommendations
    """
    coordinator = get_coordinator()
    response = coordinator.query(query, context)
    return asdict(response)


# ==================== TEST ====================

if __name__ == "__main__":
    # Test the agent
    print("🤖 Testing AI Advisory Agent...")

    # Test crop health query
    result = query_agent(
        "My rice crop is at vegetative stage. Temperature is 35°C and soil moisture is 25%. Is it stressed?",
        {"location": "Palakkad"}
    )

    print("\n" + "=" * 60)
    print("QUERY: Rice crop health at 35°C")
    print("=" * 60)
    print(f"\n{result['answer']}")
    print(f"\n🔍 Confidence: {result['confidence']:.1%}")
    print(f"🤖 Agent: {result['agent_type']}")

    if result['reasoning_steps']:
        print("\n📝 Reasoning Chain:")
        for step in result['reasoning_steps']:
            print(f"  Step {step['step_number']}: {step['thought']}")

    if result['citations']:
        print("\n📚 Citations:")
        for cite in result['citations'][:2]:
            print(f"  - {cite['source']}: {cite['excerpt'][:80]}...")

    print("\n✅ Agent test complete!")
