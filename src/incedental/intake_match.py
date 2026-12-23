"""Pure deterministic issue matching and applicability decisions."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

_KNOWN_CASE_INSENSITIVE_ECOSYSTEMS = frozenset({"cargo", "npm", "node", "python", "pypi"})
_PYTHON_SEPARATOR = re.compile(r"[-_.]+")
_REASON_ORDER = {
    "reference_match": 0,
    "strong_fingerprint": 1,
    "cached_evidence": 2,
    "partial_fingerprint": 3,
    "applicability_uncovered": 4,
    "reference_conflict": 5,
}


@dataclass(frozen=True, slots=True)
class ApplicabilityEvidence:
    """One recorded coordinate scope for an issue or guidance row."""

    applicability_id: str
    dependency_version: str | None
    dependency_revision: str | None
    version_independent: bool


@dataclass(frozen=True, slots=True)
class IssueCandidate:
    """A current issue plus the safe reasons it was considered."""

    issue_id: str
    reason_codes: tuple[str, ...]
    applicable: bool
    strong: bool
    referenced: bool = False

    @property
    def rank(self) -> int:
        corroboration = int(self.referenced) + int(self.strong) + int(self.applicable)
        return -corroboration


@dataclass(frozen=True, slots=True)
class MatchDecision:
    """The deterministic attachment decision before persistence."""

    issue_id: str | None
    pending_reason: str | None
    candidates: tuple[IssueCandidate, ...]


def normalize_coordinate(value: object) -> str | None:
    """Canonicalize a text coordinate without changing its case or punctuation."""
    if not isinstance(value, str):
        return None
    cleaned = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    return cleaned or None


def normalize_repository(value: object) -> str | None:
    """Return an exact lowercase GitHub owner/repository identity."""
    cleaned = normalize_coordinate(value)
    if cleaned is None or "\n" in cleaned or "\t" in cleaned:
        return None
    path = cleaned
    if cleaned.startswith("git@github.com:"):
        path = cleaned.removeprefix("git@github.com:")
    elif "://" in cleaned:
        try:
            parsed = urlsplit(cleaned)
            # Port validation is deferred until the property is read.
            _ = parsed.port
        except ValueError:
            return None
        if parsed.hostname is None or parsed.hostname.casefold() != "github.com":
            return None
        path = parsed.path
    path = path.strip("/").removesuffix(".git")
    parts = path.split("/")
    if len(parts) != 2 or not all(parts):
        return None
    return f"{parts[0].casefold()}/{parts[1].casefold()}"


def normalize_target(name: object, ecosystem: object) -> tuple[str | None, str | None]:
    """Normalize a package name only where ecosystem identity rules are known."""
    clean_name = normalize_coordinate(name)
    clean_ecosystem = normalize_coordinate(ecosystem)
    if clean_name is None:
        return (None, clean_ecosystem)
    ecosystem_key = clean_ecosystem.casefold() if clean_ecosystem is not None else None
    if ecosystem_key in {"python", "pypi"}:
        clean_name = _PYTHON_SEPARATOR.sub("-", clean_name).casefold()
    elif ecosystem_key in _KNOWN_CASE_INSENSITIVE_ECOSYSTEMS:
        clean_name = clean_name.casefold()
    return (clean_name, ecosystem_key)


def version_applies(
    *,
    supplied_version: str | None,
    supplied_revision: str | None,
    issue_version: str | None,
    issue_revision: str | None,
    applicability: Sequence[ApplicabilityEvidence],
) -> bool:
    """Require independent same-dimension coverage for version and revision."""
    clean_version = normalize_coordinate(supplied_version)
    clean_revision = normalize_coordinate(supplied_revision)
    has_coordinate = clean_version is not None or clean_revision is not None
    recorded = (
        (normalize_coordinate(issue_version), normalize_coordinate(issue_revision), False),
        *(
            (
                normalize_coordinate(evidence.dependency_version),
                normalize_coordinate(evidence.dependency_revision),
                evidence.version_independent,
            )
            for evidence in applicability
        ),
    )
    return any(
        (independent or (has_coordinate and clean_version == covered_version))
        and (clean_revision is None or clean_revision == covered_revision)
        for covered_version, covered_revision, independent in recorded
    )


def scope_applies(
    *,
    supplied_version: str | None,
    supplied_revision: str | None,
    covered_version: str | None,
    covered_revision: str | None,
    version_independent: bool,
) -> bool:
    """Match every constrained scope dimension without rejecting safe extras."""
    clean_supplied_version = normalize_coordinate(supplied_version)
    clean_supplied_revision = normalize_coordinate(supplied_revision)
    clean_covered_version = normalize_coordinate(covered_version)
    clean_covered_revision = normalize_coordinate(covered_revision)
    if (
        not version_independent
        and clean_covered_version is not None
        and clean_supplied_version != clean_covered_version
    ):
        return False
    if clean_covered_revision is not None:
        return clean_supplied_revision == clean_covered_revision
    return clean_covered_version is not None or version_independent


def diagnostic_codes_conflict(supplied: object, recorded: object) -> bool:
    """Compare optional diagnostic codes when both reports supply one."""
    supplied_code = normalize_coordinate(supplied)
    recorded_code = normalize_coordinate(recorded)
    return (
        supplied_code is not None and recorded_code is not None and supplied_code != recorded_code
    )


def technical_match(
    observation: Mapping[str, object], issue: Mapping[str, object]
) -> tuple[bool, bool]:
    """Return (strong, plausible) using target, operation, and structured diagnostics."""
    target = observation.get("target")
    target_map = target if isinstance(target, Mapping) else {}
    observation_target = normalize_target(target_map.get("name"), target_map.get("ecosystem"))
    issue_target = normalize_target(issue.get("target_name"), issue.get("target_ecosystem"))
    if observation_target[0] is None or observation_target != issue_target:
        return (False, False)

    operation = normalize_coordinate(observation.get("operation"))
    issue_operation = normalize_coordinate(issue.get("operation"))
    diagnostic = observation.get("diagnostic")
    diagnostic_map = diagnostic if isinstance(diagnostic, Mapping) else {}
    component = normalize_coordinate(diagnostic_map.get("component"))
    condition = normalize_coordinate(diagnostic_map.get("condition"))
    issue_component = normalize_coordinate(issue.get("diagnostic_component"))
    issue_condition = normalize_coordinate(issue.get("diagnostic_condition"))

    operation_equal = operation is not None and operation == issue_operation
    diagnostic_equal = (
        component is not None
        and condition is not None
        and component == issue_component
        and condition == issue_condition
    )
    code_conflict = diagnostic_codes_conflict(
        diagnostic_map.get("code"), issue.get("diagnostic_code")
    )
    strong = operation_equal and diagnostic_equal and not code_conflict
    plausible = strong or (
        not code_conflict
        and (
            (operation is None and diagnostic_equal)
            or (operation_equal and (component is None or condition is None))
        )
    )
    return (strong, plausible)


def has_dependency_coordinate(observation: Mapping[str, object]) -> bool:
    """Return whether the report supplies a version or revision coordinate."""
    return (
        normalize_coordinate(observation.get("dependency_version")) is not None
        or normalize_coordinate(observation.get("dependency_revision")) is not None
    )


def complete_distinct_evidence(observation: Mapping[str, object]) -> bool:
    """Return whether the report safely establishes a new canonical failure."""
    target = observation.get("target")
    target_map = target if isinstance(target, Mapping) else {}
    diagnostic = observation.get("diagnostic")
    diagnostic_map = diagnostic if isinstance(diagnostic, Mapping) else {}
    target_name, _ = normalize_target(target_map.get("name"), target_map.get("ecosystem"))
    return all(
        (
            target_name,
            normalize_coordinate(observation.get("operation")),
            normalize_coordinate(diagnostic_map.get("component")),
            normalize_coordinate(diagnostic_map.get("condition")),
        )
    ) and has_dependency_coordinate(observation)


def ordered_candidates(candidates: Sequence[IssueCandidate]) -> tuple[IssueCandidate, ...]:
    """Deduplicate candidates, merge safe reasons, and order deterministically."""
    merged: dict[str, IssueCandidate] = {}
    for candidate in candidates:
        previous = merged.get(candidate.issue_id)
        if previous is None:
            merged[candidate.issue_id] = candidate
            continue
        reasons = tuple(
            sorted(
                {*previous.reason_codes, *candidate.reason_codes},
                key=lambda reason: (_REASON_ORDER.get(reason, 99), reason),
            )
        )
        merged[candidate.issue_id] = IssueCandidate(
            issue_id=candidate.issue_id,
            reason_codes=reasons,
            applicable=previous.applicable or candidate.applicable,
            strong=previous.strong or candidate.strong,
            referenced=previous.referenced or candidate.referenced,
        )
    return tuple(
        sorted(merged.values(), key=lambda candidate: (candidate.rank, candidate.issue_id))
    )


def resolve_match(
    *,
    reference_supplied: bool,
    reference_candidates: Sequence[IssueCandidate],
    fingerprint_candidates: Sequence[IssueCandidate],
    reference_contradicted: bool,
    complete_evidence: bool,
    incomplete_reason: str,
) -> MatchDecision:
    """Apply the approved reference/fingerprint priority table."""
    candidates = ordered_candidates((*reference_candidates, *fingerprint_candidates))
    reference_ids = {candidate.issue_id for candidate in reference_candidates}
    strong_other = {
        candidate.issue_id
        for candidate in fingerprint_candidates
        if candidate.strong and candidate.issue_id not in reference_ids
    }
    if reference_supplied:
        if len(reference_ids) != 1 or reference_contradicted or strong_other:
            return MatchDecision(None, "unresolved_reference", candidates)
        referenced = next(
            candidate for candidate in candidates if candidate.issue_id in reference_ids
        )
        if referenced.applicable:
            return MatchDecision(referenced.issue_id, None, candidates)
        return MatchDecision(None, "uncertain_version", candidates)

    applicable_strong = tuple(
        candidate for candidate in candidates if candidate.strong and candidate.applicable
    )
    if len(applicable_strong) == 1:
        return MatchDecision(applicable_strong[0].issue_id, None, candidates)
    if len(applicable_strong) > 1:
        return MatchDecision(None, "ambiguous_match", candidates)
    if candidates:
        return MatchDecision(None, incomplete_reason, candidates)
    if complete_evidence:
        return MatchDecision(None, None, ())
    return MatchDecision(None, incomplete_reason, ())
