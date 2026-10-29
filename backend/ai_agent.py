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

# Rice management knowledge (KAU Package of Practices, IRRI Rice Knowledge Bank): pests, diseases, nutrients, water
PRACTICES = pd.read_csv(DATA_DIR / "rice_practices.csv") if (DATA_DIR / "rice_practices.csv").exists() else pd.DataFrame()
STAGE_ALIASES = {"tillering": "Vegetative", "vegetative": "Vegetative", "germination": "Germination", "nursery": "Germination",
                 "flowering": "Flowering", "panicle": "Flowering", "grain filling": "GrainFilling", "grainfilling": "GrainFilling",
                 "milk": "GrainFilling", "maturity": "Maturity"}
WATCH_WORDS = ("watch for", "look for", "look out", "scout", "what pests", "which pests", "what diseases", "which diseases", "pests at", "risks at")


def _pct(p):
    """The quantile model resolves 5-95%; outside that range say so instead of printing its 2.5% / 97.5% tail values."""
    return "under 5%" if p <= 0.026 else "over 95%" if p >= 0.974 else f"{p:.0%}"


def practice_matches(query: str):
    """Practice rows whose keywords occur in the query, best first (ties kept, at most two)."""
    if PRACTICES.empty:
        return []
    q = query.lower()
    scored = []
    for r in PRACTICES.itertuples():
        score = sum(len(k) for k in r.keywords.split(";") if k and k in q)  # longer phrases are more specific
        if score:
            scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    return [r for sc, r in scored if sc == scored[0][0]][:2] if scored else []


GREETING = re.compile(r"^\s*(hi+|hello|hey|hai|namaskaram|namaste|good (morning|afternoon|evening)|thanks?( you)?|thank you|ok(ay)?)\W*$", re.I)
FOLLOW_UP = re.compile(r"\b(it|this|that|them|these|those|control|treat|prevent|manage|what about|and at|how about|spray)\b", re.I)
CAPABILITIES = ("I can help with:\n- this week's weather and hazard chances for your location\n- whether to irrigate, using the crop's "
                "water use against forecast rain\n- pests and diseases (plant hopper, stem borer, leaf folder, rice bug, gall midge, "
                "blast, sheath blight, bacterial blight, brown spot)\n- fertiliser, water levels, weeds, nursery and harvest timing\n"
                "- what to scout for at your crop's current stage")
EXAMPLES = ["Should I irrigate my rice this week?", "What should I watch for at this stage?", "How do I control stem borer?"]


