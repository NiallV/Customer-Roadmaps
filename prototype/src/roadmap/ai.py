"""
ai.py — Optional LLM / embedding layer.

Governing rule (architecture doc section 6):
  AI MAY propose, summarise and narrate — it may NEVER establish fact.
  Entitlements, dates and commitments always come from deterministic sources.

This module CANNOT write to entitlement or release structures.
See tests/test_ai_isolation.py which asserts that output entitlements are
byte-identical whether the AI layer is enabled or disabled.

Usage:
  - If OPENAI_API_KEY is set, uses the OpenAI Chat Completions API.
  - If no key is set, falls back to deterministic keyword/token-overlap
    scoring so the prototype runs fully offline (this is the DEFAULT in tests).

All external-facing methods accept and return plain Python strings or dicts —
no framework lock-in.
"""

from __future__ import annotations

import os
import re
from typing import List, Optional, Tuple

from roadmap.models import Capability, Initiative, RoadmapItem


# These words occur throughout Jira text and add no useful matching signal.
STANDARD_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "into", "is", "it", "of", "on", "or", "that", "the", "this", "to", "with",
}
# Product-wide terms are equally ubiquitous in this tax domain, so they are
# configurable separately from ordinary English stopwords.
DOMAIN_STOPWORDS = {"tax", "taxamo", "support", "service", "management"}

# ---------------------------------------------------------------------------
# Provider interface — swap this to use a different LLM
# ---------------------------------------------------------------------------

class _LLMProvider:
    """
    Thin wrapper around an LLM API.
    Returns None from all methods if no API key is available (offline mode).
    """

    def __init__(self) -> None:
        self._api_key: Optional[str] = os.environ.get("OPENAI_API_KEY")
        self._available: bool = bool(self._api_key)

    @property
    def available(self) -> bool:
        return self._available

    def complete(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        """
        Call the LLM and return the response text, or None if offline.
        Only called when self.available is True.
        """
        if not self._available:
            return None

        try:
            # Import only when needed so the prototype still imports cleanly
            # without the openai package installed.
            import openai  # type: ignore[import]

            client = openai.OpenAI(api_key=self._api_key)
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=400,
                temperature=0.3,
            )
            return response.choices[0].message.content.strip()
        except Exception as exc:
            # Gracefully degrade — never crash because the LLM is unavailable
            print(f"[ai.py] LLM call failed ({type(exc).__name__}); falling back to offline mode.")
            return None


# ---------------------------------------------------------------------------
# Main AI layer class
# ---------------------------------------------------------------------------

