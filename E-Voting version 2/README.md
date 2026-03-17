# National E-Voting System — Refactoring Report

**Course:** Software Construction &nbsp;·&nbsp; **Program:** BsCS Year 3, 2 &nbsp;·&nbsp; **Semester:** Easter 2026

---

## Team Members

| No. | Name | Student Number |
|-----|------|---------------|
| 1 | Nathaniel Mugenyi | M24B23/027 |
| 2 | Kasule Ezra Evans | S24B23/036 |
| 3 | Naddunga Carol | S24B23/038 |
| 4 | Opol Charis | S24B23/003 |

---

## 1. Original Problem

The original application (`e_voting_console_app.py`, ~1,633 lines) was a single-file monolith. All UI rendering, business logic, data persistence, authentication, and CRUD operations were packed into one file using global variables and procedural functions. This violated every modular design principle — there was no separation of concerns, no encapsulation, and no testability. A change to one feature risked breaking unrelated parts of the system, and parallel development by multiple team members was practically impossible.

---

## 2. Initial Audit and Task Allocation

Before writing a single line of refactored code, the team conducted a comprehensive review of the monolith, documented in `Audit.md`. Every responsibility was identified, named, and assigned to a team member. This upfront audit was essential — it meant each developer could work on their modules independently without stepping on each other's changes.

### Module Ownership

| Module | Owner |
|--------|-------|
| UI helpers (`ui.py`, `colors.py`) | Carol |
| Data storage (`api_engine.py`, `storage.py`) | Carol |
| Login and voter registration (`auth_service.py`) | Carol |
| Admin dashboard | Carol |
| Candidate management — Create, Read, Search, Update, Delete | Ezra |
| Voting station management — Create, Read, Update, Delete | Ezra |
| Position management — Create, Read, Update, Delete | Ezra |
| Poll management — Create, Read, Update, Assign, Open, Close | Charis |
| Voter management — Verify, View, Deactivate, Search | Charis |
| Admin account management — View, Create, Deactivate | Charis |
| Voting process — Voter dashboard, cast vote, voting history, closed poll results, voter profile, change password | Nathaniel |
| Stats and results — Poll results, detailed statistics, station-wise results, audit log | Nathaniel |
| Main application entry point (`main.py`) | Nathaniel |

### Issues Identified During Audit

- No validation on numeric inputs, dates of birth, or phone numbers
- Inconsistent variable naming throughout the monolith
- Business rules (age limits, criminal record checks, duplicate detection) embedded directly inside UI functions
- No separation between data access and business logic
- 15+ global variables carrying state across the entire application

---

## 3. Refactored Project Structure

```
E-Voting-App/
├── database.json                   ← Single JSON file acting as the database
│
├── Backend/
│   ├── __init__.py                 ← Marks Backend as a Python package
│   ├── api_engine.py               ← Core DatabaseEngine: reads and writes JSON
│   ├── storage.py                  ← JsonStore adapter over DatabaseEngine
│   ├── api.py                      ← Public API layer: one class per domain
│   ├── admin_management.py         ← Admin account command classes
│   ├── voters_management.py        ← Voter command classes
│   ├── candidate_management.py     ← Candidate command classes
│   ├── polls_management.py         ← Poll lifecycle command classes
│   ├── position_management.py      ← Position command classes
│   ├── station_management.py       ← Station command classes
│   ├── voting_service.py           ← Voter auth, vote casting, password changes
│   └── audits.py                   ← Audit log command classes
│
└── Frontend/
    ├── main.py                     ← Entry point: login menu routing
    ├── auth_service.py             ← Login and registration screens
    ├── admin_dashboard.py          ← Admin menu — 32 options, section classes
    ├── voter_dashboard.py          ← Voter menu — 7 options
    ├── stats_results.py            ← Results and statistics screens
    ├── ui.py                       ← Shared terminal rendering helpers
    ├── colors.py                   ← ANSI colour codes and theme constants
    └── security.py                 ← Password hashing utility
```

**To run the application:**
```bash
cd Frontend
python main.py
```

