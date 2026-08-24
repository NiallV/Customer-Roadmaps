"""Small offline evaluation harness for capability-to-initiative matching."""

from __future__ import annotations

from pathlib import Path
from typing import List

import yaml

from roadmap.mapping import build_initiative_index, build_suggestion_queue
from roadmap.models import Capability, Initiative

_LABELS_PATH = Path(__file__).parent.parent.parent / "tests" / "eval" / "labelled_mappings.yaml"


def evaluate_fixture(capabilities: List[Capability], initiatives: List[Initiative]) -> dict:
    """Score deterministic links and suggestions against hand-labelled pairs."""
    with _LABELS_PATH.open(encoding="utf-8") as fh:
        labels = yaml.safe_load(fh)

    resolved = build_initiative_index(capabilities, initiatives)
    predicted = {
        (initiative_id, capability_id)
        for initiative_id, mapping in resolved.items()
        for capability_id in mapping.capability_ids
    }
    predicted.update(
        (suggestion.initiative_id, suggestion.capability_id)
        for suggestion in build_suggestion_queue(capabilities, initiatives)
    )

    positives = {
        (item["initiative_id"], item["capability_id"])
        for item in labels.get("pairs", [])
        if item["correct"]
    }
    negatives = {
        (item["initiative_id"], item["capability_id"])
        for item in labels.get("pairs", [])
        if not item["correct"]
    }
    true_positives = len(predicted & positives)
    false_positives = len(predicted & negatives)
    false_negatives = len(positives - predicted)
    unsuggested = {
        item["initiative_id"]
        for item in labels.get("expected_unsuggested", [])
    }
    correctly_unsuggested = len(unsuggested - {i for i, _ in predicted})

    return {
        "precision": true_positives / max(true_positives + false_positives, 1),
        "recall": true_positives / max(len(positives), 1),
        "correctly_unsuggested": correctly_unsuggested,
    }


def format_evaluation(result: dict) -> str:
    return (
        "\nMatcher evaluation\n"
        f"Precision: {result['precision']:.2%}\n"
        f"Recall: {result['recall']:.2%}\n"
        f"Correctly left unsuggested: {result['correctly_unsuggested']}\n"
    )