class SimilarityEngine:
    """
    The AI layer used by mapping.py and generate.py.

    Provides:
      - rank_capabilities_for_initiative()  — for the review/suggestion queue
      - generate_narrative()                 — optional customer-facing blurb
      - summarise_engagement_notes()         — extracts capability mentions from notes

    All methods return sensible defaults when offline (no API key).
    """

    def __init__(self) -> None:
        self._llm = _LLMProvider()

    @property
    def is_online(self) -> bool:
        """True if an API key is set and LLM calls may succeed."""
        return self._llm.available

    def rank_capabilities_for_initiative(
        self,
        initiative_summary: str,
        initiative_description: str,
        capabilities: List[Capability],
    ) -> List[Tuple[Capability, float, str]]:
        """
        Rank capabilities by relevance to an initiative.

        Returns [(Capability, score 0-1, rationale_string), ...] sorted descending.

        Online:  asks the LLM to rate each capability 0–10 and uses that as score.
        Offline: uses token-overlap scoring (same as mapping._keyword_rank).
        """
        if self._llm.available:
            return self._llm_rank(initiative_summary, initiative_description, capabilities)
        else:
            return self._keyword_rank(initiative_summary, initiative_description, capabilities)

    def generate_narrative(self, item: RoadmapItem, account_name: str) -> str:
        """
        Generate a 2–3 sentence customer-facing narrative for a roadmap item.

        Online:  LLM drafts narrative grounded in the item's summary and evidence.
        Offline: returns a deterministic template-filled string.

        IMPORTANT: This method does NOT modify item.evidence or item.quarter —
        only the narrative field is affected.
        """
        if self._llm.available:
            prompt = (
                f"You are a product manager writing a customer-facing roadmap update "
                f"for {account_name}.\n\n"
                f"Initiative: {item.summary}\n"
                f"Planned: {item.quarter}\n"
                f"Description: {item.description}\n\n"
                f"Write 2–3 concise sentences explaining the customer benefit. "
                f"Do NOT invent dates, commitments, or features not listed above. "
                f"Do NOT mention internal implementation details."
            )
            result = self._llm.complete(
                system_prompt="You write clear, honest product roadmap narratives.",
                user_prompt=prompt,
            )
            if result:
                return result

        # Offline fallback — deterministic template
        return (
            f"This initiative ({item.initiative_key}) advances your "
            f"{', '.join(item.capability_ids)} capabilities "
            f"and is planned for {item.quarter}. "
            f"It addresses: {item.summary}."
        )

    def summarise_engagement_notes(
        self,
        notes: List[dict],
        capabilities: List[Capability],
    ) -> dict:
        """
        Scan engagement notes and return a dict mapping capability_id → [note_ids]
        where those notes mention the capability (by name or synonym).

        Online:  LLM extracts capability mentions per note.
        Offline: simple keyword scan (capability name tokens vs note body).

        Returns: {"CAP-001": ["NOTE-001", "NOTE-003"], ...}
        """
        cap_to_notes: dict = {}

        for cap in capabilities:
            mentioned_in: List[str] = []
            cap_tokens = _tokenise(cap.name + " " + cap.description)

            for note in notes:
                note_tokens = _tokenise(note.get("Body", ""))
                if cap_tokens & note_tokens:
                    mentioned_in.append(note["Id"])

            if mentioned_in:
                cap_to_notes[cap.id] = mentioned_in

        return cap_to_notes

    # --- private methods ---

    def _keyword_rank(
        self,
        summary: str,
        description: str,
        capabilities: List[Capability],
    ) -> List[Tuple[Capability, float, str]]:
        """Token-overlap ranking — no API required."""
        init_tokens = _tokenise(summary + " " + description)
        results = []
        for cap in capabilities:
            cap_tokens = _tokenise(cap.name + " " + cap.description)
            overlap = init_tokens & cap_tokens
            score = len(overlap) / max(len(cap_tokens), 1)
            rationale = (
                f"Shared product concepts: {', '.join(sorted(overlap)[:5])}"
                if overlap else "No overlap."
            )
            results.append((cap, score, rationale))
        results.sort(key=lambda x: (-x[1], x[0].id))
        return [result for result in results if result[1] > 0]

    def _llm_rank(
        self,
        summary: str,
        description: str,
        capabilities: List[Capability],
    ) -> List[Tuple[Capability, float, str]]:
        """LLM-based ranking — requires API key."""
        cap_list = "\n".join(
            f"{i+1}. [{cap.id}] {cap.name}: {cap.description}"
            for i, cap in enumerate(capabilities)
        )
        prompt = (
            f"Initiative summary: {summary}\n"
            f"Initiative description: {description}\n\n"
            f"Capabilities:\n{cap_list}\n\n"
            f"Rate each capability 0–10 for relevance to the initiative. "
            f"Reply ONLY with lines in the format: CAP-NNN: <score> | <one-sentence rationale>"
        )
        response = self._llm.complete(
            system_prompt="You map product initiatives to product capabilities.",
            user_prompt=prompt,
        )
        if not response:
            return self._keyword_rank(summary, description, capabilities)

        # Parse the LLM response
        cap_index = {cap.id: cap for cap in capabilities}
        results = []
        for line in response.splitlines():
            m = re.match(r"(CAP-\d+):\s*(\d+(?:\.\d+)?)\s*\|\s*(.+)", line.strip())
            if m:
                cap_id, score_str, rationale = m.group(1), m.group(2), m.group(3)
                if cap_id in cap_index:
                    results.append((cap_index[cap_id], float(score_str) / 10.0, rationale))

        results.sort(key=lambda x: x[1], reverse=True)
        return results if results else self._keyword_rank(summary, description, capabilities)


# ---------------------------------------------------------------------------
# Module-level helper
# ---------------------------------------------------------------------------

def _tokenise(text: str) -> set:
    tokens = re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()
    return {
        t for t in tokens
        if len(t) > 2 and t not in STANDARD_STOPWORDS and t not in DOMAIN_STOPWORDS
    }


def get_engine() -> SimilarityEngine:
    """Return a SimilarityEngine instance (online or offline depending on env)."""
    return SimilarityEngine()