---

## 4. Design Decisions

### 4.1 Modular Design

The monolith was split strictly by **single responsibility**. Every file handles exactly one area of concern and nothing else. No module contains logic that belongs to another module.

| Module | Single Responsibility |
|--------|-----------------------|
| `api_engine.py` | Read and write the JSON file — nothing else |
| `storage.py` | Adapt the engine into a clean `JsonStore` interface |
| `api.py` | Route frontend requests to the correct backend command class |
| `Backend/*_management.py` | Enforce business rules and execute one CRUD operation per class |
| `auth_service.py` | Collect login/registration input and call the backend |
| `admin_dashboard.py` | Display admin menus and collect admin input |
| `voter_dashboard.py` | Display voter menus and collect voter input |
| `ui.py` | Terminal rendering only — headers, prompts, tables, colours |

### 4.2 Object-Oriented Design

The backend uses the **Command Pattern**. Every distinct operation is its own class with a single `execute()` method. This makes each operation independently testable, readable, and extensible.

```python
# One class, one operation, one responsibility
class VerifyVoter:
    def execute(self, voter_id: int) -> dict:
        voter = GetVoter().execute(voter_id)
        _require_voter_is_not_yet_verified(voter)
        return self._voter_store.update(voter_id, {"is_verified": True})
```

The frontend and API layer use **composition** rather than inheritance. Dashboard classes hold references to API classes injected at construction time — they do not subclass anything:

```python
class AdminDashboard:
    def __init__(self) -> None:
        self._candidates = CandidateScreens(CandidateApi(), Renderer())
        self._stations   = StationScreens(StationApi(),   Renderer())
        self._polls      = PollScreens(PollApi(),         Renderer())
        # ...
```

The API layer returns an `ApiResult` — a **frozen dataclass** (value object) that guarantees the frontend always receives a consistent `ok / data / message` structure:

```python
@dataclass(frozen=True)
class ApiResult:
    ok:      bool
    data:    Any  = field(default_factory=dict)
    message: str  = ""
```

### 4.3 Separation of Concerns

The architecture enforces a strict four-layer separation. Each layer communicates only with the layer directly below it.

```
┌──────────────────────────────────────────────────────┐
│  UI Layer         ui.py, colors.py                   │  ← Rendering only
├──────────────────────────────────────────────────────┤
│  Controller Layer admin_dashboard.py                 │
│                   voter_dashboard.py                 │  ← Input collection
│                   auth_service.py                    │    and display only
├──────────────────────────────────────────────────────┤
│  API Layer        Backend/api.py                     │  ← Orchestrates backend
│                                                      │    calls, returns ApiResult
├──────────────────────────────────────────────────────┤
│  Logic Layer      Backend/*_management.py            │  ← Business rules
│                   Backend/voting_service.py          │    and invariants
├──────────────────────────────────────────────────────┤
│  Data Layer       Backend/storage.py                 │  ← Storage only
│                   Backend/api_engine.py              │
│                   database.json                      │
└──────────────────────────────────────────────────────┘
```

**The frontend never imports any backend module except `api.py`.** This was verified programmatically — no forbidden import patterns exist in any frontend file.

**The backend never calls `print()` or `input()`.** All terminal I/O is strictly a frontend concern.

**`JsonStore` is the sole gateway to the database.** No business logic class ever calls `open()`, `json.load()`, or `json.dump()` directly.

### 4.4 Clean Code

**Invariants as named functions.** Every business rule is extracted into a clearly named function that raises `ValueError` if violated. This makes intent explicit and keeps `execute()` methods readable:

```python
def _require_candidate_age_is_within_bounds(age: int) -> None:
    if age < MIN_CANDIDATE_AGE:
        raise ValueError(f"Candidate must be at least {MIN_CANDIDATE_AGE} years old.")

def _require_no_criminal_record(has_criminal_record: bool) -> None:
    if has_criminal_record:
        raise ValueError("Candidates with criminal records are not eligible.")
```

