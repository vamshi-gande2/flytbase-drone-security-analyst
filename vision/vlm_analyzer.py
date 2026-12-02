"""Modular Vision-Language Model (VLM) analyzer with simulated and optional BLIP backends."""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import BLIP_MODEL_ID, ENABLE_REAL_VLM

logger = logging.getLogger(__name__)

VLM_SELECTION_RATIONALE = (
    "BLIP (Bootstrapping Language-Image Pre-training, Salesforce/blip-image-captioning-base) was selected "
    "over CLIP for drone security frame analysis because CLIP is a dual-encoder contrastive model designed "
    "to score images against a fixed list of predefined text prompts, whereas BLIP is a generative "
    "encoder-decoder VLM that produces open-ended natural-language captions (e.g., identifying unexpected "
    "objects, vehicle colors, or activities without needing an exhaustive label set). "
    "To keep the prototype runnable on any standard laptop without mandatory multi-gigabyte model downloads, "
    "a deterministic SimulatedVLMAnalyzer runs by default and tags outputs with source='simulated_vlm', "
    "while BLIPCaptioningAnalyzer can be toggled on explicitly (source='blip_vlm')."
)


@dataclass
class VLMAnalysisResult:
    """Structured output returned by any VLM analyzer implementation."""

    description: str
    objects_detected: List[str]
    object_category: str
    object_attributes: Dict[str, Any]
    activity: str
    confidence: Optional[float]
    source: str
    is_real_model: bool
    model_name: str
    raw_caption: Optional[str] = None
    notes: str = ""


