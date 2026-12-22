"""Classify a failed train using only ordered subset checks."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .models import Job


class IsolationInconclusive(Exception):
    """The available evidence cannot support attribution to specific jobs."""


@dataclass(slots=True)
class IsolationResult:
    singles: list[Job]
    conflict_sets: list[list[Job]]
    survivors: list[Job]


def isolate_failures(
    jobs: Sequence[Job], passes: Callable[[Sequence[Job]], bool]
) -> IsolationResult:
    """Classify one known failure. Survivors still require a fresh combined check."""
    if not jobs:
        raise ValueError("cannot isolate an empty train")

    cache: dict[tuple[int, ...], bool] = {}
    singles: list[Job] = []
    conflicts: list[list[Job]] = []

    def probe(subset: Sequence[Job]) -> bool:
        # Slicing and removal preserve the original merge order throughout.
        key = tuple(job.id for job in subset)
        if key not in cache:
            cache[key] = passes(subset)
        return cache[key]

    def minimize(subset: Sequence[Job]) -> None:
        if probe(subset):
            raise IsolationInconclusive(
                "train gate failure did not reproduce when the full "
                "subset was re-assembled (flaky gate?)"
            )
        minimal = list(subset)
        for job in subset:
            if len(minimal) == 1:
                break
            reduced = [item for item in minimal if item.id != job.id]
            if not probe(reduced):
                minimal = reduced

        # An individual failure invalidates joint attribution. Other jobs
        # return to the train, where any remaining conflict can surface again.
        individual = [job for job in minimal if not probe([job])]
        if individual:
            singles.extend(individual)
        else:
            conflicts.append(minimal)

    def descend(subset: Sequence[Job]) -> None:
        if len(subset) == 1:
            singles.append(subset[0])
            return
        # Only a small original train stops after the first failing job.
        if len(jobs) <= 3:
            for job in subset:
                if not probe([job]):
                    singles.append(job)
                    return
            minimize(subset)
            return

        mid = len(subset) // 2
        failing = [half for half in (subset[:mid], subset[mid:]) if not probe(half)]
        if not failing:
            minimize(subset)
        for half in failing:
            descend(half)

    descend(jobs)
    excluded = {job.id for job in singles}
    excluded.update(job.id for group in conflicts for job in group)
    return IsolationResult(singles, conflicts, [job for job in jobs if job.id not in excluded])
