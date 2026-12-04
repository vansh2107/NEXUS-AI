"""Mutation planner for selecting and organizing mutations."""

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nexus_ai.analysis.analyzer import TestAnalysisResult
from nexus_ai.analysis.models import (
    FindingConfidence,
    RelationshipType,
    SourceTestRelationship,
)
from nexus_ai.mutation.models import Mutation, MutationTestConfig


@dataclass
class MutationPlan:
    """Plan for mutation testing execution."""

    mutations: list[Mutation]
    selection_reasoning: dict[str, str] = field(default_factory=dict)
    excluded_mutations: list[Mutation] = field(default_factory=list)
    total_discovered: int = 0
    config_snapshot: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mutations": [m.to_dict() for m in self.mutations],
            "selection_reasoning": self.selection_reasoning,
            "excluded_mutations": [m.to_dict() for m in self.excluded_mutations],
            "total_discovered": self.total_discovered,
            "config_snapshot": self.config_snapshot,
        }


class MutationPlanner:
    """Plans mutation testing by selecting and organizing mutations."""

    def __init__(
        self,
        config: MutationTestConfig,
        project_root: Path,
        analysis_result: TestAnalysisResult | None = None,
    ):
        self.config = config
        self.project_root = project_root
        self.analysis_result = analysis_result
        self._random = random.Random(42)  # Deterministic seed

    def create_plan(self, all_mutations: list[Mutation]) -> MutationPlan:
        """Create a mutation testing plan from discovered mutations."""
        plan = MutationPlan(
            mutations=[],
            total_discovered=len(all_mutations),
            config_snapshot=self._config_snapshot(),
        )

        # Apply filters
        mutations = self._apply_filters(all_mutations, plan)

        # Apply test intelligence selection if available
        if self.analysis_result:
            mutations = self._apply_test_intelligence(mutations, plan)

        # Apply mutation limit
        if self.config.max_mutations and len(mutations) > self.config.max_mutations:
            excluded = mutations[self.config.max_mutations :]
            mutations = mutations[: self.config.max_mutations]
            plan.excluded_mutations.extend(excluded)
            for m in excluded:
                plan.selection_reasoning[m.mutation_id] = (
                    f"Exceeded max_mutations limit ({self.config.max_mutations})"
                )

        # Shuffle for reproducible ordering (deterministic)
        self._random.shuffle(mutations)

        plan.mutations = mutations
        return plan

    def _apply_filters(self, mutations: list[Mutation], plan: MutationPlan) -> list[Mutation]:
        """Apply basic filters to mutations."""
        filtered = []

        for mut in mutations:
            excluded = False
            reason = ""

            # Filter by exclude patterns
            for pattern in self.config.exclude_patterns:
                if pattern in mut.source_file or pattern in mut.operator:
                    excluded = True
                    reason = f"Matches exclude pattern: {pattern}"
                    break

            # Filter by operator list
            if not excluded and self.config.operators:
                if mut.operator not in self.config.operators:
                    excluded = True
                    reason = f"Operator not in allowed list: {mut.operator}"

            # Filter by source directories
            if not excluded and self.config.source_dirs:
                source_in_dirs = any(
                    mut.source_file.startswith(str(d)) for d in self.config.source_dirs
                )
                if not source_in_dirs:
                    excluded = True
                    reason = "Source file not in configured source directories"

            if excluded:
                plan.excluded_mutations.append(mut)
                plan.selection_reasoning[mut.mutation_id] = reason
            else:
                filtered.append(mut)
                plan.selection_reasoning[mut.mutation_id] = "Selected for testing"

        return filtered

    def _apply_test_intelligence(
        self, mutations: list[Mutation], plan: MutationPlan
    ) -> list[Mutation]:
        """Apply test intelligence to prioritize mutations."""
        if not self.analysis_result:
            return mutations

        # Build relationship map
        relationship_map: dict[str, list[SourceTestRelationship]] = {}
        for rel in self.analysis_result.relationships:
            if rel.source_module not in relationship_map:
                relationship_map[rel.source_module] = []
            relationship_map[rel.source_module].append(rel)

        # Score mutations based on test relationships
        scored_mutations = []
        for mut in mutations:
            score = self._score_mutation(mut, relationship_map)
            scored_mutations.append((score, mut))

        # Sort by score (higher = more important to test)
        scored_mutations.sort(key=lambda x: x[0], reverse=True)

        # Update reasoning
        for score, mut in scored_mutations:
            if mut.mutation_id in plan.selection_reasoning:
                plan.selection_reasoning[mut.mutation_id] += (
                    f" | Test intelligence score: {score:.2f}"
                )

        return [mut for _, mut in scored_mutations]

    def _score_mutation(
        self, mutation: Mutation, relationship_map: dict[str, list[SourceTestRelationship]]
    ) -> float:
        """Score a mutation based on test intelligence."""
        score = 1.0

        # Check if source module has confirmed test relationships
        source_module = self._file_to_module(mutation.source_file)
        relationships = relationship_map.get(source_module, [])

        if relationships:
            max_confidence = max(
                (self._confidence_to_float(r.confidence) for r in relationships),
                default=0.0,
            )
            if max_confidence > 0:
                score += max_confidence * 2.0

            # Check relationship type
            rel_types = {r.relationship_type for r in relationships}
            if RelationshipType.CONFIRMED in rel_types:
                score += 1.5
            elif RelationshipType.HEURISTIC in rel_types:
                score += 0.5

        # Prioritize certain operator categories
        if mutation.operator_category in ("AOR", "ROR", "COI"):
            score += 0.5

        return score

    def _file_to_module(self, file_path: str) -> str:
        """Convert file path to module name."""
        path = Path(file_path)
        if path.suffix == ".py":
            path = path.with_suffix("")
        parts = path.parts
        # Remove common prefixes
        clean_parts = [p for p in parts if p not in ("src", "tests", "test")]
        return ".".join(clean_parts) if clean_parts else str(path)

    def _confidence_to_float(self, confidence: FindingConfidence) -> float:
        """Convert confidence enum to float."""
        mapping = {
            FindingConfidence.CERTAIN: 1.0,
            FindingConfidence.HIGH: 0.8,
            FindingConfidence.MEDIUM: 0.5,
            FindingConfidence.LOW: 0.2,
        }
        return mapping.get(confidence, 0.0)

    def _config_snapshot(self) -> dict[str, Any]:
        """Create a snapshot of relevant config for reproducibility."""
        return {
            "timeout_seconds": self.config.timeout_seconds,
            "max_mutations": self.config.max_mutations,
            "exclude_patterns": self.config.exclude_patterns,
            "operators": self.config.operators,
            "baseline_timeout_seconds": self.config.baseline_timeout_seconds,
            "source_dirs": [str(d) for d in self.config.source_dirs],
        }


def create_mutation_plan(
    config: MutationTestConfig,
    project_root: Path,
    all_mutations: list[Mutation],
    analysis_result: TestAnalysisResult | None = None,
) -> MutationPlan:
    """Factory function to create a mutation plan."""
    planner = MutationPlanner(config, project_root, analysis_result)
    return planner.create_plan(all_mutations)