class BaseVLMAnalyzer(ABC):
    """Abstract interface for modular video-frame VLM analyzers."""

    source_name: str = "base_vlm"
    is_real_model: bool = False

    @abstractmethod
    def analyze_frame(
        self,
        frame_text: str,
        location: str,
        timestamp: str,
        image_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> VLMAnalysisResult:
        """Analyze a simulated or real video frame and extract structured security context."""


def extract_structured_entities(text: str, location: str) -> Dict[str, Any]:
    """Extract object category, attributes, activity, and object tags from a frame caption."""
    lower = text.lower()
    attributes: Dict[str, Any] = {}
    objects: List[str] = []

    colors = ["blue", "red", "white", "black", "silver", "gray", "grey", "green", "yellow"]
    matched_color = next((c for c in colors if re.search(rf"\b{c}\b", lower)), None)
    if matched_color:
        attributes["color"] = matched_color

    vehicle_keywords = [
        ("ford f150", "Ford F150", "pickup truck"),
        ("ford pickup", "Ford Pickup", "pickup truck"),
        ("pickup truck", "Pickup Truck", "pickup truck"),
        ("pickup", "Pickup Truck", "pickup truck"),
        ("delivery van", "Delivery Van", "van"),
        ("van", "Van", "van"),
        ("truck", "Truck", "truck"),
        ("sedan", "Sedan", "car"),
        ("suv", "SUV", "suv"),
        ("car", "Car", "car"),
        ("vehicle", "Vehicle", "vehicle"),
    ]
    matched_vehicle = next((item for item in vehicle_keywords if item[0] in lower), None)

    person_keywords = ["person", "individual", "intruder", "pedestrian", "worker", "man", "woman", "guard"]
    matched_person = any(re.search(rf"\b{p}\b", lower) for p in person_keywords)

    if matched_vehicle:
        object_category = "vehicle"
        attributes["make_model"] = matched_vehicle[1]
        attributes["vehicle_type"] = matched_vehicle[2]
        label = f"{matched_color} {matched_vehicle[1]}".strip() if matched_color else matched_vehicle[1]
        objects.append(label)
        if "truck" in matched_vehicle[2] or "pickup" in matched_vehicle[2]:
            objects.append("truck")
        objects.append("vehicle")
    elif matched_person:
        object_category = "person"
        objects.append("person")
        if "vest" in lower or "uniform" in lower:
            attributes["attire"] = "high-visibility gear"
        elif "dark" in lower or "hood" in lower:
            attributes["attire"] = "dark clothing"
    else:
        object_category = "none"

    if "enter" in lower or "arriving" in lower or "entered" in lower:
        if "restricted" in location.lower() or "restricted" in lower:
            activity = "restricted_entry"
        else:
            activity = "entering"
    elif "loiter" in lower or "lingering" in lower or "standing" in lower or "waiting" in lower:
        activity = "loitering"
    elif "exit" in lower or "leaving" in lower or "depart" in lower:
        activity = "exiting"
    elif "climb" in lower or "breach" in lower or "intrusion" in lower or "forced" in lower:
        activity = "intrusion"
    elif "walk" in lower or "moving" in lower or "pacing" in lower:
        activity = "walking"
    elif "parked" in lower or "stationary" in lower:
        activity = "parked"
    else:
        activity = "patrol_observation"

    return {
        "object_category": object_category,
        "object_attributes": attributes,
        "objects_detected": list(dict.fromkeys(objects)),
        "activity": activity,
    }


class SimulatedVLMAnalyzer(BaseVLMAnalyzer):
    """Fast deterministic VLM demonstration backend (no large model download required)."""

    source_name = "simulated_vlm"
    is_real_model = False

    def analyze_frame(
        self,
        frame_text: str,
        location: str,
        timestamp: str,
        image_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> VLMAnalysisResult:
        meta = metadata or {}
        extracted = extract_structured_entities(frame_text, location)

        object_category = meta.get("object_category") or extracted["object_category"]
        attributes = {**extracted["object_attributes"], **meta.get("object_attributes", {})}
        objects = meta.get("objects_detected") or extracted["objects_detected"]
        activity = meta.get("activity") or extracted["activity"]
        confidence = meta.get("confidence")
        if confidence is None:
            confidence = 0.94 if object_category != "none" else 0.98

        description = frame_text.strip()
        if location.lower() not in description.lower():
            description = f"{description} near {location}"

        return VLMAnalysisResult(
            description=description,
            objects_detected=objects,
            object_category=object_category,
            object_attributes=attributes,
            activity=activity,
            confidence=round(float(confidence), 3),
            source=self.source_name,
            is_real_model=False,
            model_name="SimulatedVLM-RuleExtractor-v1",
            raw_caption=frame_text,
            notes="Simulated VLM output (deterministic demo mode; not generated by neural weights).",
        )


class BLIPCaptioningAnalyzer(BaseVLMAnalyzer):
    """Optional real Hugging Face BLIP image-captioning analyzer."""

    source_name = "blip_vlm"
    is_real_model = True

    def __init__(self, model_id: str = BLIP_MODEL_ID, allow_download: bool = False) -> None:
        self.model_id = model_id
        self.allow_download = allow_download
        self._processor: Any = None
        self._model: Any = None
        self._load_error: Optional[str] = None

    def _ensure_loaded(self) -> bool:
        if self._model is not None and self._processor is not None:
            return True
        if self._load_error is not None:
            return False
        try:
            from transformers import BlipForConditionalGeneration, BlipProcessor

            kwargs = {"local_files_only": not self.allow_download}
            self._processor = BlipProcessor.from_pretrained(self.model_id, **kwargs)
            self._model = BlipForConditionalGeneration.from_pretrained(self.model_id, **kwargs)
            return True
        except Exception as exc:
            self._load_error = str(exc)
            logger.warning("BLIP model could not be loaded (%s): %s", self.model_id, exc)
            return False

    def is_available(self) -> bool:
        return self._ensure_loaded()

    def get_status(self) -> Dict[str, Any]:
        loaded = self._model is not None
        return {
            "model_id": self.model_id,
            "loaded": loaded,
            "allow_download": self.allow_download,
            "error": self._load_error,
        }

    def analyze_frame(
        self,
        frame_text: str,
        location: str,
        timestamp: str,
        image_path: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> VLMAnalysisResult:
        if image_path and Path(image_path).exists() and self._ensure_loaded():
            from PIL import Image

            image = Image.open(image_path).convert("RGB")
            inputs = self._processor(images=image, return_tensors="pt")
            output_ids = self._model.generate(**inputs, max_new_tokens=40)
            caption = self._processor.decode(output_ids[0], skip_special_tokens=True).strip()
            extracted = extract_structured_entities(caption, location)
            return VLMAnalysisResult(
                description=f"[BLIP Prediction] {caption} (Location: {location})",
                objects_detected=extracted["objects_detected"],
                object_category=extracted["object_category"],
                object_attributes=extracted["object_attributes"],
                activity=extracted["activity"],
                confidence=None,  # BLIP greedy decoding does not emit calibrated per-object confidence
                source=self.source_name,
                is_real_model=True,
                model_name=self.model_id,
                raw_caption=caption,
                notes="Real Hugging Face BLIP model inference.",
            )

        # Safe fallback when real VLM is requested without cached weights or image file
        fallback = SimulatedVLMAnalyzer().analyze_frame(
            frame_text=frame_text,
            location=location,
            timestamp=timestamp,
            image_path=image_path,
            metadata=metadata,
        )
        reason = self._load_error or "No local BLIP weights cached or image_path missing."
        fallback.notes = (
            f"Fell back to SimulatedVLM because real BLIP model ({self.model_id}) "
            f"was unavailable ({reason})."
        )
        return fallback


def get_vlm_analyzer(use_real_vlm: Optional[bool] = None, allow_download: bool = False) -> BaseVLMAnalyzer:
    """Factory returning either SimulatedVLMAnalyzer or optional BLIPCaptioningAnalyzer."""
    real_mode = ENABLE_REAL_VLM if use_real_vlm is None else bool(use_real_vlm)
    if real_mode:
        return BLIPCaptioningAnalyzer(allow_download=allow_download)
    return SimulatedVLMAnalyzer()