def stage_watch(stage: str):
    if PRACTICES.empty or not stage:
        return []
    return [r for r in PRACTICES.itertuples() if r.kind in ("pest", "disease") and stage in r.stages.split(";")]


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
        crops = ["rice", "banana", "coconut", "sugarcane", "groundnut", "maize", "wheat"]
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

        # Step 1: Classify intent
        intent = self.classify_intent(user_query)

        # Step 2: Extract parameters from query
        params = self.extract_parameters(user_query)
        params.update({k: v for k, v in context.items() if v is not None})  # Merge with any provided context
        location = self._location(user_query, params.get("location"))
        live, forecast, live_error = self._live_data(location, intent)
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
                                 f"Hello. I answer questions about rice farming in {location} using today's forecast "
                                 f"and published crop guidance.\n\n{CAPABILITIES}",
                                 confidence=1.0, agent_type="greeting", reasoning_steps=[], citations=[], ml_prediction=None,
                                 recommendations=[], follow_up_questions=EXAMPLES)

        # Step 2b: management questions (pests, diseases, nutrients, water, heat sensitivity) answered from practices
        stage = STAGE_ALIASES.get(str(params.get("stage", "")).lower().replace("_", " "), params.get("stage"))
        q_low = user_query.lower()
        history = [h for h in (context.get("history") or []) if isinstance(h, str)][-6:]
        prev = history[-1].lower() if history else ""
        # memory: a stage named in a follow-up ("what about flowering?") replaces the stage for this answer
        named = next((v for k, v in STAGE_ALIASES.items() if k in q_low), None)
        if named:
            stage = named
        # "should I irrigate this week" needs live data; "what is the best irrigation method" is a practice question
        needs_live = any(w in q_low for w in ("should", "need", "this week", "today", "tomorrow", "now", "do i"))
        hits = practice_matches(user_query) if intent != AgentType.WEATHER and not (intent == AgentType.IRRIGATION and needs_live) else []
        # memory: short or pronoun follow-ups ("how do I control it?") inherit the topic of the previous question
        if not hits and prev and (FOLLOW_UP.search(user_query) or len(user_query.split()) <= 5) and intent != AgentType.WEATHER:
            hits = practice_matches(prev + " " + user_query)
        watch = bool(stage) and not hits and (any(w in q_low for w in WATCH_WORDS) or
                                              (named is not None and any(w in prev for w in WATCH_WORDS)))
        if hits or watch:
            rows = hits or stage_watch(stage)
            stage_label = "grain filling" if stage == "GrainFilling" else str(stage).lower()
            if hits:
                answer = "\n\n".join(f"**{r.title}**\n{r.text}" for r in rows)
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
            follow = ([f"What should I watch for at the {stage_label} stage?"] if hits and stage else []) + \
                     ["How much water does my crop need this week?", "What fertiliser should I apply?"]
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

        if intent == AgentType.CROP_HEALTH:
            crop = params.get("crop", "rice")
            stage = params.get("stage", "Vegetative")
            result = self.crop_agent.analyze(
                crop=crop,
                stage=stage,
                temp=params.get("temperature"),
                soil_moisture=params.get("soil_moisture"),
                rainfall=params.get("rainfall")
            )

            answer = f"**Crop Health Assessment for {crop.title()}**\n\n"
            answer += f"**Status against stage thresholds**: {result['health_status']}\n\n"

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
            crop = params.get("crop", "rice")
            sm = params["soil_moisture"]
            result = self.irrigation_agent.recommend(
                crop=crop,
                soil_moisture=sm,
                recent_rainfall=params.get("rainfall", 0),
                forecast_rain=params.get("forecast_rain", False)
            )

            answer = f"**Water for your rice in {location}, next six days**\n\n"
            recommendations = []
            try:
                wb = nwp_advisory.water_balance(location, params.get("season"), params.get("sowing_date"))
                days = [d for d in wb["days"] if d["etc"] is not None]
                use = sum(d["etc"] for d in days)
                rain = sum(d["rain_p50"] or 0 for d in days)
                short = sum(d["deficit"] or 0 for d in days)
                answer += (f"The crop will use about **{use:.0f} mm** of water (FAO-56 crop coefficient x reference "
                           f"evapotranspiration), and the most likely rain is **{rain:.0f} mm**. After counting 80% of rain "
                           f"as effective, the field is short by about **{short:.0f} mm**, plus percolation losses of roughly "
                           "1.5 mm/day on clay to 6 mm/day on sandy loam.\n\n")
                wet = [d["date"][5:] for d in days if (d["deficit"] or 0) == 0]
                if short < 5:
                    recommendations.append("Rain should cover crop water use this week; keep the usual standing water and hold extra irrigation.")
                else:
                    recommendations.append(f"Plan to replace about {short:.0f} mm plus percolation over the week "
                                           f"({short * 10:.0f} m3 per hectare), keeping 2-5 cm standing water.")
                if wet:
                    recommendations.append(f"Rain is likely to cover crop use on {', '.join(wet)}; irrigate around those days rather than just before them.")
            except Exception as e:  # water balance is best-effort; say so rather than guess
                answer += f"The weekly water balance is unavailable right now ({e}).\n\n"
            answer += f"Top-soil moisture now (model, 0-1 cm): {sm:.0f}%.\n\n"
            if recommendations:
                answer += "**What to do**:\n" + "".join(f"- {r}\n" for r in recommendations)
            reasoning_steps = result['reasoning_steps']
            citations.append(Citation(source="FAO-56 water balance (Open-Meteo ET0)", record_type="live", confidence=1.0,
                                      excerpt=f"{location}, days 1-6"))

        elif intent == AgentType.WEATHER:
            result = self.weather_agent.analyze_conditions(
                temp=params["temperature"],
                humidity=params["humidity"],
                wind=params["wind"],
                rainfall=params["rainfall"],
                crop=params.get("crop", "rice")
            )

            answer = f"**Weather Analysis — {location}**\n\n"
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

            reasoning_steps = result['reasoning_steps']
            recommendations = result['recommendations'] + recommendations

        else:
            # No reliable source for this question: say so instead of listing loosely matching table rows
            answer = f"I don't have a reliable answer to that question.\n\n{CAPABILITIES}"
            citations = [c for c in citations if c.record_type == "live"]
            kb_results = []

        # Generate follow-up questions
        follow_ups = EXAMPLES if intent == AgentType.GENERAL else self._generate_follow_ups(intent, params)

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

    def _live_data(self, location: str, intent: "AgentType"):
        """Current conditions and (for weather/irrigation) the 6-day forecast; errors are reported, not hidden."""
        if intent not in (AgentType.WEATHER, AgentType.IRRIGATION, AgentType.CROP_HEALTH):
            return None, None, None
        live = forecast = err = None
        try:
            live = nwp_advisory.current(location)
            if intent in (AgentType.WEATHER, AgentType.IRRIGATION):
                forecast = nwp_advisory.forecast(location)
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
            follow_ups = [
                "How much standing water should I keep at each stage?",
                "What should I watch for at this stage?",
                "What is the weather forecast this week?"
            ]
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
