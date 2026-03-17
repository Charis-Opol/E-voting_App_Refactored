"""
api.py

The single public interface between the frontend and all backend modules.

Design:
    - One class per domain (SRP).  Each class owns one section of operations.
    - ApiResult is a value object.  Every public method returns one.
    - _run() is a shared executor that catches backend exceptions.
    - VoteTallier is a private helper composed into the stats classes.
    - The frontend imports only this file and calls class methods.
      It never touches any other Backend module.

Classes:
    ApiResult           — immutable result value object (ok, data, message)
    AuthApi             — admin and voter login / logout / registration
    CandidateApi        — candidate CRUD and search
    StationApi          — station CRUD
    PositionApi         — position CRUD
    PollApi             — poll lifecycle, candidate assignment
    VoterAdminApi       — admin-side voter management
    AdminManagementApi  — admin account management
    VoterApi            — voter-side voting flow and profile
    StatsApi            — poll results, statistics, audit log
"""

from dataclasses import dataclass, field
from typing import Any

from Backend.admin_management    import (AuthenticateAdmin, CreateAdmin,
                                          GetAllAdmins, DeactivateAdmin)
from Backend.voters_management   import (GetAllVoters, VerifyVoter,
                                          VerifyAllVoters, DeactivateVoter, SearchVoters)
from Backend.candidate_management import (CreateCandidate, GetAllCandidates,
                                           UpdateCandidate, DeactivateCandidate,
                                           SearchCandidates, VALID_EDUCATION_LEVELS)
from Backend.station_management  import (CreateStation, GetAllStations, GetStation,
                                          UpdateStation, DeactivateStation,
                                          CountRegisteredVoters)
from Backend.position_management import (CreatePosition, GetAllPositions,
                                          UpdatePosition, DeactivatePosition)
from Backend.polls_management    import (CreatePoll, GetAllPolls, GetPoll,
                                          UpdatePoll, DeletePoll,
                                          OpenPoll, ClosePoll, AssignCandidates)
from Backend.voting_service      import (RegisterVoter, AuthenticateVoter, CastVote,
                                          ChangeVoterPassword, GetAllVotes,
                                          GetVotesForPoll, GetVotesByVoter)
from Backend.audits              import (LogAuditEntry, GetAllAuditEntries,
                                          GetRecentAuditEntries)


# ── Value object ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ApiResult:
    """
    Immutable result returned by every API method.

    ok      — True on success, False on any handled error.
    data    — the payload (list, dict, or scalar) the caller needs to render.
    message — a human-readable outcome suitable for display.
    """
    ok:      bool
    data:    Any   = field(default_factory=dict)
    message: str   = ""

    @staticmethod
    def success(data: Any = None, message: str = "") -> "ApiResult":
        return ApiResult(ok=True,  data=data if data is not None else {}, message=message)

    @staticmethod
    def failure(message: str) -> "ApiResult":
        return ApiResult(ok=False, data={}, message=message)


# ── Shared executor ───────────────────────────────────────────────────────────

def _run(fn, *args, **kwargs) -> ApiResult:
    """
    Calls fn(*args, **kwargs).
    Returns ApiResult.success with the return value, or ApiResult.failure
    with the error message if a ValueError or PermissionError is raised.
    """
    try:
        return ApiResult.success(fn(*args, **kwargs))
    except (ValueError, PermissionError) as e:
        return ApiResult.failure(str(e))


# ── Private composition helpers ───────────────────────────────────────────────

class _CandidateLookup:
    """Fetches and indexes all candidates by id.  Composed into multiple API classes."""

    def as_dict(self) -> dict[int, dict]:
        return {c["id"]: c for c in GetAllCandidates().execute()}


class _PollEnricher:
    """
    Attaches candidate_details to every position inside a poll dict.
    Composed into VoterApi and PollApi so the enrichment logic lives once.
    """

    def __init__(self) -> None:
        self._candidates = _CandidateLookup().as_dict()

    def enrich(self, poll: dict) -> dict:
        enriched = dict(poll)
        for pos in enriched["positions"]:
            pos["candidate_details"] = [
                self._candidates[cid]
                for cid in pos["candidate_ids"]
                if cid in self._candidates
            ]
        return enriched


