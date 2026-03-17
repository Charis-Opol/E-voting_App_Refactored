"""
voting_service.py

Voter authentication, registration, vote casting, and password management.
One class per operation. Each class does exactly one thing.

Classes:
    RegisterVoter       — validates and creates a new voter account
    AuthenticateVoter   — verifies voter card + password, returns voter or raises
    CastVote            — records a voter's choices for a poll
    ChangeVoterPassword — updates a voter's password after verifying the old one
    GetAllVotes         — returns every vote record
    GetVotesForPoll     — returns all votes cast in a specific poll
    GetVotesByVoter     — returns all votes cast by a specific voter
"""

import datetime
import hashlib
import random
import string

from Backend.storage import JsonStore
from Backend.voters_management import VoterStore, GetVoter, _require_voter_can_cast_a_vote


# ── Constants ─────────────────────────────────────────────────────────────────

MIN_VOTER_AGE           = 18
MIN_PASSWORD_LENGTH     = 6
VOTER_CARD_LENGTH       = 12


# ── Helpers ───────────────────────────────────────────────────────────────────

def _hash_password(plain_text: str) -> str:
    return hashlib.sha256(plain_text.encode()).hexdigest()


def _generate_voter_card_number() -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=VOTER_CARD_LENGTH))


def _votes_store() -> JsonStore:
    return JsonStore("data/votes.json")


# ── Invariants ────────────────────────────────────────────────────────────────

