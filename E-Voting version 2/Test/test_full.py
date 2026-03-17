"""
test_full.py

Comprehensive integration test for the E-Voting refactor.
Covers every class, every public method, and every significant code path.

Run from project root:
    python3 test_full.py
"""

import sys, os, json, ast, re
sys.path.insert(0, "Frontend")
sys.path.insert(0, ".")

# ── Helpers ───────────────────────────────────────────────────────────────────

PASS = 0
FAIL = 0

def ok(label: str) -> None:
    global PASS
    PASS += 1
    print(f"  \033[32m✓\033[0m  {label}")

def fail(label: str, reason: str = "") -> None:
    global FAIL
    FAIL += 1
    print(f"  \033[31m✗\033[0m  {label}" + (f"  →  {reason}" if reason else ""))

def section(title: str) -> None:
    print(f"\n\033[1m── {title} {'─'*(55-len(title))}\033[0m")

def reset_singletons() -> None:
    """Clear all module-level caches so every test group starts fresh."""
    import Backend.storage as st;              st._engines                  = {}
    import Backend.admin_management as am;     am.AdminStore._instance      = None
    import Backend.voters_management as vm;    vm.VoterStore._instance      = None
    import Backend.candidate_management as cm; cm.CandidateStore._instance  = None
    import Backend.station_management as smm;  smm.StationStore._instance   = None
    import Backend.position_management as pm;  pm.PositionStore._instance   = None
    import Backend.polls_management as plm;    plm.PollStore._instance      = None
    import Backend.audits as au;               au.AuditStore._instance      = None

def reset_db() -> None:
    src = "test_clean_db.json"
    dst = "database.json"
    import shutil
    shutil.copy(src, dst)
    reset_singletons()

# ── Save a clean copy of the DB once, before any test runs ───────────────────
import shutil
shutil.copy("database.json", "test_clean_db.json")

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 1 — Storage layer
# ─────────────────────────────────────────────────────────────────────────────
section("1. Storage layer  (api_engine + storage)")

reset_db()
from Backend.api_engine import DatabaseEngine
from Backend.storage import JsonStore

try:
    db = DatabaseEngine("database.json")
    db.load()
    admins = db.get_all("admins")
    assert isinstance(admins, dict) and len(admins) >= 1
    ok("DatabaseEngine.load() and get_all()")
except Exception as e:
    fail("DatabaseEngine.load() and get_all()", str(e))

try:
    store = JsonStore("data/admins.json")
    all_admins = store.all()
    assert isinstance(all_admins, list) and len(all_admins) >= 1
    ok("JsonStore.all() returns list")
except Exception as e:
    fail("JsonStore.all()", str(e))

try:
    found = store.find_one(username="admin")
    assert found is not None and found["username"] == "admin"
    ok("JsonStore.find_one() by field")
except Exception as e:
    fail("JsonStore.find_one()", str(e))

try:
    results = store.find(is_active=True)
    assert isinstance(results, list) and len(results) >= 1
    ok("JsonStore.find() by field")