class _VoteTallier:
    """
    Tallies votes per position from a flat list of vote records.
    Composed into PollApi and StatsApi so the counting logic lives once.
    """

    def tally(
        self,
        position: dict,
        votes: list[dict],
        candidates: dict[int, dict],
    ) -> dict:
        vote_counts   = {}
        abstain_count = 0
        total         = 0

        for v in votes:
            if v["position_id"] != position["position_id"]:
                continue
            total += 1
            if v["abstained"]:
                abstain_count += 1
            else:
                cid = v["candidate_id"]
                vote_counts[cid] = vote_counts.get(cid, 0) + 1

        ranking = [
            {
                "rank":      rank,
                "name":      candidates.get(cid, {}).get("full_name", "?"),
                "party":     candidates.get(cid, {}).get("party", "?"),
                "votes":     count,
                "pct":       round(count / total * 100, 1) if total > 0 else 0,
                "is_winner": rank <= position["max_winners"],
            }
            for rank, (cid, count) in enumerate(
                sorted(vote_counts.items(), key=lambda x: x[1], reverse=True), 1
            )
        ]

        return {
            "position_title": position["position_title"],
            "max_winners":    position["max_winners"],
            "ranking":        ranking,
            "abstain_count":  abstain_count,
            "abstain_pct":    round(abstain_count / total * 100, 1) if total > 0 else 0,
            "total_votes":    total,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# AUTH
# ═══════════════════════════════════════════════════════════════════════════════

class AuthApi:
    """Admin and voter authentication, logout, and voter self-registration."""

    def login_admin(self, username: str, password: str) -> ApiResult:
        result = _run(AuthenticateAdmin().execute, username, password)
        if result.ok:
            LogAuditEntry().execute("ADMIN_LOGIN", username, "Admin login successful")
            return ApiResult.success(result.data, f"Welcome, {result.data['full_name']}!")
        LogAuditEntry().execute("ADMIN_LOGIN_FAILED", username, result.message)
        return result

    def login_voter(self, voter_card: str, password: str) -> ApiResult:
        result = _run(AuthenticateVoter().execute, voter_card, password)
        if result.ok:
            LogAuditEntry().execute("LOGIN", voter_card, "Voter login successful")
            return ApiResult.success(result.data, f"Welcome, {result.data['full_name']}!")
        LogAuditEntry().execute("LOGIN_FAILED", voter_card, result.message)
        return result

    def logout_admin(self, username: str) -> ApiResult:
        LogAuditEntry().execute("LOGOUT", username, "Admin logged out")
        return ApiResult.success(message="Logged out.")

    def logout_voter(self, voter_card: str) -> ApiResult:
        LogAuditEntry().execute("LOGOUT", voter_card, "Voter logged out")
        return ApiResult.success(message="Logged out.")

    def register_voter(
        self,
        full_name: str, national_id: str, date_of_birth: str, gender: str,
        address: str, phone: str, email: str,
        password: str, confirm_password: str, station_id: int,
    ) -> ApiResult:
        result = _run(
            RegisterVoter().execute,
            full_name=full_name, national_id=national_id, date_of_birth=date_of_birth,
            gender=gender, address=address, phone=phone, email=email,
            password=password, confirm_password=confirm_password, station_id=station_id,
        )
        if result.ok:
            card = result.data["voter_card_number"]
            LogAuditEntry().execute("REGISTER", full_name, f"New voter registered with card: {card}")
            return ApiResult.success(result.data, f"Registration successful! Card: {card}")
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# CANDIDATES
# ═══════════════════════════════════════════════════════════════════════════════

class CandidateApi:
    """Candidate CRUD, search, and education-level lookup."""

    def get_education_levels(self) -> ApiResult:
        return ApiResult.success(VALID_EDUCATION_LEVELS)

    def get_all(self) -> ApiResult:
        return ApiResult.success(GetAllCandidates().execute())

    def create(
        self,
        created_by: str, full_name: str, national_id: str, date_of_birth: str,
        gender: str, education: str, party: str, manifesto: str,
        address: str, phone: str, email: str,
        has_criminal_record: bool, years_experience: int,
    ) -> ApiResult:
        result = _run(
            CreateCandidate(created_by).execute,
            full_name=full_name, national_id=national_id, date_of_birth=date_of_birth,
            gender=gender, education=education, party=party, manifesto=manifesto,
            address=address, phone=phone, email=email,
            has_criminal_record=has_criminal_record, years_experience=years_experience,
        )
        if result.ok:
            c = result.data
            LogAuditEntry().execute("CREATE_CANDIDATE", created_by,
                                    f"Created candidate: {c['full_name']} (ID: {c['id']})")
            return ApiResult.success(c, f"Candidate '{c['full_name']}' created! ID: {c['id']}")
        return result

    def update(self, updated_by: str, candidate_id: int, changes: dict) -> ApiResult:
        result = _run(UpdateCandidate().execute, candidate_id, changes)
        if result.ok:
            name = result.data.get("full_name", "")
            LogAuditEntry().execute("UPDATE_CANDIDATE", updated_by,
                                    f"Updated candidate: {name} (ID: {candidate_id})")
            return ApiResult.success(result.data, f"Candidate '{name}' updated.")
        return result

    def delete(self, deleted_by: str, candidate_id: int) -> ApiResult:
        result = _run(DeactivateCandidate(GetAllPolls().execute()).execute, candidate_id)
        if result.ok:
            name = result.data.get("full_name", "")
            LogAuditEntry().execute("DELETE_CANDIDATE", deleted_by,
                                    f"Deactivated candidate: {name} (ID: {candidate_id})")
            return ApiResult.success(result.data, f"Candidate '{name}' deactivated.")
        return result

    def search(self, field: str, term: str = "",
               min_age: int = 0, max_age: int = 999) -> ApiResult:
        return _run(SearchCandidates().execute, field,
                    search_term=term, min_age=min_age, max_age=max_age)


# ═══════════════════════════════════════════════════════════════════════════════
# STATIONS
# ═══════════════════════════════════════════════════════════════════════════════

class StationApi:
    """Voting station CRUD. Enriches stations with live registered voter count."""

    def get_all(self) -> ApiResult:
        stations = GetAllStations().execute()
        voters   = GetAllVoters().execute()
        counter  = CountRegisteredVoters(voters)
        for s in stations:
            s["registered_count"] = counter.execute(s["id"])
        return ApiResult.success(stations)

    def create(
        self,
        created_by: str, name: str, location: str, region: str, capacity: int,
        supervisor: str, contact_phone: str, opening_time: str, closing_time: str,
    ) -> ApiResult:
        result = _run(
            CreateStation(created_by).execute,
            name=name, location=location, region=region, capacity=capacity,
            supervisor=supervisor, contact_phone=contact_phone,
            opening_time=opening_time, closing_time=closing_time,
        )
        if result.ok:
            s = result.data
            LogAuditEntry().execute("CREATE_STATION", created_by,
                                    f"Created station: {s['name']} (ID: {s['id']})")
            return ApiResult.success(s, f"Station '{s['name']}' created! ID: {s['id']}")
        return result

    def update(self, updated_by: str, station_id: int, changes: dict) -> ApiResult:
        result = _run(UpdateStation().execute, station_id, changes)
        if result.ok:
            name = result.data.get("name", "")
            LogAuditEntry().execute("UPDATE_STATION", updated_by,
                                    f"Updated station: {name} (ID: {station_id})")
            return ApiResult.success(result.data, f"Station '{name}' updated.")
        return result

    def delete(self, deleted_by: str, station_id: int) -> ApiResult:
        result = _run(DeactivateStation(GetAllVoters().execute()).execute,
                      station_id, force=True)
        if result.ok:
            name = result.data.get("name", "")
            LogAuditEntry().execute("DELETE_STATION", deleted_by,
                                    f"Deactivated station: {name}")
            return ApiResult.success(result.data, f"Station '{name}' deactivated.")
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# POSITIONS
# ═══════════════════════════════════════════════════════════════════════════════

class PositionApi:
    """Elected position CRUD."""

    def get_all(self) -> ApiResult:
        return ApiResult.success(GetAllPositions().execute())

    def create(
        self,
        created_by: str, title: str, description: str,
        level: str, number_of_winners: int, min_candidate_age: int,
    ) -> ApiResult:
        result = _run(
            CreatePosition(created_by).execute,
            title=title, description=description, level=level,
            number_of_winners=number_of_winners, min_candidate_age=min_candidate_age,
        )
        if result.ok:
            p = result.data
            LogAuditEntry().execute("CREATE_POSITION", created_by,
                                    f"Created position: {p['title']} (ID: {p['id']})")
            return ApiResult.success(p, f"Position '{p['title']}' created! ID: {p['id']}")
        return result

    def update(self, updated_by: str, position_id: int, changes: dict) -> ApiResult:
        result = _run(UpdatePosition().execute, position_id, changes)
        if result.ok:
            title = result.data.get("title", "")
            LogAuditEntry().execute("UPDATE_POSITION", updated_by,
                                    f"Updated position: {title}")
            return ApiResult.success(result.data, f"Position '{title}' updated.")
        return result

    def delete(self, deleted_by: str, position_id: int) -> ApiResult:
        result = _run(DeactivatePosition(GetAllPolls().execute()).execute, position_id)
        if result.ok:
            title = result.data.get("title", "")
            LogAuditEntry().execute("DELETE_POSITION", deleted_by,
                                    f"Deactivated position: {title}")
            return ApiResult.success(result.data, f"Position '{title}' deactivated.")
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# POLLS
# ═══════════════════════════════════════════════════════════════════════════════

class PollApi:
    """Poll lifecycle: create, update, delete, open, close, assign candidates."""

    def __init__(self) -> None:
        self._enricher = _PollEnricher()
        self._tallier  = _VoteTallier()

    def get_all(self) -> ApiResult:
        candidates = _CandidateLookup().as_dict()
        polls      = GetAllPolls().execute()
        for poll in polls:
            for pos in poll["positions"]:
                pos["candidate_names"] = [
                    candidates[cid]["full_name"]
                    for cid in pos["candidate_ids"] if cid in candidates
                ]
        return ApiResult.success(polls)

    def get_create_form_data(self) -> ApiResult:
        """Returns active positions and stations needed to build the create-poll form."""
        return ApiResult.success({
            "positions": [p for p in GetAllPositions().execute() if p["is_active"]],
            "stations":  [s for s in GetAllStations().execute()  if s["is_active"]],
        })

    def create(
        self,
        created_by: str, title: str, description: str, election_type: str,
        start_date: str, end_date: str,
        position_ids: list[int], station_ids: list[int],
    ) -> ApiResult:
        all_positions = {p["id"]: p for p in GetAllPositions().execute() if p["is_active"]}
        poll_positions = [
            {
                "position_id":   pid,
                "title":         all_positions[pid]["title"],
                "max_winners":   all_positions[pid]["max_winners"],
                "candidate_ids": [],
            }
            for pid in position_ids if pid in all_positions
        ]
        if not poll_positions:
            return ApiResult.failure("No valid positions selected.")

        result = _run(
            CreatePoll(created_by).execute,
            title=title, description=description, election_type=election_type,
            start_date=start_date, end_date=end_date,
            positions=poll_positions, station_ids=station_ids,
        )
        if result.ok:
            p = result.data
            LogAuditEntry().execute("POLL_CREATED", created_by,
                                    f"Created poll: {p['title']} (ID: {p['id']})")
            return ApiResult.success(p, f"Poll '{p['title']}' created! ID: {p['id']} — Status: DRAFT")
        return result

    def update(self, updated_by: str, poll_id: int, changes: dict) -> ApiResult:
        result = _run(UpdatePoll().execute, poll_id, changes)
        if result.ok:
            title = result.data.get("title", "")
            LogAuditEntry().execute("POLL_UPDATED", updated_by, f"Updated poll: {title}")
            return ApiResult.success(result.data, f"Poll '{title}' updated.")
        return result

    def delete(self, deleted_by: str, poll_id: int) -> ApiResult:
        result = _run(DeletePoll().execute, poll_id)
        if result.ok:
            title = result.data
            LogAuditEntry().execute("POLL_DELETED", deleted_by, f"Deleted poll: {title}")
            return ApiResult.success({}, f"Poll '{title}' deleted.")
        return result

    def open(self, opened_by: str, poll_id: int) -> ApiResult:
        result = _run(OpenPoll().execute, poll_id)
        if result.ok:
            title = result.data.get("title", "")
            LogAuditEntry().execute("POLL_OPENED", opened_by, f"Opened poll: {title}")
            return ApiResult.success(result.data, f"Poll '{title}' is now OPEN for voting!")
        return result

    def close(self, closed_by: str, poll_id: int) -> ApiResult:
        result = _run(ClosePoll().execute, poll_id)
        if result.ok:
            title = result.data.get("title", "")
            LogAuditEntry().execute("POLL_CLOSED", closed_by, f"Closed poll: {title}")
            return ApiResult.success(result.data, f"Poll '{title}' is now CLOSED.")
        return result

    def get_assign_candidates_data(self, poll_id: int) -> ApiResult:
        """Returns everything the assign-candidates screen needs in one call."""
        try:
            poll       = GetPoll().execute(poll_id)
            positions  = {p["id"]: p for p in GetAllPositions().execute()}
            candidates = {c["id"]: c for c in GetAllCandidates().execute()
                          if c["is_active"] and c.get("is_approved", True)}
            enriched   = []
            for i, pos in enumerate(poll["positions"]):
                min_age  = positions.get(pos["position_id"], {}).get("min_candidate_age", 25)
                eligible = [c for c in candidates.values() if c["age"] >= min_age]
                enriched.append({
                    "index":               i,
                    "position_id":         pos["position_id"],
                    "position_title":      pos["position_title"],
                    "current_ids":         pos["candidate_ids"],
                    "current_names":       [candidates[cid]["full_name"]
                                            for cid in pos["candidate_ids"]
                                            if cid in candidates],
                    "eligible_candidates": eligible,
                    "eligible_ids":        {c["id"] for c in eligible},
                })
            return ApiResult.success({"poll": poll, "positions": enriched})
        except ValueError as e:
            return ApiResult.failure(str(e))

    def assign_candidates(
        self,
        assigned_by: str, poll_id: int, position_index: int,
        eligible_ids: set, candidate_ids: list[int],
    ) -> ApiResult:
        result = _run(AssignCandidates(eligible_ids).execute,
                      poll_id, position_index, candidate_ids)
        if result.ok:
            poll_title = result.data.get("title", "")
            LogAuditEntry().execute("CANDIDATES_ASSIGNED", assigned_by,
                                    f"Updated candidates for poll: {poll_title}")
            return ApiResult.success(result.data, "Candidates assigned.")
        return result

    def get_results(self, poll_id: int) -> ApiResult:
        """Returns full vote tallies for a specific poll with turnout stats."""
        try:
            poll = GetPoll().execute(poll_id)
        except ValueError as e:
            return ApiResult.failure(str(e))

        candidates     = _CandidateLookup().as_dict()
        voters         = GetAllVoters().execute()
        poll_votes     = GetVotesForPoll().execute(poll_id)
        total_eligible = sum(
            1 for v in voters
            if v["is_verified"] and v["is_active"]
            and v["station_id"] in poll["station_ids"]
        )
        turnout = (
            round(poll["total_votes_cast"] / total_eligible * 100, 1)
            if total_eligible > 0 else 0
        )
        position_results = [
            self._tallier.tally(pos, poll_votes, candidates)
            for pos in poll["positions"]
        ]
        return ApiResult.success({
            "poll":             poll,
            "total_eligible":   total_eligible,
            "turnout":          turnout,
            "position_results": position_results,
        })

    def get_station_wise_results(self, poll_id: int) -> ApiResult:
        """Returns per-station vote tallies for a specific poll."""
        try:
            poll = GetPoll().execute(poll_id)
        except ValueError as e:
            return ApiResult.failure(str(e))

        candidates = _CandidateLookup().as_dict()
        voters     = {v["id"]: v for v in GetAllVoters().execute()}
        stations   = {s["id"]: s for s in GetAllStations().execute()}
        poll_votes = GetVotesForPoll().execute(poll_id)

        station_results = []
        for sid in poll["station_ids"]:
            if sid not in stations:
                continue
            station       = stations[sid]
            station_votes = [v for v in poll_votes if v["station_id"] == sid]
            unique_voters = len(set(v["voter_id"] for v in station_votes))
            registered    = sum(
                1 for v in voters.values()
                if v["station_id"] == sid and v["is_verified"] and v["is_active"]
            )
            station_results.append({
                "station_name":     station["name"],
                "station_location": station["location"],
                "registered":       registered,
                "voted":            unique_voters,
                "turnout":          round(unique_voters / registered * 100, 1) if registered > 0 else 0,
                "position_tallies": [
                    self._tallier.tally(
                        pos,
                        [v for v in station_votes if v["station_id"] == sid],
                        candidates,
                    )
                    for pos in poll["positions"]
                ],
            })

        return ApiResult.success({"poll": poll, "stations": station_results})


# ═══════════════════════════════════════════════════════════════════════════════
# VOTER ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

class VoterAdminApi:
    """Admin-side voter management: verification, deactivation, search."""

    def get_all(self) -> ApiResult:
        return ApiResult.success(GetAllVoters().execute())

    def get_unverified(self) -> ApiResult:
        return ApiResult.success(
            [v for v in GetAllVoters().execute() if not v["is_verified"]]
        )

    def verify(self, verified_by: str, voter_id: int) -> ApiResult:
        result = _run(VerifyVoter().execute, voter_id)
        if result.ok:
            name = result.data.get("full_name", "")
            LogAuditEntry().execute("VOTER_VERIFIED", verified_by,
                                    f"Verified voter: {name}")
            return ApiResult.success(result.data, f"Voter '{name}' verified!")
        return result

    def verify_all(self, verified_by: str) -> ApiResult:
        count = VerifyAllVoters().execute()
        LogAuditEntry().execute("ALL_VOTERS_VERIFIED", verified_by,
                                f"Verified {count} voters")
        return ApiResult.success({"count": count}, f"{count} voter(s) verified!")

    def deactivate(self, deactivated_by: str, voter_id: int) -> ApiResult:
        result = _run(DeactivateVoter().execute, voter_id)
        if result.ok:
            name = result.data.get("full_name", "")
            LogAuditEntry().execute("VOTER_DEACTIVATED", deactivated_by,
                                    f"Deactivated voter: {name}")
            return ApiResult.success(result.data, f"Voter '{name}' deactivated.")
        return result

    def search(self, field: str, term: str) -> ApiResult:
        return _run(SearchVoters().execute, field, term)


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class AdminManagementApi:
    """Admin account management: view, create, deactivate."""

    def get_all(self) -> ApiResult:
        return ApiResult.success(GetAllAdmins().execute())

    def create(
        self,
        requesting_admin: dict, username: str, password: str,
        full_name: str, email: str, role: str,
    ) -> ApiResult:
        result = _run(CreateAdmin(requesting_admin).execute,
                      username, password, full_name, email, role)
        if result.ok:
            LogAuditEntry().execute("CREATE_ADMIN", requesting_admin["username"],
                                    f"Created admin: {username} (Role: {role})")
            return ApiResult.success(result.data,
                                     f"Admin '{username}' created with role: {role}")
        return result

    def deactivate(self, requesting_admin: dict, target_admin_id: int) -> ApiResult:
        result = _run(DeactivateAdmin(requesting_admin).execute, target_admin_id)
        if result.ok:
            username = result.data.get("username", "")
            LogAuditEntry().execute("DEACTIVATE_ADMIN", requesting_admin["username"],
                                    f"Deactivated admin: {username}")
            return ApiResult.success(result.data, f"Admin '{username}' deactivated.")
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# VOTER (voter-side)
# ═══════════════════════════════════════════════════════════════════════════════

class VoterApi:
    """Voter-facing operations: view polls, cast vote, history, profile, password."""

    def __init__(self) -> None:
        self._enricher = _PollEnricher()
        self._tallier  = _VoteTallier()

    def get_open_polls(self, voter: dict) -> ApiResult:
        """Open polls with candidate details, tagged with whether voter has already voted."""
        enricher = _PollEnricher()
        polls    = [
            {**enricher.enrich(p), "already_voted": p["id"] in voter.get("has_voted_in", [])}
            for p in GetAllPolls().execute()
            if p["status"] == "open"
        ]
        return ApiResult.success(polls)

    def get_available_polls(self, voter: dict) -> ApiResult:
        """Polls the voter is eligible for and has not yet voted in."""
        enricher = _PollEnricher()
        available = [
            enricher.enrich(p)
            for p in GetAllPolls().execute()
            if p["status"] == "open"
            and p["id"] not in voter.get("has_voted_in", [])
            and voter["station_id"] in p["station_ids"]
        ]
        return ApiResult.success(available)

    def cast_vote(
        self,
        voter: dict, poll_id: int, vote_selections: list[dict],
    ) -> ApiResult:
        try:
            poll = GetPoll().execute(poll_id)
        except ValueError as e:
            return ApiResult.failure(str(e))

        result = _run(CastVote().execute, voter, poll, vote_selections)
        if result.ok:
            vote_hash = result.data
            voter.setdefault("has_voted_in", []).append(poll_id)
            LogAuditEntry().execute("CAST_VOTE", voter["voter_card_number"],
                                    f"Voted in poll: {poll['title']} (Hash: {vote_hash})")
            return ApiResult.success(vote_hash, f"Vote recorded! Reference: {vote_hash}")
        return result

    def get_voting_history(self, voter: dict) -> ApiResult:
        candidates = _CandidateLookup().as_dict()
        polls      = {p["id"]: p for p in GetAllPolls().execute()}
        my_votes   = GetVotesByVoter().execute(voter["id"])

        history = []
        for poll_id in voter.get("has_voted_in", []):
            if poll_id not in polls:
                continue
            poll       = polls[poll_id]
            poll_votes = [v for v in my_votes if v["poll_id"] == poll_id]
            history.append({
                "poll_id":    poll_id,
                "poll_title": poll["title"],
                "status":     poll["status"],
                "type":       poll["election_type"],
                "votes": [
                    {
                        "position_title": next(
                            (p["position_title"] for p in poll.get("positions", [])
                             if p["position_id"] == v["position_id"]),
                            "Unknown"
                        ),
                        "abstained":      v["abstained"],
                        "candidate_name": (
                            candidates.get(v["candidate_id"], {}).get("full_name", "Unknown")
                            if not v["abstained"] else None
                        ),
                    }
                    for v in poll_votes
                ],
            })
        return ApiResult.success(history)

    def get_closed_results(self) -> ApiResult:
        """Closed polls with full vote tallies per position."""
        candidates = _CandidateLookup().as_dict()
        results    = []
        for poll in GetAllPolls().execute():
            if poll["status"] != "closed":
                continue
            poll_votes = GetVotesForPoll().execute(poll["id"])
            results.append({
                "poll_id":     poll["id"],
                "title":       poll["title"],
                "type":        poll["election_type"],
                "total_votes": poll["total_votes_cast"],
                "positions": [
                    self._tallier.tally(pos, poll_votes, candidates)
                    for pos in poll["positions"]
                ],
            })
        return ApiResult.success(results)

    def get_profile(self, voter: dict) -> ApiResult:
        stations = {s["id"]: s for s in GetAllStations().execute()}
        profile  = {
            **voter,
            "station_name":   stations.get(voter["station_id"], {}).get("name", "Unknown"),
            "polls_voted_in": len(voter.get("has_voted_in", [])),
        }
        return ApiResult.success(profile)

    def change_password(
        self,
        voter: dict, old_password: str,
        new_password: str, confirm_password: str,
    ) -> ApiResult:
        result = _run(ChangeVoterPassword().execute,
                      voter, old_password, new_password, confirm_password)
        if result.ok:
            LogAuditEntry().execute("CHANGE_PASSWORD", voter["voter_card_number"],
                                    "Password changed")
            return ApiResult.success(result.data, "Password changed successfully!")
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# STATS
# ═══════════════════════════════════════════════════════════════════════════════

class StatsApi:
    """System-wide statistics and audit log queries."""

    def get_detailed_statistics(self) -> ApiResult:
        candidates = {c["id"]: c for c in GetAllCandidates().execute()}
        voters     = {v["id"]: v for v in GetAllVoters().execute()}
        stations   = {s["id"]: s for s in GetAllStations().execute()}
        polls      = {p["id"]: p for p in GetAllPolls().execute()}
        all_votes  = GetAllVotes().execute()

        gender_counts = {}
        age_groups    = {"18-25": 0, "26-35": 0, "36-45": 0,
                         "46-55": 0, "56-65": 0, "65+": 0}
        for v in voters.values():
            g = v.get("gender", "?")
            gender_counts[g] = gender_counts.get(g, 0) + 1
            age = v.get("age", 0)
            if   age <= 25: age_groups["18-25"] += 1
            elif age <= 35: age_groups["26-35"] += 1
            elif age <= 45: age_groups["36-45"] += 1
            elif age <= 55: age_groups["46-55"] += 1
            elif age <= 65: age_groups["56-65"] += 1
            else:           age_groups["65+"]   += 1

        party_counts = {}
        edu_counts   = {}
        for c in candidates.values():
            if c["is_active"]:
                party_counts[c["party"]]   = party_counts.get(c["party"], 0) + 1
                edu_counts[c["education"]] = edu_counts.get(c["education"], 0) + 1

        return ApiResult.success({
            "overview": {
                "total_candidates":  len(candidates),
                "active_candidates": sum(1 for c in candidates.values() if c["is_active"]),
                "total_voters":      len(voters),
                "verified_voters":   sum(1 for v in voters.values() if v["is_verified"]),
                "active_voters":     sum(1 for v in voters.values() if v["is_active"]),
                "total_stations":    len(stations),
                "active_stations":   sum(1 for s in stations.values() if s["is_active"]),
                "total_polls":       len(polls),
                "open_polls":        sum(1 for p in polls.values() if p["status"] == "open"),
                "closed_polls":      sum(1 for p in polls.values() if p["status"] == "closed"),
                "draft_polls":       sum(1 for p in polls.values() if p["status"] == "draft"),
                "total_votes":       len(all_votes),
            },
            "gender_counts": gender_counts,
            "age_groups":    age_groups,
            "station_load":  [
                {
                    "name":       s["name"],
                    "registered": sum(1 for v in voters.values() if v["station_id"] == sid),
                    "capacity":   s["capacity"],
                    "load_pct":   round(
                        sum(1 for v in voters.values() if v["station_id"] == sid)
                        / s["capacity"] * 100, 1
                    ) if s["capacity"] > 0 else 0,
                }
                for sid, s in stations.items()
            ],
            "party_counts": dict(sorted(party_counts.items(),
                                        key=lambda x: x[1], reverse=True)),
            "edu_counts":   edu_counts,
            "total_voters": len(voters),
        })

    def get_audit_log(self, filter_type: str = "recent", value: str = "") -> ApiResult:
        """filter_type: 'recent' | 'all' | 'action' | 'user'"""
        all_entries = GetAllAuditEntries().execute()

        if filter_type == "recent":
            entries = GetRecentAuditEntries().execute(20)
        elif filter_type == "action":
            entries = [
                e for e in all_entries
                if value in (e.get("action") or e.get("action_name", ""))
            ]
        elif filter_type == "user":
            entries = [
                e for e in all_entries
                if value.lower() in (e.get("user") or e.get("performed_by", "")).lower()
            ]
        else:
            entries = all_entries

        action_types = sorted({
            e.get("action") or e.get("action_name", "")
            for e in all_entries
        })
        return ApiResult.success({
            "entries":      entries,
            "action_types": action_types,
            "total":        len(all_entries),
        })