def _require_voter_age(dob_str: str) -> tuple[datetime.datetime, int]:
    """Parses DOB, checks minimum age. Returns (dob, age)."""
    try:
        dob = datetime.datetime.strptime(dob_str, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date of birth must be in YYYY-MM-DD format.")
    age = (datetime.datetime.now() - dob).days // 365
    if age < MIN_VOTER_AGE:
        raise ValueError(f"You must be at least {MIN_VOTER_AGE} years old to register.")
    return dob, age


def _require_national_id_is_unique(national_id: str) -> None:
    if VoterStore.get().find_one(national_id=national_id) is not None:
        raise ValueError("A voter with this National ID already exists.")


def _require_valid_gender(gender: str) -> None:
    if gender not in {"M", "F", "OTHER"}:
        raise ValueError("Gender must be M, F, or Other.")


def _require_password_length(plain_text: str) -> None:
    if len(plain_text) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")


def _require_passwords_match(password: str, confirm: str) -> None:
    if password != confirm:
        raise ValueError("Passwords do not match.")


def _require_voter_has_not_already_voted(voter: dict, poll_id: int) -> None:
    if poll_id in voter.get("has_voted_in", []):
        raise ValueError("You have already voted in this poll.")


def _require_poll_is_open_for_voter(poll: dict, voter: dict) -> None:
    if poll["status"] != "open":
        raise ValueError("This poll is not currently open for voting.")
    if voter["station_id"] not in poll["station_ids"]:
        raise ValueError("Your voting station is not assigned to this poll.")


# ── Operations ────────────────────────────────────────────────────────────────

class RegisterVoter:
    """
    Validates all inputs and creates a new unverified voter account.
    Returns the new voter record including the generated voter card number.
    """

    def __init__(self) -> None:
        self._voter_store = VoterStore.get()

    def execute(
        self,
        full_name:    str,
        national_id:  str,
        date_of_birth: str,
        gender:       str,
        address:      str,
        phone:        str,
        email:        str,
        password:     str,
        confirm_password: str,
        station_id:   int,
    ) -> dict:
        if not full_name:
            raise ValueError("Name cannot be empty.")
        _require_national_id_is_unique(national_id)
        _require_valid_gender(gender)
        _require_password_length(password)
        _require_passwords_match(password, confirm_password)

        _dob, age = _require_voter_age(date_of_birth)

        voter_card = _generate_voter_card_number()

        new_voter = {
            "full_name":          full_name,
            "national_id":        national_id,
            "date_of_birth":      date_of_birth,
            "age":                age,
            "gender":             gender,
            "address":            address,
            "phone":              phone,
            "email":              email,
            "password":           _hash_password(password),
            "voter_card_number":  voter_card,
            "station_id":         station_id,
            "is_verified":        False,
            "is_active":          True,
            "has_voted_in":       [],
            "registered_at":      str(datetime.datetime.now()),
            "role":               "voter",
        }
        return self._voter_store.insert(new_voter)


class AuthenticateVoter:
    """
    Verifies a voter card number and password combination.
    Returns the voter record on success, raises ValueError on failure.
    """

    def __init__(self) -> None:
        self._voter_store = VoterStore.get()

    def execute(self, voter_card_number: str, plain_text_password: str) -> dict:
        matched_voter = self._voter_store.find_one(voter_card_number=voter_card_number)

        if matched_voter is None or matched_voter["password"] != _hash_password(plain_text_password):
            raise ValueError("Invalid voter card number or password.")

        if not matched_voter["is_active"]:
            raise ValueError("This voter account has been deactivated.")

        if not matched_voter["is_verified"]:
            raise ValueError("Your registration has not been verified yet. Contact an admin.")

        return matched_voter


class CastVote:
    """
    Records a voter's selections for every position in a poll.

    vote_selections is a list of dicts:
        [{"position_id": int, "candidate_id": int | None, "abstained": bool}, ...]

    Returns the vote reference hash.
    """

    def __init__(self) -> None:
        self._voter_store = VoterStore.get()

    def execute(self, voter: dict, poll: dict, vote_selections: list[dict]) -> str:
        _require_voter_can_cast_a_vote(voter)
        _require_voter_has_not_already_voted(voter, poll["id"])
        _require_poll_is_open_for_voter(poll, voter)

        vote_timestamp = str(datetime.datetime.now())
        vote_hash = hashlib.sha256(
            f"{voter['id']}{poll['id']}{vote_timestamp}".encode()
        ).hexdigest()[:16]

        store = _votes_store()
        for selection in vote_selections:
            store.insert({
                "vote_id":      vote_hash + str(selection["position_id"]),
                "poll_id":      poll["id"],
                "position_id":  selection["position_id"],
                "candidate_id": selection.get("candidate_id"),
                "voter_id":     voter["id"],
                "station_id":   voter["station_id"],
                "timestamp":    vote_timestamp,
                "abstained":    selection["abstained"],
            })

        # Record that this voter has voted in this poll.
        updated_voted_in = voter.get("has_voted_in", []) + [poll["id"]]
        self._voter_store.update(voter["id"], {"has_voted_in": updated_voted_in})

        # Increment the poll's vote counter.
        from Backend.polls_management import PollStore
        PollStore.get().update(poll["id"], {"total_votes_cast": poll["total_votes_cast"] + 1})

        return vote_hash


class ChangeVoterPassword:
    """
    Updates a voter's password after verifying the current password is correct.
    Returns the updated voter record.
    """

    def __init__(self) -> None:
        self._voter_store = VoterStore.get()

    def execute(self, voter: dict, old_password: str, new_password: str, confirm_password: str) -> dict:
        if voter["password"] != _hash_password(old_password):
            raise ValueError("Incorrect current password.")
        _require_password_length(new_password)
        _require_passwords_match(new_password, confirm_password)

        new_hash = _hash_password(new_password)
        voter["password"] = new_hash  # keep in-memory object consistent
        return self._voter_store.update(voter["id"], {"password": new_hash})


class GetAllVotes:
    """Returns every vote record in the system."""

    def execute(self) -> list[dict]:
        return _votes_store().all()


class GetVotesForPoll:
    """Returns all votes cast in a specific poll."""

    def execute(self, poll_id: int) -> list[dict]:
        return _votes_store().find(poll_id=poll_id)


class GetVotesByVoter:
    """Returns all votes cast by a specific voter."""

    def execute(self, voter_id: int) -> list[dict]:
        return _votes_store().find(voter_id=voter_id)