**Meaningful names throughout.** Classes like `DeactivateCandidate`, `VerifyAllVoters`, and `AssignCandidates` state their purpose without any comment. Fields use full descriptive names (`voter_card_number`, `has_voted_in`, `is_verified`) rather than abbreviations.

**No global state.** The original application used 15+ global variables (`candidates`, `voters`, `current_user`, etc.). The refactored version passes all state explicitly as parameters or through the data layer.

**No duplication.** The `_VoteTallier` helper class is composed into `PollApi` and `VoterApi` so the vote-counting logic is written once. The `Renderer` class is composed into every frontend section class so display helpers are defined once. Shared UI functions (`header()`, `prompt()`, `status_badge()`) are defined once in `ui.py` and imported everywhere.

**Input validation with clear error messages.** Dates, numbers, and constrained choices (gender, education level, position level, admin role) are all validated in the backend before any data is written. The frontend only collects raw strings and hands them to the API.

---

## 5. SOLID Principles Applied

| Principle | How it was applied |
|-----------|-------------------|
| **Single Responsibility** | One class per operation (`CreatePoll`, `VerifyVoter`, `DeactivateAdmin`). One file per domain. |
| **Open/Closed** | New operations are added by creating a new command class — no existing class is modified. |
| **Encapsulation** | `JsonStore` hides all file I/O. `AdminStore`, `VoterStore`, etc. hide their storage instances behind class methods. `ApiResult` is frozen and cannot be mutated. |
| **Composition over Inheritance** | `AdminDashboard` composes `CandidateScreens`, `PollScreens`, etc. `PollApi` composes `_VoteTallier` and `_PollEnricher`. No class subclasses any other for code reuse. |
| **Invariants** | Every business rule (`_require_valid_dates`, `_require_no_criminal_record`, `_require_voter_can_cast_a_vote`) is isolated in a named function and enforced before any state change. |

---

## 6. How the Architecture Works End-to-End

When the admin clicks "Create Candidate" (option 1), here is the complete call chain:

```
AdminDashboard.run()
  → CandidateScreens.create(current_user)     # collects input from terminal
      → CandidateApi.create(...)              # api.py — orchestrates
          → CreateCandidate(created_by).execute(...)   # enforces invariants
              → _require_no_criminal_record()
              → _require_candidate_age_is_within_bounds()
              → _require_national_id_is_unique()
              → CandidateStore.get().insert(new_candidate)  # writes to DB
          → LogAuditEntry().execute(...)      # records the action
      → returns ApiResult(ok=True, data=candidate, message="...")
  → Renderer.show(result)                    # prints success or error
```

Each layer does exactly one thing. The frontend never knows what rules were checked. The backend never knows what was printed on screen.

---

## 7. Testing

A comprehensive integration test suite (`test_full.py`) was written covering all 22 groups of functionality:

- Storage layer — `DatabaseEngine` and `JsonStore`
- All 9 backend domains — admin, voter, candidate, station, position, poll, voting service, audits
- All 10 API classes — `AuthApi`, `CandidateApi`, `StationApi`, `PositionApi`, `PollApi`, `VoterAdminApi`, `AdminManagementApi`, `VoterApi`, `StatsApi`, and `ApiResult`
- Frontend import chain — all 8 frontend files import cleanly
- Class structure — AST-verified presence of all 30 expected classes
- Frontend purity — programmatically confirmed no forbidden backend imports in any frontend file

**Result: 184/184 tests pass.**

To run the tests from the project root:
```bash
python test_full.py
```

---

## 8. Working Application

The refactored application behaves identically to the original monolith:

- Same 4-option login menu (Admin, Voter, Register, Exit)
- Same 32-option admin dashboard with identical section groupings
- Same 7-option voter dashboard
- Same prompts, same validation messages, same output formatting
- Same password masking with `*` characters
- Same ANSI colour theme throughout
- All original features functional: candidate eligibility checks, poll lifecycle, ballot casting with duplicate prevention, result tallying with bar charts and turnout statistics, role-based access for four admin types plus voters
