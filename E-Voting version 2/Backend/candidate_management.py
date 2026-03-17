"""
candidate_management.py

Candidate management module.
One class per operation. Each class does exactly one thing.

A Candidate is a person standing for election.
Candidates are assigned to positions inside polls.

Classes:
    CandidateStore       — shared JsonStore instance for this module
    CreateCandidate      — validates and inserts a new candidate
    GetAllCandidates     — returns every candidate
    GetCandidate         — returns one candidate by id
    UpdateCandidate      — edits allowed fields on an existing candidate
    DeactivateCandidate  — marks a candidate inactive (not if in open poll)
    SearchCandidates     — searches candidates by name, party, education, or age range
"""

import datetime
from Backend.storage import JsonStore


# ── Shared store ──────────────────────────────────────────────────────────────

class CandidateStore:
    """Single access point to the candidates table for all candidate operations."""
    _instance: JsonStore | None = None

    @classmethod
    def get(cls) -> JsonStore:
        if cls._instance is None:
            cls._instance = JsonStore("data/candidates.json")
        return cls._instance


# ── Constants ─────────────────────────────────────────────────────────────────

MIN_CANDIDATE_AGE        = 25
MAX_CANDIDATE_AGE        = 75
VALID_EDUCATION_LEVELS   = [
    "Bachelor's Degree",
    "Master's Degree",
    "PhD",
    "Doctorate",
]


# ── Invariants ────────────────────────────────────────────────────────────────

def _require_name_is_not_empty(full_name: str) -> None:
    if not full_name:
        raise ValueError("Candidate name cannot be empty.")


def _require_national_id_is_not_empty(national_id: str) -> None:
    if not national_id:
        raise ValueError("National ID cannot be empty.")


def _require_national_id_is_unique(national_id: str, candidate_store: JsonStore) -> None:
    if candidate_store.find_one(national_id=national_id) is not None:
        raise ValueError("A candidate with this National ID already exists.")