except Exception as e:
    fail("JsonStore.find()", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# GROUP 2 — Backend command classes
# ─────────────────────────────────────────────────────────────────────────────
section("2. Backend — Admin Management")

reset_db()
from Backend.admin_management import (
    AuthenticateAdmin, CreateAdmin, GetAllAdmins, GetAdmin, DeactivateAdmin
)

try:
    admin = AuthenticateAdmin().execute("admin", "admin123")
    assert admin["username"] == "admin" and admin["role"] == "super_admin"
    ok("AuthenticateAdmin — valid credentials")
except Exception as e:
    fail("AuthenticateAdmin — valid credentials", str(e))

try:
    AuthenticateAdmin().execute("admin", "wrongpassword")
    fail("AuthenticateAdmin — bad password should raise")
except ValueError:
    ok("AuthenticateAdmin — bad password raises ValueError")

try:
    all_admins = GetAllAdmins().execute()
    assert isinstance(all_admins, list) and len(all_admins) >= 1
    ok("GetAllAdmins")
except Exception as e:
    fail("GetAllAdmins", str(e))

try:
    a = GetAdmin().execute(1)
    assert a["id"] == 1
    ok("GetAdmin by id")
except Exception as e:
    fail("GetAdmin by id", str(e))

try:
    GetAdmin().execute(99999)
    fail("GetAdmin — nonexistent should raise")
except ValueError:
    ok("GetAdmin — nonexistent raises ValueError")

try:
    super_admin = {"id": 999, "username": "test_super", "role": "super_admin"}
    new_admin = CreateAdmin(super_admin).execute(
        "new_test_admin", "securepass123", "Test Admin", "t@t.com", "auditor"
    )
    assert new_admin["username"] == "new_test_admin" and new_admin["is_active"]
    ok("CreateAdmin — super_admin can create")
except Exception as e:
    fail("CreateAdmin", str(e))

try:
    non_super = {"id": 2, "username": "officer", "role": "election_officer"}
    CreateAdmin(non_super).execute("x", "pass123", "X", "x@x.com", "auditor")
    fail("CreateAdmin — non-super should raise PermissionError")
except PermissionError:
    ok("CreateAdmin — non-super_admin blocked")

try:
    super_admin = {"id": 999, "username": "test_super", "role": "super_admin"}
    target = GetAllAdmins().execute()
    target_id = next(a["id"] for a in target if a["username"] == "new_test_admin")
    result = DeactivateAdmin(super_admin).execute(target_id)
    assert not result["is_active"]
    ok("DeactivateAdmin — success")
except Exception as e:
    fail("DeactivateAdmin", str(e))

try:
    super_admin_self = {"id": 1, "username": "admin", "role": "super_admin"}
    DeactivateAdmin(super_admin_self).execute(1)
    fail("DeactivateAdmin — self-deactivate should raise")
except ValueError:
    ok("DeactivateAdmin — self-deactivate blocked")


section("3. Backend — Voter Management")

reset_db()
from Backend.voters_management import (
    GetAllVoters, GetVoter, VerifyVoter, VerifyAllVoters, DeactivateVoter, SearchVoters
)
from Backend.storage import JsonStore as JS

try:
    voters = GetAllVoters().execute()
    assert isinstance(voters, list) and len(voters) >= 1
    ok("GetAllVoters")
except Exception as e:
    fail("GetAllVoters", str(e))

try:
    v = GetVoter().execute(1)
    assert v["id"] == 1
    ok("GetVoter by id")
except Exception as e:
    fail("GetVoter", str(e))

try:
    GetVoter().execute(99999)
    fail("GetVoter — nonexistent should raise")
except ValueError:
    ok("GetVoter — nonexistent raises ValueError")

try:
    # Make voter 1 unverified so we can verify them
    JS("data/voters.json").update(1, {"is_verified": False})
    reset_singletons()
    result = VerifyVoter().execute(1)
    assert result["is_verified"]
    ok("VerifyVoter — success")
except Exception as e:
    fail("VerifyVoter", str(e))

try:
    VerifyVoter().execute(1)   # already verified
    fail("VerifyVoter — already verified should raise")
except ValueError:
    ok("VerifyVoter — already verified raises ValueError")

try:
    JS("data/voters.json").update(1, {"is_verified": False})
    reset_singletons()
    count = VerifyAllVoters().execute()
    assert count >= 1
    ok(f"VerifyAllVoters — verified {count} voter(s)")
except Exception as e:
    fail("VerifyAllVoters", str(e))

try:
    result = DeactivateVoter().execute(1)
    assert not result["is_active"]
    ok("DeactivateVoter — success")
except Exception as e:
    fail("DeactivateVoter", str(e))

try:
    DeactivateVoter().execute(1)  # already deactivated
    fail("DeactivateVoter — already inactive should raise")
except ValueError:
    ok("DeactivateVoter — already inactive raises ValueError")

try:
    JS("data/voters.json").update(1, {"is_active": True})
    reset_singletons()
    results = SearchVoters().execute("name", "Charis")
    assert len(results) >= 1
    ok("SearchVoters by name")
except Exception as e:
    fail("SearchVoters by name", str(e))

try:
    r = SearchVoters().execute("card", "M5RR09Y41JJY")
    assert len(r) >= 1
    ok("SearchVoters by card")
except Exception as e:
    fail("SearchVoters by card", str(e))

try:
    r = SearchVoters().execute("national_id", "CMx36483902883")
    assert len(r) >= 1
    ok("SearchVoters by national_id")
except Exception as e:
    fail("SearchVoters by national_id", str(e))

try:
    r = SearchVoters().execute("station", "1")
    assert len(r) >= 1
    ok("SearchVoters by station")
except Exception as e:
    fail("SearchVoters by station", str(e))

try:
    SearchVoters().execute("invalid_field", "x")
    fail("SearchVoters — invalid field should raise")
except ValueError:
    ok("SearchVoters — invalid field raises ValueError")


section("4. Backend — Candidate Management")

reset_db()
from Backend.candidate_management import (
    CreateCandidate, GetAllCandidates, GetCandidate,
    UpdateCandidate, DeactivateCandidate, SearchCandidates, VALID_EDUCATION_LEVELS
)
from Backend.polls_management import GetAllPolls

try:
    cands = GetAllCandidates().execute()
    assert isinstance(cands, list) and len(cands) >= 1
    ok("GetAllCandidates")
except Exception as e:
    fail("GetAllCandidates", str(e))

try:
    c = GetCandidate().execute(1)
    assert c["id"] == 1
    ok("GetCandidate by id")
except Exception as e:
    fail("GetCandidate", str(e))

try:
    c = CreateCandidate("admin").execute(
        full_name="Test Candidate", national_id="TEST_NID_001",
        date_of_birth="1985-06-15", gender="M",
        education=VALID_EDUCATION_LEVELS[0], party="Test Party",
        manifesto="Test manifesto", address="Kampala",
        phone="0700000001", email="tc@test.com",
        has_criminal_record=False, years_experience=10,
    )
    assert c["full_name"] == "Test Candidate" and c["is_active"]
    test_cid = c["id"]
    ok(f"CreateCandidate — success (ID: {test_cid})")
except Exception as e:
    fail("CreateCandidate", str(e))
    test_cid = None

try:
    CreateCandidate("admin").execute(
        "Criminal", "TEST_NID_002", "1985-06-15", "M",
        VALID_EDUCATION_LEVELS[0], "P", "", "", "", "",
        has_criminal_record=True, years_experience=0,
    )
    fail("CreateCandidate — criminal record should raise")
except ValueError:
    ok("CreateCandidate — criminal record raises ValueError")

try:
    CreateCandidate("admin").execute(
        "Too Young", "TEST_NID_003", "2010-06-15", "M",
        VALID_EDUCATION_LEVELS[0], "P", "", "", "", "",
        has_criminal_record=False, years_experience=0,
    )
    fail("CreateCandidate — underage should raise")
except ValueError:
    ok("CreateCandidate — underage raises ValueError")

try:
    CreateCandidate("admin").execute(
        "Duplicate", "TEST_NID_001", "1985-06-15", "M",
        VALID_EDUCATION_LEVELS[0], "P", "", "", "", "",
        has_criminal_record=False, years_experience=0,
    )
    fail("CreateCandidate — duplicate NID should raise")
except ValueError:
    ok("CreateCandidate — duplicate NID raises ValueError")

if test_cid:
    try:
        updated = UpdateCandidate().execute(test_cid, {"party": "New Party", "phone": "0711111111"})
        assert updated["party"] == "New Party"
        ok("UpdateCandidate — success")
    except Exception as e:
        fail("UpdateCandidate", str(e))

    try:
        polls = GetAllPolls().execute()
        result = DeactivateCandidate(polls).execute(test_cid)
        assert not result["is_active"]
        ok("DeactivateCandidate — success")
    except Exception as e:
        fail("DeactivateCandidate", str(e))

try:
    r = SearchCandidates().execute("name", search_term="Test Candidate")
    assert isinstance(r, list)
    ok("SearchCandidates by name")
except Exception as e:
    fail("SearchCandidates by name", str(e))

try:
    r = SearchCandidates().execute("party", search_term="NRM")
    assert isinstance(r, list)
    ok("SearchCandidates by party")
except Exception as e:
    fail("SearchCandidates by party", str(e))

try:
    r = SearchCandidates().execute("education", search_term=VALID_EDUCATION_LEVELS[0])
    assert isinstance(r, list)
    ok("SearchCandidates by education")
except Exception as e:
    fail("SearchCandidates by education", str(e))

try:
    r = SearchCandidates().execute("age_range", min_age=30, max_age=80)
    assert isinstance(r, list)
    ok("SearchCandidates by age_range")
except Exception as e:
    fail("SearchCandidates by age_range", str(e))


section("5. Backend — Station Management")

reset_db()
from Backend.station_management import (
    CreateStation, GetAllStations, GetStation,
    UpdateStation, DeactivateStation, CountRegisteredVoters
)

try:
    stations = GetAllStations().execute()
    assert isinstance(stations, list) and len(stations) >= 1
    ok("GetAllStations")
except Exception as e:
    fail("GetAllStations", str(e))

try:
    s = GetStation().execute(1)
    assert s["id"] == 1
    ok("GetStation by id")
except Exception as e:
    fail("GetStation", str(e))

try:
    s = CreateStation("admin").execute(
        name="Test Station", location="Test Location", region="Test Region",
        capacity=500, supervisor="Test Supervisor", contact_phone="0700000000",
        opening_time="07:00", closing_time="18:00",
    )
    assert s["name"] == "Test Station" and s["is_active"]
    test_sid = s["id"]
    ok(f"CreateStation — success (ID: {test_sid})")
except Exception as e:
    fail("CreateStation", str(e))
    test_sid = None

try:
    CreateStation("admin").execute("", "loc", "reg", 100, "sup", "070", "08:00", "17:00")
    fail("CreateStation — empty name should raise")
except ValueError:
    ok("CreateStation — empty name raises ValueError")

try:
    CreateStation("admin").execute("name", "loc", "reg", -1, "sup", "070", "08:00", "17:00")
    fail("CreateStation — negative capacity should raise")
except ValueError:
    ok("CreateStation — negative capacity raises ValueError")

if test_sid:
    try:
        updated = UpdateStation().execute(test_sid, {"name": "Updated Station", "capacity": 600})
        assert updated["capacity"] == 600
        ok("UpdateStation — success")
    except Exception as e:
        fail("UpdateStation", str(e))

    try:
        voters = GetAllVoters().execute()
        count = CountRegisteredVoters(voters).execute(1)
        assert count >= 0
        ok(f"CountRegisteredVoters — station 1 has {count} voter(s)")
    except Exception as e:
        fail("CountRegisteredVoters", str(e))

    try:
        voters = GetAllVoters().execute()
        result = DeactivateStation(voters).execute(test_sid, force=True)
        assert not result["is_active"]
        ok("DeactivateStation — success")
    except Exception as e:
        fail("DeactivateStation", str(e))


section("6. Backend — Position Management")

reset_db()
from Backend.position_management import (
    CreatePosition, GetAllPositions, GetPosition, UpdatePosition, DeactivatePosition
)

try:
    positions = GetAllPositions().execute()
    assert isinstance(positions, list) and len(positions) >= 1
    ok("GetAllPositions")
except Exception as e:
    fail("GetAllPositions", str(e))

try:
    p = GetPosition().execute(1)
    assert p["id"] == 1
    ok("GetPosition by id")
except Exception as e:
    fail("GetPosition", str(e))

try:
    p = CreatePosition("admin").execute(
        title="Test MP", description="Member of Parliament",
        level="national", number_of_winners=1, min_candidate_age=30,
    )
    assert p["title"] == "Test MP" and p["is_active"]
    test_pid = p["id"]
    ok(f"CreatePosition — success (ID: {test_pid})")
except Exception as e:
    fail("CreatePosition", str(e))
    test_pid = None

try:
    CreatePosition("admin").execute("", "desc", "national", 1, 25)
    fail("CreatePosition — empty title should raise")
except ValueError:
    ok("CreatePosition — empty title raises ValueError")

try:
    CreatePosition("admin").execute("Title", "desc", "invalid_level", 1, 25)
    fail("CreatePosition — invalid level should raise")
except ValueError:
    ok("CreatePosition — invalid level raises ValueError")

try:
    CreatePosition("admin").execute("Title", "desc", "national", 0, 25)
    fail("CreatePosition — zero seats should raise")
except ValueError:
    ok("CreatePosition — zero seats raises ValueError")

if test_pid:
    try:
        updated = UpdatePosition().execute(test_pid, {"title": "Updated MP", "max_winners": 2})
        assert updated["max_winners"] == 2
        ok("UpdatePosition — success")
    except Exception as e:
        fail("UpdatePosition", str(e))

    try:
        # Create a fresh position not in any poll, then deactivate it
        temp_pos = CreatePosition('admin').execute('Temp Pos','D','local',1,18)
        polls_fresh = GetAllPolls().execute()
        result = DeactivatePosition(polls_fresh).execute(temp_pos['id'])
        assert not result['is_active']
        ok('DeactivatePosition — success')
    except Exception as e:
        fail('DeactivatePosition', str(e))

section("7. Backend — Poll Management")

reset_db()
from Backend.polls_management import (
    CreatePoll, GetAllPolls, GetPoll, UpdatePoll, DeletePoll,
    OpenPoll, ClosePoll, AssignCandidates
)

try:
    polls = GetAllPolls().execute()
    assert isinstance(polls, list) and len(polls) >= 1
    ok("GetAllPolls")
except Exception as e:
    fail("GetAllPolls", str(e))

try:
    p = GetPoll().execute(1)
    assert p["id"] == 1
    ok("GetPoll by id")
except Exception as e:
    fail("GetPoll", str(e))

try:
    GetPoll().execute(99999)
    fail("GetPoll — nonexistent should raise")
except ValueError:
    ok("GetPoll — nonexistent raises ValueError")

# Create a fresh poll for lifecycle testing
try:
    p = CreatePoll("admin").execute(
        title="Test Election", description="Test poll",
        election_type="General", start_date="2026-08-01", end_date="2026-08-02",
        positions=[{"position_id": 1, "title": "President", "max_winners": 1, "candidate_ids": []}],
        station_ids=[1],
    )
    assert p["status"] == "draft"
    test_poll_id = p["id"]
    ok(f"CreatePoll — draft created (ID: {test_poll_id})")
except Exception as e:
    fail("CreatePoll", str(e))
    test_poll_id = None

try:
    CreatePoll("admin").execute("", "desc", "General", "2026-08-01", "2026-08-02", [], [1])
    fail("CreatePoll — empty title should raise")
except ValueError:
    ok("CreatePoll — empty title raises ValueError")

try:
    CreatePoll("admin").execute("T", "d", "G", "2026-08-02", "2026-08-01",
                                [{"position_id":1,"title":"P","max_winners":1,"candidate_ids":[]}],[1])
    fail("CreatePoll — end before start should raise")
except ValueError:
    ok("CreatePoll — end before start raises ValueError")

if test_poll_id:
    try:
        updated = UpdatePoll().execute(test_poll_id, {"title": "Updated Election"})
        assert updated["title"] == "Updated Election"
        ok("UpdatePoll — success on draft")
    except Exception as e:
        fail("UpdatePoll", str(e))

    try:
        result = AssignCandidates({1, 2}).execute(test_poll_id, 0, [1, 2])
        assert 1 in result["positions"][0]["candidate_ids"]
        ok("AssignCandidates — success")
    except Exception as e:
        fail("AssignCandidates", str(e))

    # (Candidates already assigned above — open proceeds directly)
    try:
        p = OpenPoll().execute(test_poll_id)
        assert p["status"] == "open"
        ok("OpenPoll — success")
    except Exception as e:
        fail("OpenPoll", str(e))

    try:
        OpenPoll().execute(test_poll_id)
        fail("OpenPoll — already open should raise")
    except ValueError:
        ok("OpenPoll — already open raises ValueError")

    try:
        UpdatePoll().execute(test_poll_id, {"title": "x"})
        fail("UpdatePoll — open poll should raise")
    except ValueError:
        ok("UpdatePoll — open poll blocked")

    try:
        DeletePoll().execute(test_poll_id)
        fail("DeletePoll — open poll should raise")
    except ValueError:
        ok("DeletePoll — open poll blocked")

    try:
        p = ClosePoll().execute(test_poll_id)
        assert p["status"] == "closed"
        ok("ClosePoll — success")
    except Exception as e:
        fail("ClosePoll", str(e))

    try:
        ClosePoll().execute(test_poll_id)
        fail("ClosePoll — already closed should raise")
    except ValueError:
        ok("ClosePoll — already closed raises ValueError")

    try:
        title = DeletePoll().execute(test_poll_id)
        assert isinstance(title, str) and len(title) > 0
        ok(f"DeletePoll — success (deleted '{title}')")
    except Exception as e:
        fail("DeletePoll", str(e))


section("8. Backend — Voting Service")

reset_db()
from Backend.voting_service import (
    RegisterVoter, AuthenticateVoter, CastVote, ChangeVoterPassword,
    GetAllVotes, GetVotesForPoll, GetVotesByVoter
)
from Backend.storage import JsonStore as JS

try:
    voter = RegisterVoter().execute(
        full_name="Reg Test Voter", national_id="REG_TEST_001",
        date_of_birth="1995-05-20", gender="M",
        address="Kampala", phone="0700000099", email="reg@test.com",
        password="securepass123", confirm_password="securepass123",
        station_id=1,
    )
    assert voter["voter_card_number"] and not voter["is_verified"]
    reg_card = voter["voter_card_number"]
    reg_vid  = voter["id"]
    ok(f"RegisterVoter — success (card: {reg_card})")
except Exception as e:
    fail("RegisterVoter", str(e))
    reg_card, reg_vid = None, None

try:
    RegisterVoter().execute("Bad Age", "REG_TEST_002", "2015-01-01", "M",
                            "Addr", "070", "e@e.com", "pass123", "pass123", 1)
    fail("RegisterVoter — underage should raise")
except ValueError:
    ok("RegisterVoter — underage raises ValueError")

try:
    RegisterVoter().execute("Dup", "REG_TEST_001", "1990-01-01", "M",
                            "Addr", "070", "e@e.com", "pass123", "pass123", 1)
    fail("RegisterVoter — duplicate NID should raise")
except ValueError:
    ok("RegisterVoter — duplicate NID raises ValueError")

try:
    RegisterVoter().execute("Mismatch", "REG_TEST_003", "1990-01-01", "M",
                            "Addr", "070", "e@e.com", "pass123", "different", 1)
    fail("RegisterVoter — password mismatch should raise")
except ValueError:
    ok("RegisterVoter — password mismatch raises ValueError")

try:
    AuthenticateVoter().execute(reg_card, "securepass123")
    fail("AuthenticateVoter — unverified should raise")
except ValueError:
    ok("AuthenticateVoter — unverified raises ValueError")

# Verify and then authenticate
if reg_vid:
    JS("data/voters.json").update(reg_vid, {"is_verified": True})
    reset_singletons()

    try:
        auth_voter = AuthenticateVoter().execute(reg_card, "securepass123")
        assert auth_voter["full_name"] == "Reg Test Voter"
        ok("AuthenticateVoter — success after verification")
    except Exception as e:
        fail("AuthenticateVoter", str(e))

    try:
        AuthenticateVoter().execute(reg_card, "wrongpassword")
        fail("AuthenticateVoter — wrong password should raise")
    except ValueError:
        ok("AuthenticateVoter — wrong password raises ValueError")

    try:
        # Get the open poll and vote in it
        poll = GetPoll().execute(1)
        voter_obj = JS("data/voters.json").find_one(id=reg_vid)
        selections = [
            {
                "position_id":  pos["position_id"],
                "candidate_id": pos["candidate_ids"][0] if pos["candidate_ids"] else None,
                "abstained":    len(pos["candidate_ids"]) == 0,
            }
            for pos in poll["positions"]
        ]
        vote_hash = CastVote().execute(voter_obj, poll, selections)
        assert isinstance(vote_hash, str) and len(vote_hash) > 0
        ok(f"CastVote — success (ref: {vote_hash})")
    except Exception as e:
        fail("CastVote", str(e))

    try:
        voter_obj_fresh = JS("data/voters.json").find_one(id=reg_vid)
        CastVote().execute(voter_obj_fresh, poll, selections)
        fail("CastVote — double vote should raise")
    except ValueError:
        ok("CastVote — double vote raises ValueError")

    try:
        votes = GetAllVotes().execute()
        assert isinstance(votes, list) and len(votes) >= 1
        ok(f"GetAllVotes — {len(votes)} vote(s) in system")
    except Exception as e:
        fail("GetAllVotes", str(e))

    try:
        poll_votes = GetVotesForPoll().execute(1)
        assert isinstance(poll_votes, list)
        ok(f"GetVotesForPoll(1) — {len(poll_votes)} vote(s)")
    except Exception as e:
        fail("GetVotesForPoll", str(e))

    try:
        voter_votes = GetVotesByVoter().execute(reg_vid)
        assert isinstance(voter_votes, list)
        ok(f"GetVotesByVoter — {len(voter_votes)} vote(s) by this voter")
    except Exception as e:
        fail("GetVotesByVoter", str(e))

    try:
        voter_obj_pw = JS("data/voters.json").find_one(id=reg_vid)
        result = ChangeVoterPassword().execute(
            voter_obj_pw, "securepass123", "newpassword99", "newpassword99"
        )
        assert result["id"] == reg_vid
        ok("ChangeVoterPassword — success")
    except Exception as e:
        fail("ChangeVoterPassword", str(e))

    try:
        voter_obj_pw2 = JS("data/voters.json").find_one(id=reg_vid)
        ChangeVoterPassword().execute(voter_obj_pw2, "wrongoldpass", "new99", "new99")
        fail("ChangeVoterPassword — wrong old pass should raise")
    except ValueError:
        ok("ChangeVoterPassword — wrong old pass raises ValueError")


section("9. Backend — Audits")

reset_db()
from Backend.audits import (
    LogAuditEntry, GetAllAuditEntries, GetAuditEntriesByAdmin,
    GetAuditEntriesByAction, GetRecentAuditEntries
)

try:
    entry = LogAuditEntry().execute("TEST_ACTION", "test_user", "Test audit entry")
    assert entry["action_name"] == "TEST_ACTION"
    ok("LogAuditEntry — success")
except Exception as e:
    fail("LogAuditEntry", str(e))

try:
    all_entries = GetAllAuditEntries().execute()
    assert isinstance(all_entries, list) and len(all_entries) >= 1
    ok(f"GetAllAuditEntries — {len(all_entries)} entries")
except Exception as e:
    fail("GetAllAuditEntries", str(e))

try:
    by_admin = GetAuditEntriesByAdmin().execute("admin")
    assert isinstance(by_admin, list)
    ok(f"GetAuditEntriesByAdmin — {len(by_admin)} entries for 'admin'")
except Exception as e:
    fail("GetAuditEntriesByAdmin", str(e))

try:
    by_action = GetAuditEntriesByAction().execute("TEST_ACTION")
    assert len(by_action) >= 1
    ok("GetAuditEntriesByAction — found TEST_ACTION entries")
except Exception as e:
    fail("GetAuditEntriesByAction", str(e))

try:
    recent = GetRecentAuditEntries().execute(5)
    assert isinstance(recent, list) and len(recent) <= 5
    ok(f"GetRecentAuditEntries(5) — {len(recent)} entries returned")
except Exception as e:
    fail("GetRecentAuditEntries", str(e))


# ─────────────────────────────────────────────────────────────────────────────
# GROUP 3 — API layer (all 10 classes)
# ─────────────────────────────────────────────────────────────────────────────
section("10. API — ApiResult value object")

reset_db()
from Backend.api import (
    ApiResult, AuthApi, CandidateApi, StationApi, PositionApi,
    PollApi, VoterAdminApi, AdminManagementApi, VoterApi, StatsApi,
)

try:
    r = ApiResult.success({"id": 1}, "All good")
    assert r.ok and r.data == {"id": 1} and r.message == "All good"
    ok("ApiResult.success() fields correct")
except Exception as e:
    fail("ApiResult.success()", str(e))

try:
    r = ApiResult.failure("Something broke")
    assert not r.ok and r.message == "Something broke" and r.data == {}
    ok("ApiResult.failure() fields correct")
except Exception as e:
    fail("ApiResult.failure()", str(e))

try:
    r = ApiResult.success({"id": 1})
    r.ok = False
    fail("ApiResult should be frozen (immutable)")
except Exception:
    ok("ApiResult is frozen — mutation raises")

try:
    r = ApiResult.success()
    assert r.data == {} and r.message == ""
    ok("ApiResult.success() with no args — sensible defaults")
except Exception as e:
    fail("ApiResult.success() defaults", str(e))


section("11. API — AuthApi")

reset_db()
auth = AuthApi()

try:
    r = auth.login_admin("admin", "admin123")
    assert r.ok and "full_name" in r.data
    admin_user = r.data
    ok(f"AuthApi.login_admin — success ({admin_user['full_name']})")
except Exception as e:
    fail("AuthApi.login_admin", str(e))
    admin_user = None

try:
    r = auth.login_admin("admin", "wrongpass")
    assert not r.ok
    ok("AuthApi.login_admin — bad credentials returns failure")
except Exception as e:
    fail("AuthApi.login_admin bad creds", str(e))

try:
    r = auth.register_voter(
        "API Test Voter", "API_NID_001", "1992-03-10", "F",
        "Kampala", "0700000011", "apiv@test.com",
        "apipass123", "apipass123", 1,
    )
    assert r.ok and "voter_card_number" in r.data
    api_card = r.data["voter_card_number"]
    ok(f"AuthApi.register_voter — success (card: {api_card})")
except Exception as e:
    fail("AuthApi.register_voter", str(e))
    api_card = None

try:
    r = auth.register_voter(
        "Too Young", "API_NID_002", "2015-01-01", "M",
        "Kampala", "0700", "y@y.com", "pass123", "pass123", 1,
    )
    assert not r.ok
    ok("AuthApi.register_voter — underage returns failure")
except Exception as e:
    fail("AuthApi.register_voter underage", str(e))

# Verify and log in the API voter
if api_card:
    from Backend.storage import JsonStore as JS2
    v = JS2("data/voters.json").find_one(voter_card_number=api_card)
    JS2("data/voters.json").update(v["id"], {"is_verified": True})
    reset_singletons()
    auth = AuthApi()

    try:
        r = auth.login_voter(api_card, "apipass123")
        assert r.ok and r.data["full_name"] == "API Test Voter"
        api_voter = r.data
        ok("AuthApi.login_voter — success")
    except Exception as e:
        fail("AuthApi.login_voter", str(e))
        api_voter = None

    try:
        r = auth.login_voter(api_card, "wrongpass")
        assert not r.ok
        ok("AuthApi.login_voter — wrong password returns failure")
    except Exception as e:
        fail("AuthApi.login_voter bad pass", str(e))

    try:
        r = auth.logout_voter(api_card)
        assert r.ok
        ok("AuthApi.logout_voter")
    except Exception as e:
        fail("AuthApi.logout_voter", str(e))

try:
    r = auth.logout_admin("admin")
    assert r.ok
    ok("AuthApi.logout_admin")
except Exception as e:
    fail("AuthApi.logout_admin", str(e))


section("12. API — CandidateApi")

reset_db()
capi = CandidateApi()

try:
    r = capi.get_all()
    assert r.ok and isinstance(r.data, list)
    ok(f"CandidateApi.get_all — {len(r.data)} candidate(s)")
except Exception as e:
    fail("CandidateApi.get_all", str(e))

try:
    r = capi.get_education_levels()
    assert r.ok and len(r.data) == 4
    edu = r.data
    ok(f"CandidateApi.get_education_levels — {len(edu)} levels")
except Exception as e:
    fail("CandidateApi.get_education_levels", str(e))
    edu = VALID_EDUCATION_LEVELS

try:
    r = capi.create(
        "admin", "API Cand", "API_CAND_NID_001", "1982-07-20", "M",
        edu[0], "API Party", "Manifesto", "Kampala", "0700", "c@c.com",
        False, 8,
    )
    assert r.ok; api_cid = r.data["id"]
    ok(f"CandidateApi.create — ID: {api_cid}")
except Exception as e:
    fail("CandidateApi.create", str(e)); api_cid = None

try:
    r = capi.create("admin","C","DUP","1982-07-20","M",edu[0],"P","","","","",True,0)
    assert not r.ok
    ok("CandidateApi.create — criminal record returns failure")
except Exception as e:
    fail("CandidateApi.create criminal", str(e))

if api_cid:
    try:
        r = capi.update("admin", api_cid, {"party": "Updated Party"})
        assert r.ok and r.data["party"] == "Updated Party"
        ok("CandidateApi.update — success")
    except Exception as e:
        fail("CandidateApi.update", str(e))

    for field, term, kwargs in [
        ("name",       "API Cand", {"term":"API Cand"}),
        ("party",      "Updated",  {"term":"Updated"}),
        ("education",  edu[0],     {"term":edu[0]}),
        ("age_range",  None,       {"min_age":35,"max_age":55}),
    ]:
        try:
            r = capi.search(field, **kwargs)
            assert r.ok and isinstance(r.data, list)
            ok(f"CandidateApi.search('{field}')")
        except Exception as e:
            fail(f"CandidateApi.search('{field}')", str(e))

    try:
        r = capi.delete("admin", api_cid)
        assert r.ok and not r.data["is_active"]
        ok("CandidateApi.delete — deactivated")
    except Exception as e:
        fail("CandidateApi.delete", str(e))


section("13. API — StationApi")

reset_db()
sapi = StationApi()

try:
    r = sapi.get_all()
    assert r.ok and isinstance(r.data, list)
    assert all("registered_count" in s for s in r.data)
    ok(f"StationApi.get_all — {len(r.data)} station(s), registered_count present")
except Exception as e:
    fail("StationApi.get_all", str(e))

try:
    r = sapi.create("admin","API Station","API Location","API Region",
                    300,"API Supervisor","0700000022","08:00","17:00")
    assert r.ok; api_sid = r.data["id"]
    ok(f"StationApi.create — ID: {api_sid}")
except Exception as e:
    fail("StationApi.create", str(e)); api_sid = None

try:
    r = sapi.create("admin","","loc","reg",100,"sup","070","08:00","17:00")
    assert not r.ok
    ok("StationApi.create — empty name returns failure")
except Exception as e:
    fail("StationApi.create empty name", str(e))

if api_sid:
    try:
        r = sapi.update("admin", api_sid, {"capacity": 400})
        assert r.ok and r.data["capacity"] == 400
        ok("StationApi.update — success")
    except Exception as e:
        fail("StationApi.update", str(e))

    try:
        r = sapi.delete("admin", api_sid)
        assert r.ok and not r.data["is_active"]
        ok("StationApi.delete — deactivated")
    except Exception as e:
        fail("StationApi.delete", str(e))


section("14. API — PositionApi")

reset_db()
papi = PositionApi()

try:
    r = papi.get_all()
    assert r.ok and isinstance(r.data, list)
    ok(f"PositionApi.get_all — {len(r.data)} position(s)")
except Exception as e:
    fail("PositionApi.get_all", str(e))

try:
    r = papi.create("admin","API Position","Desc","national",2,28)
    assert r.ok; api_pos_id = r.data["id"]
    ok(f"PositionApi.create — ID: {api_pos_id}")
except Exception as e:
    fail("PositionApi.create", str(e)); api_pos_id = None

try:
    r = papi.create("admin","","d","national",1,25)
    assert not r.ok
    ok("PositionApi.create — empty title returns failure")
except Exception as e:
    fail("PositionApi.create empty title", str(e))

if api_pos_id:
    try:
        r = papi.update("admin", api_pos_id, {"max_winners": 3})
        assert r.ok and r.data["max_winners"] == 3
        ok("PositionApi.update — success")
    except Exception as e:
        fail("PositionApi.update", str(e))

    try:
        # api_pos_id is position 1 (President) which is in the open poll.
        # Create a fresh unlinked position to test deactivation.
        temp_pos = papi.create("admin", "Temp Del Pos", "D", "local", 1, 18)
        assert temp_pos.ok
        r = papi.delete("admin", temp_pos.data["id"])
        assert r.ok and not r.data["is_active"]
        ok("PositionApi.delete — deactivated")
    except Exception as e:
        fail("PositionApi.delete", str(e))


section("15. API — PollApi")

reset_db()
poll_api = PollApi()

try:
    r = poll_api.get_all()
    assert r.ok and isinstance(r.data, list)
    ok(f"PollApi.get_all — {len(r.data)} poll(s)")
except Exception as e:
    fail("PollApi.get_all", str(e))

try:
    r = poll_api.get_create_form_data()
    assert r.ok and "positions" in r.data and "stations" in r.data
    ok("PollApi.get_create_form_data — positions and stations present")
except Exception as e:
    fail("PollApi.get_create_form_data", str(e))

try:
    r = poll_api.create(
        "admin","API Poll","Desc","General",
        "2026-09-01","2026-09-02",[1],[1],
    )
    assert r.ok and r.data["status"] == "draft"
    api_poll_id = r.data["id"]
    ok(f"PollApi.create — ID: {api_poll_id}, status: draft")
except Exception as e:
    fail("PollApi.create", str(e)); api_poll_id = None

if api_poll_id:
    try:
        r = poll_api.update("admin", api_poll_id, {"title": "API Poll Updated"})
        assert r.ok
        ok("PollApi.update — success on draft")
    except Exception as e:
        fail("PollApi.update", str(e))

    try:
        r = poll_api.get_assign_candidates_data(api_poll_id)
        assert r.ok and "positions" in r.data
        pos_data = r.data["positions"]
        ok(f"PollApi.get_assign_candidates_data — {len(pos_data)} position(s)")
    except Exception as e:
        fail("PollApi.get_assign_candidates_data", str(e))

    try:
        r = poll_api.assign_candidates("admin", api_poll_id, 0, {1, 2}, [1, 2])
        assert r.ok
        ok("PollApi.assign_candidates — success")
    except Exception as e:
        fail("PollApi.assign_candidates", str(e))

    try:
        r = poll_api.open("admin", api_poll_id)
        assert r.ok and r.data["status"] == "open"
        ok("PollApi.open — status is now open")
    except Exception as e:
        fail("PollApi.open", str(e))

    try:
        r = poll_api.open("admin", api_poll_id)
        assert not r.ok
        ok("PollApi.open — already open returns failure")
    except Exception as e:
        fail("PollApi.open already open", str(e))

    try:
        r = poll_api.get_results(api_poll_id)
        assert r.ok and "turnout" in r.data and "position_results" in r.data
        ok(f"PollApi.get_results — turnout: {r.data['turnout']}%")
    except Exception as e:
        fail("PollApi.get_results", str(e))

    try:
        r = poll_api.get_station_wise_results(api_poll_id)
        assert r.ok and "stations" in r.data
        ok(f"PollApi.get_station_wise_results — {len(r.data['stations'])} station(s)")
    except Exception as e:
        fail("PollApi.get_station_wise_results", str(e))

    try:
        r = poll_api.close("admin", api_poll_id)
        assert r.ok and r.data["status"] == "closed"
        ok("PollApi.close — status is now closed")
    except Exception as e:
        fail("PollApi.close", str(e))

    try:
        r = poll_api.close("admin", api_poll_id)
        assert not r.ok
        ok("PollApi.close — already closed returns failure")
    except Exception as e:
        fail("PollApi.close already closed", str(e))

    try:
        r = poll_api.delete("admin", api_poll_id)
        assert r.ok
        ok("PollApi.delete — success")
    except Exception as e:
        fail("PollApi.delete", str(e))

try:
    r = poll_api.get_results(99999)
    assert not r.ok
    ok("PollApi.get_results — nonexistent poll returns failure")
except Exception as e:
    fail("PollApi.get_results nonexistent", str(e))


section("16. API — VoterAdminApi")

reset_db()
vadmin = VoterAdminApi()

try:
    r = vadmin.get_all()
    assert r.ok and isinstance(r.data, list)
    ok(f"VoterAdminApi.get_all — {len(r.data)} voter(s)")
except Exception as e:
    fail("VoterAdminApi.get_all", str(e))

try:
    r = vadmin.get_unverified()
    assert r.ok and isinstance(r.data, list)
    ok(f"VoterAdminApi.get_unverified — {len(r.data)} unverified")
except Exception as e:
    fail("VoterAdminApi.get_unverified", str(e))

try:
    # Make voter 1 unverified
    from Backend.storage import JsonStore as JS3
    JS3("data/voters.json").update(1, {"is_verified": False})
    reset_singletons(); vadmin = VoterAdminApi()

    r = vadmin.verify("admin", 1)
    assert r.ok and r.data["is_verified"]
    ok("VoterAdminApi.verify — success")
except Exception as e:
    fail("VoterAdminApi.verify", str(e))

try:
    r = vadmin.verify("admin", 1)   # already verified
    assert not r.ok
    ok("VoterAdminApi.verify — already verified returns failure")
except Exception as e:
    fail("VoterAdminApi.verify already", str(e))

try:
    JS3("data/voters.json").update(1, {"is_verified": False})
    reset_singletons(); vadmin = VoterAdminApi()
    r = vadmin.verify_all("admin")
    assert r.ok and r.data["count"] >= 1
    ok(f"VoterAdminApi.verify_all — verified {r.data['count']} voter(s)")
except Exception as e:
    fail("VoterAdminApi.verify_all", str(e))

try:
    r = vadmin.deactivate("admin", 1)
    assert r.ok and not r.data["is_active"]
    ok("VoterAdminApi.deactivate — success")
except Exception as e:
    fail("VoterAdminApi.deactivate", str(e))

try:
    r = vadmin.deactivate("admin", 1)   # already deactivated
    assert not r.ok
    ok("VoterAdminApi.deactivate — already inactive returns failure")
except Exception as e:
    fail("VoterAdminApi.deactivate already", str(e))

# Restore voter 1
JS3("data/voters.json").update(1, {"is_active": True, "is_verified": True})
reset_singletons(); vadmin = VoterAdminApi()

for field, term in [("name","Charis"),("card","M5RR09Y41JJY"),
                    ("national_id","CMx36483902883"),("station","1")]:
    try:
        r = vadmin.search(field, term)
        assert r.ok and isinstance(r.data, list)
        ok(f"VoterAdminApi.search('{field}') — {len(r.data)} result(s)")
    except Exception as e:
        fail(f"VoterAdminApi.search('{field}')", str(e))

try:
    r = vadmin.search("invalid_field", "x")
    assert not r.ok
    ok("VoterAdminApi.search — invalid field returns failure")
except Exception as e:
    fail("VoterAdminApi.search invalid field", str(e))


section("17. API — AdminManagementApi")

reset_db()
amgmt = AdminManagementApi()
super_admin = {"id": 999, "username": "root", "role": "super_admin"}

try:
    r = amgmt.get_all()
    assert r.ok and isinstance(r.data, list)
    ok(f"AdminManagementApi.get_all — {len(r.data)} admin(s)")
except Exception as e:
    fail("AdminManagementApi.get_all", str(e))

try:
    r = amgmt.create(super_admin,"api_adm","securepass99","API Admin","a@a.com","auditor")
    assert r.ok; new_aid = r.data["id"]
    ok(f"AdminManagementApi.create — ID: {new_aid}")
except Exception as e:
    fail("AdminManagementApi.create", str(e)); new_aid = None

try:
    non_super = {"id":2,"username":"off","role":"election_officer"}
    r = amgmt.create(non_super,"x","pass123","X","x@x.com","auditor")
    assert not r.ok
    ok("AdminManagementApi.create — non-super returns failure")
except Exception as e:
    fail("AdminManagementApi.create non-super", str(e))

if new_aid:
    try:
        r = amgmt.deactivate(super_admin, new_aid)
        assert r.ok and not r.data["is_active"]
        ok("AdminManagementApi.deactivate — success")
    except Exception as e:
        fail("AdminManagementApi.deactivate", str(e))

try:
    r = amgmt.deactivate(super_admin, super_admin["id"])
    assert not r.ok
    ok("AdminManagementApi.deactivate — self-deactivate returns failure")
except Exception as e:
    fail("AdminManagementApi.deactivate self", str(e))


section("18. API — VoterApi (full voting flow)")

reset_db()
auth2 = AuthApi()

# Register and verify a fresh voter for clean voting tests
try:
    r = auth2.register_voter(
        "Flow Voter","FLOW_NID_001","1993-08-12","F",
        "Serere","0700000033","flow@test.com",
        "flowpass123","flowpass123",1,
    )
    assert r.ok; flow_card = r.data["voter_card_number"]
    flow_vid  = JS3("data/voters.json").find_one(voter_card_number=flow_card)["id"]
    JS3("data/voters.json").update(flow_vid, {"is_verified": True})
    reset_singletons()
    r2 = auth2.login_voter(flow_card, "flowpass123")
    assert r2.ok; flow_voter = r2.data
    ok(f"VoterApi setup — voter registered, verified, logged in")
except Exception as e:
    fail("VoterApi setup", str(e)); flow_voter = None

if flow_voter:
    vapi2 = VoterApi()

    try:
        r = vapi2.get_open_polls(flow_voter)
        assert r.ok and isinstance(r.data, list)
        for p in r.data:
            assert "already_voted" in p
            for pos in p["positions"]:
                assert "candidate_details" in pos
        ok(f"VoterApi.get_open_polls — {len(r.data)} open poll(s), enriched")
    except Exception as e:
        fail("VoterApi.get_open_polls", str(e))

    try:
        r = vapi2.get_available_polls(flow_voter)
        assert r.ok and isinstance(r.data, list)
        available = r.data
        ok(f"VoterApi.get_available_polls — {len(available)} available")
    except Exception as e:
        fail("VoterApi.get_available_polls", str(e)); available = []

    if available:
        poll = available[0]
        sels = [
            {
                "position_id":  pos["position_id"],
                "candidate_id": pos["candidate_details"][0]["id"] if pos["candidate_details"] else None,
                "abstained":    not bool(pos["candidate_details"]),
            }
            for pos in poll["positions"]
        ]
        try:
            r = vapi2.cast_vote(flow_voter, poll["id"], sels)
            assert r.ok
            flow_voter.setdefault("has_voted_in",[]).append(poll["id"])
            ok(f"VoterApi.cast_vote — success: {r.message}")
        except Exception as e:
            fail("VoterApi.cast_vote", str(e))

        try:
            r = vapi2.cast_vote(flow_voter, poll["id"], sels)
            assert not r.ok
            ok("VoterApi.cast_vote — double vote returns failure")
        except Exception as e:
            fail("VoterApi.cast_vote double", str(e))

    try:
        r = vapi2.cast_vote(flow_voter, 99999, [])
        assert not r.ok
        ok("VoterApi.cast_vote — nonexistent poll returns failure")
    except Exception as e:
        fail("VoterApi.cast_vote nonexistent poll", str(e))

    try:
        r = vapi2.get_voting_history(flow_voter)
        assert r.ok and isinstance(r.data, list)
        ok(f"VoterApi.get_voting_history — {len(r.data)} poll(s) in history")
    except Exception as e:
        fail("VoterApi.get_voting_history", str(e))

    try:
        r = vapi2.get_closed_results()
        assert r.ok and isinstance(r.data, list)
        ok(f"VoterApi.get_closed_results — {len(r.data)} closed poll(s)")
    except Exception as e:
        fail("VoterApi.get_closed_results", str(e))

    try:
        r = vapi2.get_profile(flow_voter)
        assert r.ok
        assert "station_name" in r.data and "polls_voted_in" in r.data
        ok(f"VoterApi.get_profile — station: {r.data['station_name']}, "
           f"polls voted: {r.data['polls_voted_in']}")
    except Exception as e:
        fail("VoterApi.get_profile", str(e))

    try:
        r = vapi2.change_password(flow_voter,"flowpass123","newflowpass99","newflowpass99")
        assert r.ok
        ok("VoterApi.change_password — success")
    except Exception as e:
        fail("VoterApi.change_password", str(e))

    try:
        r = vapi2.change_password(flow_voter,"wrongoldpass","newflowpass99","newflowpass99")
        assert not r.ok
        ok("VoterApi.change_password — wrong old pass returns failure")
    except Exception as e:
        fail("VoterApi.change_password bad old", str(e))

    try:
        r = vapi2.change_password(flow_voter,"newflowpass99","short","short")
        assert not r.ok
        ok("VoterApi.change_password — too short returns failure")
    except Exception as e:
        fail("VoterApi.change_password too short", str(e))

    try:
        r = vapi2.change_password(flow_voter,"newflowpass99","newpass99","different")
        assert not r.ok
        ok("VoterApi.change_password — mismatch returns failure")
    except Exception as e:
        fail("VoterApi.change_password mismatch", str(e))


section("19. API — StatsApi")

reset_db()
stats = StatsApi()

try:
    r = stats.get_detailed_statistics()
    assert r.ok
    d = r.data
    required = ["overview","gender_counts","age_groups","station_load","party_counts","edu_counts","total_voters"]
    missing  = [k for k in required if k not in d]
    assert not missing, f"Missing keys: {missing}"
    ov = d["overview"]
    assert all(k in ov for k in ["total_candidates","total_voters","total_stations",
                                   "total_polls","total_votes","open_polls"])
    ok(f"StatsApi.get_detailed_statistics — all keys present, "
       f"{ov['total_voters']} voter(s), {ov['total_votes']} vote(s)")
except Exception as e:
    fail("StatsApi.get_detailed_statistics", str(e))

for filter_type, value in [("recent",""),("all",""),("user","admin"),("action","LOGIN")]:
    try:
        r = stats.get_audit_log(filter_type, value)
        assert r.ok and "entries" in r.data and "action_types" in r.data
        ok(f"StatsApi.get_audit_log('{filter_type}') — {len(r.data['entries'])} entries")
    except Exception as e:
        fail(f"StatsApi.get_audit_log('{filter_type}')", str(e))


# ─────────────────────────────────────────────────────────────────────────────
# GROUP 4 — Frontend import chain + class structure
# ─────────────────────────────────────────────────────────────────────────────
section("20. Frontend — import chain")

reset_db()
try:
    from Frontend.colors import RESET, BOLD, THEME_ADMIN, THEME_VOTER
    ok("colors.py — imports OK")
except Exception as e:
    fail("colors.py", str(e))

try:
    from Frontend.ui import (header, subheader, menu_item, prompt, masked_input,
                              pause, error, success, warning, info,
                              status_badge, table_header, table_divider, clear_screen)
    ok("ui.py — imports OK")
except Exception as e:
    fail("ui.py", str(e))

try:
    from Frontend.security import hash_password
    assert hash_password("test") == hash_password("test")
    assert hash_password("a") != hash_password("b")
    ok("security.py — hash_password deterministic and unique")
except Exception as e:
    fail("security.py", str(e))

try:
    import Frontend.stats_results as sr
    ok("stats_results.py — imports OK (stub)")
except Exception as e:
    fail("stats_results.py", str(e))

try:
    from Frontend.auth_service import admin_login, voter_login, register_voter
    ok("auth_service.py — module-level functions importable")
except Exception as e:
    fail("auth_service.py", str(e))

try:
    from Frontend.admin_dashboard import admin_dashboard
    ok("admin_dashboard.py — admin_dashboard() importable")
except Exception as e:
    fail("admin_dashboard.py", str(e))

try:
    from Frontend.voter_dashboard import voter_dashboard
    ok("voter_dashboard.py — voter_dashboard() importable")
except Exception as e:
    fail("voter_dashboard.py", str(e))

try:
    from Frontend.main import login, main
    ok("main.py — login() and main() importable")
except Exception as e:
    fail("main.py", str(e))


section("21. Frontend — class structure (AST check)")

EXPECTED_CLASSES = {
    "Backend/api.py": [
        "ApiResult","_CandidateLookup","_PollEnricher","_VoteTallier",
        "AuthApi","CandidateApi","StationApi","PositionApi","PollApi",
        "VoterAdminApi","AdminManagementApi","VoterApi","StatsApi",
    ],
    "Frontend/admin_dashboard.py": [
        "Renderer","CandidateScreens","StationScreens","PositionScreens",
        "PollScreens","VoterManagementScreens","AdminManagementScreens",
        "StatsScreens","AdminDashboard",
    ],
    "Frontend/voter_dashboard.py": [
        "VoterRenderer","PollBrowsingScreens","VotingScreen",
        "ResultsScreens","ProfileScreens","VoterDashboard",
    ],
    "Frontend/auth_service.py": ["AuthRenderer","AuthScreens"],
}

for filepath, expected in EXPECTED_CLASSES.items():
    try:
        with open(filepath) as f:
            tree = ast.parse(f.read())
        found   = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
        missing = [c for c in expected if c not in found]
        extra   = found - set(expected)   # extra classes are fine
        if missing:
            fail(f"{filepath} — missing classes: {missing}")
        else:
            ok(f"{filepath.split('/')[-1]} — all {len(expected)} expected classes present")
    except Exception as e:
        fail(f"{filepath} AST check", str(e))


section("22. Frontend — purity (no forbidden patterns)")

FORBIDDEN_PATTERNS = [
    (r"import datetime",         "datetime logic in frontend"),
    (r"import hashlib",          "hashing logic in frontend"),
    (r"\bJsonStore\b",           "direct DB access in frontend"),
    (r"from Backend\.polls",     "direct polls import"),
    (r"from Backend\.voters",    "direct voters import"),
    (r"from Backend\.candidate", "direct candidate import"),
    (r"from Backend\.station",   "direct station import"),
    (r"from Backend\.admin_m",   "direct admin_management import"),
    (r"from Backend\.audits",    "direct audits import"),
    (r"from Backend\.voting",    "direct voting_service import"),
    (r"from Backend\.position",  "direct position import"),
    (r"from Backend\.storage",   "direct storage import"),
]

for filepath in ["Frontend/admin_dashboard.py",
                 "Frontend/voter_dashboard.py",
                 "Frontend/auth_service.py"]:
    try:
        with open(filepath) as f:
            src = f.read()
        violations = [label for pattern, label in FORBIDDEN_PATTERNS
                      if re.search(pattern, src)]
        if violations:
            fail(f"{filepath.split('/')[-1]} — VIOLATIONS: {violations}")
        else:
            ok(f"{filepath.split('/')[-1]} — clean (no forbidden patterns)")
    except Exception as e:
        fail(f"{filepath} purity check", str(e))


# ─────────────────────────────────────────────────────────────────────────────
# SUMMARY
# ─────────────────────────────────────────────────────────────────────────────
print()
print("═" * 60)
total = PASS + FAIL
print(f"  \033[1mResults:  {PASS}/{total} passed"
      + (f"   \033[31m({FAIL} FAILED)\033[0m" if FAIL else "  \033[32m — ALL PASS ✓\033[0m"))
print("═" * 60)

# Clean up: restore original DB
shutil.copy("test_clean_db.json", "database.json")
os.remove("test_clean_db.json")

if FAIL:
    sys.exit(1)