def _require_valid_date_of_birth(dob_str: str) -> datetime.datetime:
    """Parses the date string and returns the datetime. Raises ValueError if invalid."""
    try:
        return datetime.datetime.strptime(dob_str, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date of birth must be in YYYY-MM-DD format.")


def _require_candidate_age_is_within_bounds(age: int) -> None:
    if age < MIN_CANDIDATE_AGE:
        raise ValueError(
            f"Candidate must be at least {MIN_CANDIDATE_AGE} years old. Current age: {age}"
        )
    if age > MAX_CANDIDATE_AGE:
        raise ValueError(
            f"Candidate must not be older than {MAX_CANDIDATE_AGE}. Current age: {age}"
        )


def _require_no_criminal_record(has_criminal_record: bool) -> None:
    if has_criminal_record:
        raise ValueError("Candidates with criminal records are not eligible.")


def _require_valid_education_level(education: str) -> None:
    if education not in VALID_EDUCATION_LEVELS:
        raise ValueError(
            f"Invalid education level. Valid levels: {', '.join(VALID_EDUCATION_LEVELS)}"
        )


def _require_candidate_is_currently_active(candidate: dict) -> None:
    if not candidate["is_active"]:
        raise ValueError(f"Candidate '{candidate['full_name']}' is already inactive.")


def _require_candidate_is_not_in_an_open_poll(candidate_id: int, all_polls: list[dict]) -> None:
    for poll in all_polls:
        if poll["status"] != "open":
            continue
        for position in poll.get("positions", []):
            if candidate_id in position.get("candidate_ids", []):
                raise ValueError(
                    f"Cannot deactivate — candidate is assigned to open poll: '{poll['title']}'"
                )


# ── Operations ────────────────────────────────────────────────────────────────

class CreateCandidate:
    """Validates inputs and creates a new approved, active candidate."""

    def __init__(self, created_by: str) -> None:
        self._candidate_store = CandidateStore.get()
        self._created_by      = created_by

    def execute(
        self,
        full_name:           str,
        national_id:         str,
        date_of_birth:       str,
        gender:              str,
        education:           str,
        party:               str,
        manifesto:           str,
        address:             str,
        phone:               str,
        email:               str,
        has_criminal_record: bool,
        years_experience:    int,
    ) -> dict:
        _require_name_is_not_empty(full_name)
        _require_national_id_is_not_empty(national_id)
        _require_national_id_is_unique(national_id, self._candidate_store)
        _require_no_criminal_record(has_criminal_record)
        _require_valid_education_level(education)

        dob = _require_valid_date_of_birth(date_of_birth)
        age = (datetime.datetime.now() - dob).days // 365
        _require_candidate_age_is_within_bounds(age)

        new_candidate = {
            "full_name":           full_name,
            "national_id":         national_id,
            "date_of_birth":       date_of_birth,
            "age":                 age,
            "gender":              gender,
            "education":           education,
            "party":               party,
            "manifesto":           manifesto,
            "address":             address,
            "phone":               phone,
            "email":               email,
            "has_criminal_record": False,
            "years_experience":    years_experience,
            "is_active":           True,
            "is_approved":         True,
            "created_at":          str(datetime.datetime.now()),
            "created_by":          self._created_by,
        }
        return self._candidate_store.insert(new_candidate)


class GetAllCandidates:
    """Returns every candidate in the store."""

    def __init__(self) -> None:
        self._candidate_store = CandidateStore.get()

    def execute(self) -> list[dict]:
        return self._candidate_store.all()


class GetCandidate:
    """Returns a single candidate by id, or raises ValueError if not found."""

    def __init__(self) -> None:
        self._candidate_store = CandidateStore.get()

    def execute(self, candidate_id: int) -> dict:
        matching_candidate = self._candidate_store.find_one(id=candidate_id)
        if matching_candidate is None:
            raise ValueError(f"Candidate {candidate_id} not found.")
        return matching_candidate


class UpdateCandidate:
    """Edits allowed fields on an existing candidate."""

    EDITABLE_FIELDS = {
        "full_name", "party", "manifesto",
        "phone", "email", "address", "years_experience",
    }

    def __init__(self) -> None:
        self._candidate_store = CandidateStore.get()

    def execute(self, candidate_id: int, requested_changes: dict) -> dict:
        GetCandidate().execute(candidate_id)  # confirms it exists

        if "full_name" in requested_changes:
            _require_name_is_not_empty(requested_changes["full_name"])

        safe_changes = {
            field: value
            for field, value in requested_changes.items()
            if field in self.EDITABLE_FIELDS and value not in (None, "")
        }
        return self._candidate_store.update(candidate_id, safe_changes)


class DeactivateCandidate:
    """
    Marks a candidate as inactive so they can no longer be assigned to polls.
    Refuses if the candidate is currently assigned to an open poll.
    Requires a list of all current polls to check for active assignment.
    """

    def __init__(self, all_current_polls: list[dict]) -> None:
        self._candidate_store   = CandidateStore.get()
        self._all_current_polls = all_current_polls

    def execute(self, candidate_id: int) -> dict:
        candidate = GetCandidate().execute(candidate_id)
        _require_candidate_is_currently_active(candidate)
        _require_candidate_is_not_in_an_open_poll(candidate_id, self._all_current_polls)
        return self._candidate_store.update(candidate_id, {"is_active": False})


class SearchCandidates:
    """
    Searches candidates by a chosen field.
    Supported fields: "name", "party", "education", "age_range"
    """

    SUPPORTED_SEARCH_FIELDS = {"name", "party", "education", "age_range"}

    def __init__(self) -> None:
        self._candidate_store = CandidateStore.get()

    def execute(self, search_field: str, search_term: str = "", min_age: int = 0, max_age: int = 999) -> list[dict]:
        if search_field not in self.SUPPORTED_SEARCH_FIELDS:
            raise ValueError(
                f"Unknown search field '{search_field}'. "
                f"Choose from: {self.SUPPORTED_SEARCH_FIELDS}"
            )

        all_candidates = self._candidate_store.all()

        if search_field == "name":
            return [c for c in all_candidates if search_term.lower() in c["full_name"].lower()]

        if search_field == "party":
            return [c for c in all_candidates if search_term.lower() in c["party"].lower()]

        if search_field == "education":
            return [c for c in all_candidates if c["education"] == search_term]

        if search_field == "age_range":
            return [c for c in all_candidates if min_age <= c["age"] <= max_age]
