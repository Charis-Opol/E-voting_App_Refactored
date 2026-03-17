"""
admin_dashboard.py

Admin dashboard — menu routing and terminal rendering only.

Design:
    - One class per section (SRP).
    - AdminDashboard composes all section screens via dependency injection.
    - Renderer is a shared display helper (composition, not inheritance).
    - No logic, no decisions on data — only input collection and display.

Classes:
    Renderer                — shared terminal rendering helpers
    CandidateScreens        — candidate management screens
    StationScreens          — station management screens
    PositionScreens         — position management screens
    PollScreens             — poll lifecycle and candidate assignment screens
    VoterManagementScreens  — admin-side voter management screens
    AdminManagementScreens  — admin account screens
    StatsScreens            — results, statistics, audit log screens
    AdminDashboard          — main menu loop; composes all section classes
"""

from ui import (clear_screen, header, subheader, menu_item, prompt, masked_input,
                pause, error, success, warning, info, status_badge,
                table_header, table_divider)
from colors import (RESET, BOLD, DIM, GREEN, RED, YELLOW, GRAY,
                    BG_GREEN, BLACK, BRIGHT_WHITE, BRIGHT_YELLOW,
                    THEME_ADMIN, THEME_ADMIN_ACCENT)

from Backend.api import (
    ApiResult,
    AuthApi, CandidateApi, StationApi, PositionApi, PollApi,
    VoterAdminApi, AdminManagementApi, StatsApi,
)


# ── Shared rendering helper ───────────────────────────────────────────────────

class Renderer:
    """
    Terminal display utilities composed into every screen class.
    Knows nothing about data or business rules — only how to print.
    """

    def show(self, result: ApiResult) -> None:
        """Print the result message in the appropriate colour."""
        print()
        if result.ok:
            success(result.message)
        else:
            error(result.message)

    def pick_from_list(self, items: list, label_fn, title: str) -> int | None:
        """
        Display a numbered list and return the id of the chosen item,
        or None if the input is invalid or the id is not in the list.
        """
        if not items:
            return None
        print()
        for item in items:
            print(f"  {THEME_ADMIN}{item['id']}.{RESET} {label_fn(item)}")
        try:
            return int(prompt(f"\nEnter {title} ID: "))
        except ValueError:
            error("Invalid input.")
            return None

    def status(self, is_active: bool, true_label: str = "Active",
               false_label: str = "Inactive") -> str:
        return status_badge(true_label, True) if is_active else status_badge(false_label, False)

    def poll_colour(self, status: str) -> str:
        return GREEN if status == "open" else (YELLOW if status == "draft" else RED)


# ── Section screens ───────────────────────────────────────────────────────────

class CandidateScreens:
    """All candidate management screens."""

    def __init__(self, api: CandidateApi, renderer: Renderer) -> None:
        self._api      = api
        self._renderer = renderer

    def create(self, current_user: dict) -> None:
        clear_screen()
        header("CREATE NEW CANDIDATE", THEME_ADMIN)
        edu_levels = self._api.get_education_levels().data
        subheader("Education Levels", THEME_ADMIN_ACCENT)
        for i, level in enumerate(edu_levels, 1):
            print(f"    {THEME_ADMIN}{i}.{RESET} {level}")
        print()
        full_name   = prompt("Full Name: ")
        national_id = prompt("National ID: ")
        dob_str     = prompt("Date of Birth (YYYY-MM-DD): ")
        gender      = prompt("Gender (M/F/Other): ").upper()
        try:
            education = edu_levels[int(prompt("Select education level: ")) - 1]
        except (ValueError, IndexError):
            error("Invalid education choice."); pause(); return
        party       = prompt("Political Party/Affiliation: ")
        manifesto   = prompt("Brief Manifesto/Bio: ")
        address     = prompt("Address: ")
        phone       = prompt("Phone: ")
        email       = prompt("Email: ")
        has_criminal = prompt("Has Criminal Record? (yes/no): ").lower() == "yes"
        try:
            experience = int(prompt("Years of Experience: "))
        except ValueError:
            experience = 0
        self._renderer.show(self._api.create(
            current_user["username"], full_name, national_id, dob_str, gender,
            education, party, manifesto, address, phone, email, has_criminal, experience,
        ))
        pause()

    def view_all(self) -> None:
        clear_screen()
        header("ALL CANDIDATES", THEME_ADMIN)
        candidates = self._api.get_all().data
        if not candidates:
            print(); info("No candidates found."); pause(); return
        print()
        table_header(f"{'ID':<5} {'Name':<25} {'Party':<20} {'Age':<5} {'Education':<20} {'Status'}", THEME_ADMIN)
        table_divider(85, THEME_ADMIN)
        for c in candidates:
            print(f"  {c['id']:<5} {c['full_name']:<25} {c['party']:<20} {c['age']:<5} "
                  f"{c['education']:<20} {self._renderer.status(c['is_active'])}")
        print(f"\n  {DIM}Total: {len(candidates)}{RESET}")
        pause()

    def update(self, current_user: dict) -> None:
        clear_screen()
        header("UPDATE CANDIDATE", THEME_ADMIN)
        candidates = {c["id"]: c for c in self._api.get_all().data}
        if not candidates:
            print(); info("No candidates found."); pause(); return
        cid = self._renderer.pick_from_list(
            list(candidates.values()),
            lambda c: f"{c['full_name']} {DIM}({c['party']}){RESET}",
            "Candidate",
        )
        if cid not in candidates:
            error("Candidate not found."); pause(); return
        c = candidates[cid]
        info("Press Enter to keep current value\n")
        changes = {}
        for field, label in [("full_name","Full Name"),("party","Party"),
                               ("manifesto","Manifesto"),("phone","Phone"),
                               ("email","Email"),("address","Address")]:
            val = prompt(f"{label} [{str(c.get(field,''))[:50]}]: ")
            if val:
                changes[field] = val
        exp = prompt(f"Years Experience [{c['years_experience']}]: ")
        if exp:
            try:
                changes["years_experience"] = int(exp)
            except ValueError:
                warning("Invalid number, keeping old value.")
        if changes:
            self._renderer.show(self._api.update(current_user["username"], cid, changes))
        pause()

    def delete(self, current_user: dict) -> None:
        clear_screen()
        header("DELETE CANDIDATE", THEME_ADMIN)
        candidates = {c["id"]: c for c in self._api.get_all().data}
        if not candidates:
            print(); info("No candidates found."); pause(); return
        for c in candidates.values():
            print(f"  {THEME_ADMIN}{c['id']}.{RESET} {c['full_name']} "
                  f"{DIM}({c['party']}){RESET} {self._renderer.status(c['is_active'])}")
        cid = self._renderer.pick_from_list([], lambda x: "", "Candidate")
        if cid is None or cid not in candidates:
            error("Candidate not found."); pause(); return
        if prompt(f"Deactivate '{candidates[cid]['full_name']}'? (yes/no): ").lower() == "yes":
            self._renderer.show(self._api.delete(current_user["username"], cid))
        else:
            info("Cancelled.")
        pause()

    def search(self) -> None:
        clear_screen()
        header("SEARCH CANDIDATES", THEME_ADMIN)
        subheader("Search by", THEME_ADMIN_ACCENT)
        menu_item(1, "Name", THEME_ADMIN);  menu_item(2, "Party", THEME_ADMIN)
        menu_item(3, "Education Level", THEME_ADMIN); menu_item(4, "Age Range", THEME_ADMIN)
        choice = prompt("\nChoice: ")
        if choice == "1":
            result = self._api.search("name", term=prompt("Name: "))
        elif choice == "2":
            result = self._api.search("party", term=prompt("Party: "))
        elif choice == "3":
            edu_levels = self._api.get_education_levels().data
            for i, l in enumerate(edu_levels, 1):
                print(f"    {THEME_ADMIN}{i}.{RESET} {l}")
            try:
                edu    = edu_levels[int(prompt("Select: ")) - 1]
                result = self._api.search("education", term=edu)
            except (ValueError, IndexError):
                error("Invalid choice."); pause(); return
        elif choice == "4":
            try:
                min_a  = int(prompt("Min age: ")); max_a = int(prompt("Max age: "))
                result = self._api.search("age_range", min_age=min_a, max_age=max_a)
            except ValueError:
                error("Invalid input."); pause(); return
        else:
            error("Invalid choice."); pause(); return
        candidates = result.data
        if not candidates:
            print(); info("No candidates found.")
        else:
            print(f"\n  {BOLD}Found {len(candidates)} candidate(s):{RESET}")
            table_header(f"{'ID':<5} {'Name':<25} {'Party':<20} {'Age':<5} {'Education'}", THEME_ADMIN)
            table_divider(75, THEME_ADMIN)
            for c in candidates:
                print(f"  {c['id']:<5} {c['full_name']:<25} {c['party']:<20} {c['age']:<5} {c['education']}")
        pause()


class StationScreens:
    """All voting station management screens."""

    def __init__(self, api: StationApi, renderer: Renderer) -> None:
        self._api      = api
        self._renderer = renderer

    def create(self, current_user: dict) -> None:
        clear_screen()
        header("CREATE VOTING STATION", THEME_ADMIN)
        print()
        name     = prompt("Station Name: ")
        location = prompt("Location/Address: ")
        region   = prompt("Region/District: ")
        try:
            capacity = int(prompt("Voter Capacity: "))
        except ValueError:
            error("Invalid capacity."); pause(); return
        supervisor   = prompt("Supervisor Name: ")
        contact      = prompt("Contact Phone: ")
        opening_time = prompt("Opening Time (e.g. 08:00): ")
        closing_time = prompt("Closing Time (e.g. 17:00): ")
        self._renderer.show(self._api.create(
            current_user["username"], name, location, region, capacity,
            supervisor, contact, opening_time, closing_time,
        ))
        pause()

    def view_all(self) -> None:
        clear_screen()
        header("ALL VOTING STATIONS", THEME_ADMIN)
        stations = self._api.get_all().data
        if not stations:
            print(); info("No stations found."); pause(); return
        print()
        table_header(f"{'ID':<5} {'Name':<25} {'Location':<25} {'Region':<15} "
                     f"{'Cap.':<8} {'Reg.':<8} {'Status'}", THEME_ADMIN)
        table_divider(96, THEME_ADMIN)
        for s in stations:
            print(f"  {s['id']:<5} {s['name']:<25} {s['location']:<25} {s['region']:<15} "
                  f"{s['capacity']:<8} {s['registered_count']:<8} "
                  f"{self._renderer.status(s['is_active'])}")
        print(f"\n  {DIM}Total: {len(stations)}{RESET}")
        pause()

    def update(self, current_user: dict) -> None:
        clear_screen()
        header("UPDATE VOTING STATION", THEME_ADMIN)
        stations = {s["id"]: s for s in self._api.get_all().data}
        if not stations:
            print(); info("No stations found."); pause(); return
        sid = self._renderer.pick_from_list(
            list(stations.values()),
            lambda s: f"{s['name']} {DIM}- {s['location']}{RESET}",
            "Station",
        )
        if sid not in stations:
            error("Station not found."); pause(); return
        s = stations[sid]
        info("Press Enter to keep current value\n")
        changes = {}
        for field, label in [("name","Name"),("location","Location"),("region","Region"),
                               ("supervisor","Supervisor"),("contact_phone","Contact")]:
            val = prompt(f"{label} [{s.get(field,'')}]: ")
            if val:
                changes[field] = val
        cap = prompt(f"Capacity [{s['capacity']}]: ")
        if cap:
            try:
                changes["capacity"] = int(cap)
            except ValueError:
                warning("Invalid number, keeping old value.")
        if changes:
            self._renderer.show(self._api.update(current_user["username"], sid, changes))
        pause()

    def delete(self, current_user: dict) -> None:
        clear_screen()
        header("DELETE VOTING STATION", THEME_ADMIN)
        stations = {s["id"]: s for s in self._api.get_all().data}
        if not stations:
            print(); info("No stations found."); pause(); return
        for s in stations.values():
            print(f"  {THEME_ADMIN}{s['id']}.{RESET} {s['name']} "
                  f"{DIM}({s['location']}){RESET} {self._renderer.status(s['is_active'])}")
        sid = self._renderer.pick_from_list([], lambda x: "", "Station")
        if sid is None or sid not in stations:
            error("Station not found."); pause(); return
        if prompt(f"Confirm deactivation of '{stations[sid]['name']}'? (yes/no): ").lower() == "yes":
            self._renderer.show(self._api.delete(current_user["username"], sid))
        else:
            info("Cancelled.")
        pause()


class PositionScreens:
    """All position management screens."""

    def __init__(self, api: PositionApi, renderer: Renderer) -> None:
        self._api      = api
        self._renderer = renderer

    def create(self, current_user: dict) -> None:
        clear_screen()
        header("CREATE POSITION", THEME_ADMIN)
        print()
        title       = prompt("Position Title: ")
        description = prompt("Description: ")
        level       = prompt("Level (National/Regional/Local): ")
        try:
            seats = int(prompt("Number of winners/seats: "))
        except ValueError:
            error("Invalid number."); pause(); return
        min_age_in = prompt("Minimum candidate age [25]: ")
        min_age    = int(min_age_in) if min_age_in.isdigit() else 25
        self._renderer.show(
            self._api.create(current_user["username"], title, description, level, seats, min_age)
        )
        pause()

    def view_all(self) -> None:
        clear_screen()
        header("ALL POSITIONS", THEME_ADMIN)
        positions = self._api.get_all().data
        if not positions:
            print(); info("No positions found."); pause(); return
        print()
        table_header(f"{'ID':<5} {'Title':<25} {'Level':<12} {'Seats':<8} "
                     f"{'Min Age':<10} {'Status'}", THEME_ADMIN)
        table_divider(70, THEME_ADMIN)
        for p in positions:
            print(f"  {p['id']:<5} {p['title']:<25} {p['level']:<12} "
                  f"{p['max_winners']:<8} {p['min_candidate_age']:<10} "
                  f"{self._renderer.status(p['is_active'])}")
        print(f"\n  {DIM}Total: {len(positions)}{RESET}")
        pause()

    def update(self, current_user: dict) -> None:
        clear_screen()
        header("UPDATE POSITION", THEME_ADMIN)
        positions = {p["id"]: p for p in self._api.get_all().data}
        if not positions:
            print(); info("No positions found."); pause(); return
        pid = self._renderer.pick_from_list(
            list(positions.values()),
            lambda p: f"{p['title']} {DIM}({p['level']}){RESET}",
            "Position",
        )
        if pid not in positions:
            error("Position not found."); pause(); return
        p = positions[pid]
        info("Press Enter to keep current value\n")
        changes = {}
        for field, label in [("title","Title"),("description","Description")]:
            val = prompt(f"{label} [{str(p.get(field,''))[:50]}]: ")
            if val:
                changes[field] = val
        lvl = prompt(f"Level [{p['level']}]: ")
        if lvl and lvl.lower() in {"national","regional","local"}:
            changes["level"] = lvl.capitalize()
        seats = prompt(f"Seats [{p['max_winners']}]: ")
        if seats:
            try:
                changes["max_winners"] = int(seats)
            except ValueError:
                warning("Keeping old value.")
        if changes:
            self._renderer.show(self._api.update(current_user["username"], pid, changes))
        pause()

    def delete(self, current_user: dict) -> None:
        clear_screen()
        header("DELETE POSITION", THEME_ADMIN)
        positions = {p["id"]: p for p in self._api.get_all().data}
        if not positions:
            print(); info("No positions found."); pause(); return
        for p in positions.values():
            print(f"  {THEME_ADMIN}{p['id']}.{RESET} {p['title']} {DIM}({p['level']}){RESET}")
        pid = self._renderer.pick_from_list([], lambda x: "", "Position")
        if pid is None or pid not in positions:
            error("Position not found."); pause(); return
        if prompt(f"Confirm deactivation of '{positions[pid]['title']}'? (yes/no): ").lower() == "yes":
            self._renderer.show(self._api.delete(current_user["username"], pid))
        pause()


class PollScreens:
    """All poll lifecycle and candidate assignment screens."""

    def __init__(self, api: PollApi, renderer: Renderer) -> None:
        self._api      = api
        self._renderer = renderer

    def create(self, current_user: dict) -> None:
        clear_screen()
        header("CREATE POLL / ELECTION", THEME_ADMIN)
        print()
        title         = prompt("Poll/Election Title: ")
        description   = prompt("Description: ")
        election_type = prompt("Election Type (General/Primary/By-election/Referendum): ")
        start_date    = prompt("Start Date (YYYY-MM-DD): ")
        end_date      = prompt("End Date (YYYY-MM-DD): ")

        form = self._api.get_create_form_data().data
        if not form["positions"]:
            error("No active positions. Create positions first."); pause(); return
        if not form["stations"]:
            error("No active stations. Create stations first."); pause(); return

        subheader("Available Positions", THEME_ADMIN_ACCENT)
        for p in form["positions"]:
            print(f"    {THEME_ADMIN}{p['id']}.{RESET} {p['title']} "
                  f"{DIM}({p['level']}) - {p['max_winners']} seat(s){RESET}")
        try:
            pos_ids = [int(x.strip()) for x in
                       prompt("\nEnter Position IDs (comma-separated): ").split(",")]
        except ValueError:
            error("Invalid input."); pause(); return

        subheader("Available Voting Stations", THEME_ADMIN_ACCENT)
        for s in form["stations"]:
            print(f"    {THEME_ADMIN}{s['id']}.{RESET} {s['name']} {DIM}({s['location']}){RESET}")
        if prompt("\nUse all active stations? (yes/no): ").lower() == "yes":
            st_ids = [s["id"] for s in form["stations"]]
        else:
            try:
                st_ids = [int(x.strip()) for x in
                          prompt("Enter Station IDs (comma-separated): ").split(",")]
            except ValueError:
                error("Invalid input."); pause(); return

        result = self._api.create(
            current_user["username"], title, description, election_type,
            start_date, end_date, pos_ids, st_ids,
        )
        self._renderer.show(result)
        if result.ok:
            warning("Status: DRAFT — Assign candidates then open the poll.")
        pause()

    def view_all(self) -> None:
        clear_screen()
        header("ALL POLLS / ELECTIONS", THEME_ADMIN)
        polls = self._api.get_all().data
        if not polls:
            print(); info("No polls found."); pause(); return
        for poll in polls:
            sc = self._renderer.poll_colour(poll["status"])
            print(f"\n  {BOLD}{THEME_ADMIN}Poll #{poll['id']}: {poll['title']}{RESET}")
            print(f"  {DIM}Type:{RESET} {poll['election_type']}  "
                  f"{DIM}│  Status:{RESET} {sc}{BOLD}{poll['status'].upper()}{RESET}")
            print(f"  {DIM}Period:{RESET} {poll['start_date']} to {poll['end_date']}  "
                  f"{DIM}│  Votes:{RESET} {poll['total_votes_cast']}")
            for pos in poll["positions"]:
                display = (", ".join(pos["candidate_names"])
                           if pos["candidate_names"] else f"{DIM}None assigned{RESET}")
                print(f"    {THEME_ADMIN_ACCENT}▸{RESET} {pos['position_title']}: {display}")
        print(f"\n  {DIM}Total: {len(polls)}{RESET}")
        pause()

    def update(self, current_user: dict) -> None:
        clear_screen()
        header("UPDATE POLL", THEME_ADMIN)
        polls = {p["id"]: p for p in self._api.get_all().data}
        if not polls:
            print(); info("No polls found."); pause(); return
        for poll in polls.values():
            sc = self._renderer.poll_colour(poll["status"])
            print(f"  {THEME_ADMIN}{poll['id']}.{RESET} {poll['title']} {sc}({poll['status']}){RESET}")
        pid = self._renderer.pick_from_list([], lambda x: "", "Poll")
        if pid is None or pid not in polls:
            error("Poll not found."); pause(); return
        poll = polls[pid]
        info("Press Enter to keep current value\n")
        changes = {}
        for field, label in [("title","Title"),("description","Description"),
                               ("election_type","Election Type"),
                               ("start_date","Start Date"),("end_date","End Date")]:
            val = prompt(f"{label} [{str(poll.get(field,''))[:50]}]: ")
            if val:
                changes[field] = val
        if changes:
            self._renderer.show(self._api.update(current_user["username"], pid, changes))
        pause()

    def delete(self, current_user: dict) -> None:
        clear_screen()
        header("DELETE POLL", THEME_ADMIN)
        polls = {p["id"]: p for p in self._api.get_all().data}
        if not polls:
            print(); info("No polls found."); pause(); return
        for poll in polls.values():
            print(f"  {THEME_ADMIN}{poll['id']}.{RESET} {poll['title']} "
                  f"{DIM}({poll['status']}){RESET}")
        pid = self._renderer.pick_from_list([], lambda x: "", "Poll")
        if pid is None or pid not in polls:
            error("Poll not found."); pause(); return
        if polls[pid]["total_votes_cast"] > 0:
            warning(f"This poll has {polls[pid]['total_votes_cast']} votes recorded.")
        if prompt(f"Confirm deletion of '{polls[pid]['title']}'? (yes/no): ").lower() == "yes":
            self._renderer.show(self._api.delete(current_user["username"], pid))
        pause()

    def open_close(self, current_user: dict) -> None:
        clear_screen()
        header("OPEN / CLOSE POLL", THEME_ADMIN)
        polls = {p["id"]: p for p in self._api.get_all().data}
        if not polls:
            print(); info("No polls found."); pause(); return
        for poll in polls.values():
            sc = self._renderer.poll_colour(poll["status"])
            print(f"  {THEME_ADMIN}{poll['id']}.{RESET} {poll['title']}  "
                  f"{sc}{BOLD}{poll['status'].upper()}{RESET}")
        pid = self._renderer.pick_from_list([], lambda x: "", "Poll")
        if pid is None or pid not in polls:
            error("Poll not found."); pause(); return
        poll = polls[pid]
        if poll["status"] in ("draft", "closed"):
            if prompt(f"Open poll '{poll['title']}'? (yes/no): ").lower() == "yes":
                self._renderer.show(self._api.open(current_user["username"], pid))
        elif poll["status"] == "open":
            if prompt(f"Close poll '{poll['title']}'? (yes/no): ").lower() == "yes":
                self._renderer.show(self._api.close(current_user["username"], pid))
        pause()

    def assign_candidates(self, current_user: dict) -> None:
        clear_screen()
        header("ASSIGN CANDIDATES TO POLL", THEME_ADMIN)
        polls = {p["id"]: p for p in self._api.get_all().data}
        if not polls:
            print(); info("No polls found."); pause(); return
        for poll in polls.values():
            print(f"  {THEME_ADMIN}{poll['id']}.{RESET} {poll['title']} "
                  f"{DIM}({poll['status']}){RESET}")
        pid = self._renderer.pick_from_list([], lambda x: "", "Poll")
        if pid is None:
            pause(); return

        result = self._api.get_assign_candidates_data(pid)
        if not result.ok:
            error(result.message); pause(); return

        for pos in result.data["positions"]:
            subheader(f"Position: {pos['position_title']}", THEME_ADMIN_ACCENT)
            if pos["current_names"]:
                print(f"  {DIM}Current:{RESET} {', '.join(pos['current_names'])}")
            else:
                info("No candidates assigned yet.")
            if not pos["eligible_candidates"]:
                info("No eligible candidates found."); continue
            subheader("Available Candidates", THEME_ADMIN)
            for c in pos["eligible_candidates"]:
                marker = f" {GREEN}[ASSIGNED]{RESET}" if c["id"] in pos["current_ids"] else ""
                print(f"    {THEME_ADMIN}{c['id']}.{RESET} {c['full_name']} "
                      f"{DIM}({c['party']}) - Age: {c['age']}{RESET}{marker}")
            if prompt(f"\nModify candidates for {pos['position_title']}? (yes/no): ").lower() == "yes":
                try:
                    new_ids = [int(x.strip()) for x in
                               prompt("Enter Candidate IDs (comma-separated): ").split(",")]
                    self._renderer.show(self._api.assign_candidates(
                        current_user["username"], pid,
                        pos["index"], pos["eligible_ids"], new_ids,
                    ))
                except ValueError:
                    error("Invalid input.")
        pause()


class VoterManagementScreens:
    """Admin-side voter management screens."""

    def __init__(self, api: VoterAdminApi, renderer: Renderer) -> None:
        self._api      = api
        self._renderer = renderer

    def view_all(self) -> None:
        clear_screen()
        header("ALL REGISTERED VOTERS", THEME_ADMIN)
        voters = self._api.get_all().data
        if not voters:
            print(); info("No voters registered."); pause(); return
        print()
        table_header(f"{'ID':<5} {'Name':<25} {'Card Number':<15} {'Stn':<6} "
                     f"{'Verified':<10} {'Active'}", THEME_ADMIN)
        table_divider(70, THEME_ADMIN)
        for v in voters:
            print(f"  {v['id']:<5} {v['full_name']:<25} {v['voter_card_number']:<15} "
                  f"{v['station_id']:<6} "
                  f"{self._renderer.status(v['is_verified'], 'Yes', 'No'):<19} "
                  f"{self._renderer.status(v['is_active'], 'Yes', 'No')}")
        vc = sum(1 for v in voters if v["is_verified"])
        print(f"\n  {DIM}Total: {len(voters)}  │  Verified: {vc}  │  "
              f"Unverified: {len(voters)-vc}{RESET}")
        pause()

    def verify(self, current_user: dict) -> None:
        clear_screen()
        header("VERIFY VOTER", THEME_ADMIN)
        unverified = self._api.get_unverified().data
        if not unverified:
            print(); info("No unverified voters."); pause(); return
        subheader("Unverified Voters", THEME_ADMIN_ACCENT)
        for v in unverified:
            print(f"  {THEME_ADMIN}{v['id']}.{RESET} {v['full_name']} "
                  f"{DIM}│ NID: {v['national_id']} │ Card: {v['voter_card_number']}{RESET}")
        print()
        menu_item(1, "Verify a single voter",     THEME_ADMIN)
        menu_item(2, "Verify all pending voters", THEME_ADMIN)
        choice = prompt("\nChoice: ")
        if choice == "1":
            try:
                vid = int(prompt("Enter Voter ID: "))
            except ValueError:
                error("Invalid input."); pause(); return
            self._renderer.show(self._api.verify(current_user["username"], vid))
        elif choice == "2":
            self._renderer.show(self._api.verify_all(current_user["username"]))
        pause()

    def deactivate(self, current_user: dict) -> None:
        clear_screen()
        header("DEACTIVATE VOTER", THEME_ADMIN)
        voters = {v["id"]: v for v in self._api.get_all().data}
        if not voters:
            print(); info("No voters found."); pause(); return
        print()
        try:
            vid = int(prompt("Enter Voter ID to deactivate: "))
        except ValueError:
            error("Invalid input."); pause(); return
        if vid not in voters:
            error("Voter not found."); pause(); return
        if prompt(f"Deactivate '{voters[vid]['full_name']}'? (yes/no): ").lower() == "yes":
            self._renderer.show(self._api.deactivate(current_user["username"], vid))
        pause()

    def search(self) -> None:
        clear_screen()
        header("SEARCH VOTERS", THEME_ADMIN)
        subheader("Search by", THEME_ADMIN_ACCENT)
        menu_item(1, "Name", THEME_ADMIN);           menu_item(2, "Voter Card Number", THEME_ADMIN)
        menu_item(3, "National ID", THEME_ADMIN);    menu_item(4, "Station", THEME_ADMIN)
        choice    = prompt("\nChoice: ")
        field_map = {"1":"name","2":"card","3":"national_id","4":"station"}
        label_map = {"1":"Name: ","2":"Card Number: ","3":"National ID: ","4":"Station ID: "}
        if choice not in field_map:
            error("Invalid choice."); pause(); return
        result = self._api.search(field_map[choice], prompt(label_map[choice]))
        if not result.ok:
            error(result.message); pause(); return
        voters = result.data
        if not voters:
            print(); info("No voters found.")
        else:
            print(f"\n  {BOLD}Found {len(voters)} voter(s):{RESET}")
            for v in voters:
                print(f"  {THEME_ADMIN}ID:{RESET} {v['id']}  {DIM}│{RESET}  {v['full_name']}  "
                      f"{DIM}│  Card:{RESET} {v['voter_card_number']}  {DIM}│{RESET}  "
                      f"{self._renderer.status(v['is_verified'], 'Verified', 'Unverified')}")
        pause()


class AdminManagementScreens:
    """Admin account management screens."""

    def __init__(self, api: AdminManagementApi, renderer: Renderer) -> None:
        self._api      = api
        self._renderer = renderer

    def create(self, current_user: dict) -> None:
        clear_screen()
        header("CREATE ADMIN ACCOUNT", THEME_ADMIN)
        print()
        username  = prompt("Username: ")
        full_name = prompt("Full Name: ")
        email_    = prompt("Email: ")
        password  = masked_input("Password: ").strip()
        subheader("Available Roles", THEME_ADMIN_ACCENT)
        menu_item(1, f"super_admin {DIM}─ Full access{RESET}",                           THEME_ADMIN)
        menu_item(2, f"election_officer {DIM}─ Manage polls and candidates{RESET}",      THEME_ADMIN)
        menu_item(3, f"station_manager {DIM}─ Manage stations and verify voters{RESET}", THEME_ADMIN)
        menu_item(4, f"auditor {DIM}─ Read-only access{RESET}",                          THEME_ADMIN)
        role_map = {"1":"super_admin","2":"election_officer",
                    "3":"station_manager","4":"auditor"}
        rc = prompt("\nSelect role (1-4): ")
        if rc not in role_map:
            error("Invalid role."); pause(); return
        self._renderer.show(
            self._api.create(current_user, username, password, full_name, email_, role_map[rc])
        )
        pause()

    def view_all(self) -> None:
        clear_screen()
        header("ALL ADMIN ACCOUNTS", THEME_ADMIN)
        admins = self._api.get_all().data
        print()
        table_header(f"{'ID':<5} {'Username':<20} {'Full Name':<25} {'Role':<20} {'Active'}", THEME_ADMIN)
        table_divider(78, THEME_ADMIN)
        for a in admins:
            print(f"  {a['id']:<5} {a['username']:<20} {a['full_name']:<25} "
                  f"{a['role']:<20} {self._renderer.status(a['is_active'], 'Yes', 'No')}")
        print(f"\n  {DIM}Total: {len(admins)}{RESET}")
        pause()

    def deactivate(self, current_user: dict) -> None:
        clear_screen()
        header("DEACTIVATE ADMIN", THEME_ADMIN)
        admins = {a["id"]: a for a in self._api.get_all().data}
        print()
        for a in admins.values():
            print(f"  {THEME_ADMIN}{a['id']}.{RESET} {a['username']} "
                  f"{DIM}({a['role']}){RESET} "
                  f"{self._renderer.status(a['is_active'], 'Active', 'Inactive')}")
        try:
            aid = int(prompt("\nEnter Admin ID to deactivate: "))
        except ValueError:
            error("Invalid input."); pause(); return
        if aid not in admins:
            error("Admin not found."); pause(); return
        if prompt(f"Deactivate '{admins[aid]['username']}'? (yes/no): ").lower() == "yes":
            self._renderer.show(self._api.deactivate(current_user, aid))
        pause()


class StatsScreens:
    """Poll results, statistics, and audit log screens."""

    def __init__(self, poll_api: PollApi, stats_api: StatsApi,
                 renderer: Renderer) -> None:
        self._poll_api  = poll_api
        self._stats_api = stats_api
        self._renderer  = renderer

    def poll_results(self) -> None:
        clear_screen()
        header("POLL RESULTS", THEME_ADMIN)
        polls = {p["id"]: p for p in self._poll_api.get_all().data}
        if not polls:
            print(); info("No polls found."); pause(); return
        print()
        for poll in polls.values():
            sc = self._renderer.poll_colour(poll["status"])
            print(f"  {THEME_ADMIN}{poll['id']}.{RESET} {poll['title']} {sc}({poll['status']}){RESET}")
        try:
            pid = int(prompt("\nEnter Poll ID: "))
        except ValueError:
            error("Invalid input."); pause(); return
        result = self._poll_api.get_results(pid)
        if not result.ok:
            error(result.message); pause(); return
        d    = result.data
        poll = d["poll"]
        sc   = self._renderer.poll_colour(poll["status"])
        print()
        header(f"RESULTS: {poll['title']}", THEME_ADMIN)
        tc = GREEN if d["turnout"] > 50 else (YELLOW if d["turnout"] > 25 else RED)
        print(f"  {DIM}Status:{RESET} {sc}{BOLD}{poll['status'].upper()}{RESET}  "
              f"{DIM}│  Votes:{RESET} {BOLD}{poll['total_votes_cast']}{RESET}")
        print(f"  {DIM}Eligible:{RESET} {d['total_eligible']}  "
              f"{DIM}│  Turnout:{RESET} {tc}{BOLD}{d['turnout']}%{RESET}")
        for pos in d["position_results"]:
            subheader(f"{pos['position_title']} (Seats: {pos['max_winners']})", THEME_ADMIN_ACCENT)
            for r in pos["ranking"]:
                bar_len = int(r["pct"] / 2)
                bar     = f"{THEME_ADMIN}{'█'*bar_len}{GRAY}{'░'*(50-bar_len)}{RESET}"
                winner  = (f" {BG_GREEN}{BLACK}{BOLD} ★ WINNER {RESET}"
                           if r["is_winner"] else "")
                print(f"    {BOLD}{r['rank']}. {r['name']}{RESET} {DIM}({r['party']}){RESET}")
                print(f"       {bar} {BOLD}{r['votes']}{RESET} ({r['pct']}%){winner}")
            if pos["abstain_count"] > 0:
                print(f"    {GRAY}Abstained: {pos['abstain_count']} ({pos['abstain_pct']}%){RESET}")
            if not pos["ranking"]:
                info("    No votes recorded for this position.")
        pause()

    def detailed_statistics(self) -> None:
        clear_screen()
        header("DETAILED STATISTICS", THEME_ADMIN)
        d  = self._stats_api.get_detailed_statistics().data
        ov = d["overview"]
        tv = d["total_voters"]
        subheader("SYSTEM OVERVIEW", THEME_ADMIN_ACCENT)
        print(f"  {THEME_ADMIN}Candidates:{RESET}  {ov['total_candidates']} "
              f"{DIM}(Active: {ov['active_candidates']}){RESET}")
        print(f"  {THEME_ADMIN}Voters:{RESET}      {ov['total_voters']} "
              f"{DIM}(Verified: {ov['verified_voters']}, Active: {ov['active_voters']}){RESET}")
        print(f"  {THEME_ADMIN}Stations:{RESET}    {ov['total_stations']} "
              f"{DIM}(Active: {ov['active_stations']}){RESET}")
        print(f"  {THEME_ADMIN}Polls:{RESET}       {ov['total_polls']} "
              f"{DIM}({GREEN}Open: {ov['open_polls']}{RESET}{DIM}, "
              f"{RED}Closed: {ov['closed_polls']}{RESET}{DIM}, "
              f"{YELLOW}Draft: {ov['draft_polls']}{RESET}{DIM}){RESET}")
        print(f"  {THEME_ADMIN}Total Votes:{RESET} {ov['total_votes']}")
        subheader("VOTER DEMOGRAPHICS", THEME_ADMIN_ACCENT)
        for g, count in d["gender_counts"].items():
            pct = round(count / tv * 100, 1) if tv > 0 else 0
            print(f"    {g}: {count} ({pct}%)")
        print(f"  {BOLD}Age Distribution:{RESET}")
        for group, count in d["age_groups"].items():
            pct = round(count / tv * 100, 1) if tv > 0 else 0
            print(f"    {group:>5}: {count:>3} ({pct:>5.1f}%) {THEME_ADMIN}{'█'*int(pct/2)}{RESET}")
        subheader("STATION LOAD", THEME_ADMIN_ACCENT)
        for s in d["station_load"]:
            lc = RED if s["load_pct"] > 100 else (YELLOW if s["load_pct"] > 75 else GREEN)
            st = f"{RED}{BOLD}OVERLOADED{RESET}" if s["load_pct"] > 100 else f"{GREEN}OK{RESET}"
            print(f"    {s['name']}: {s['registered']}/{s['capacity']} "
                  f"{lc}({s['load_pct']:.0f}%){RESET} {st}")
        subheader("CANDIDATE PARTY DISTRIBUTION", THEME_ADMIN_ACCENT)
        for party, count in d["party_counts"].items():
            print(f"    {party}: {BOLD}{count}{RESET} candidate(s)")
        subheader("CANDIDATE EDUCATION LEVELS", THEME_ADMIN_ACCENT)
        for edu, count in d["edu_counts"].items():
            print(f"    {edu}: {BOLD}{count}{RESET}")
        pause()

    def station_wise_results(self) -> None:
        clear_screen()
        header("STATION-WISE RESULTS", THEME_ADMIN)
        polls = {p["id"]: p for p in self._poll_api.get_all().data}
        if not polls:
            print(); info("No polls found."); pause(); return
        for poll in polls.values():
            sc = self._renderer.poll_colour(poll["status"])
            print(f"  {THEME_ADMIN}{poll['id']}.{RESET} {poll['title']} {sc}({poll['status']}){RESET}")
        try:
            pid = int(prompt("\nEnter Poll ID: "))
        except ValueError:
            error("Invalid input."); pause(); return
        result = self._poll_api.get_station_wise_results(pid)
        if not result.ok:
            error(result.message); pause(); return
        d = result.data
        print()
        header(f"STATION RESULTS: {d['poll']['title']}", THEME_ADMIN)
        for st in d["stations"]:
            tc = GREEN if st["turnout"] > 50 else (YELLOW if st["turnout"] > 25 else RED)
            subheader(f"{st['station_name']}  ({st['station_location']})", BRIGHT_WHITE)
            print(f"  {DIM}Registered:{RESET} {st['registered']}  "
                  f"{DIM}│  Voted:{RESET} {st['voted']}  "
                  f"{DIM}│  Turnout:{RESET} {tc}{BOLD}{st['turnout']}%{RESET}")
            for pos in st["position_tallies"]:
                print(f"    {THEME_ADMIN_ACCENT}▸ {pos['position_title']}:{RESET}")
                for r in pos["ranking"]:
                    print(f"      {r['name']} {DIM}({r['party']}){RESET}: "
                          f"{BOLD}{r['votes']}{RESET} ({r['pct']}%)")
                if pos["abstain_count"] > 0:
                    print(f"      {GRAY}Abstained: {pos['abstain_count']} "
                          f"({pos['abstain_pct']}%){RESET}")
        pause()

    def audit_log(self) -> None:
        clear_screen()
        header("AUDIT LOG", THEME_ADMIN)
        base = self._stats_api.get_audit_log("all").data
        if not base["total"]:
            print(); info("No audit records."); pause(); return
        print(f"\n  {DIM}Total Records: {base['total']}{RESET}")
        subheader("Filter", THEME_ADMIN_ACCENT)
        menu_item(1, "Last 20 entries",       THEME_ADMIN)
        menu_item(2, "All entries",            THEME_ADMIN)
        menu_item(3, "Filter by action type", THEME_ADMIN)
        menu_item(4, "Filter by user",         THEME_ADMIN)
        choice = prompt("\nChoice: ")
        if choice == "1":
            result = self._stats_api.get_audit_log("recent")
        elif choice == "3":
            for i, at in enumerate(base["action_types"], 1):
                print(f"    {THEME_ADMIN}{i}.{RESET} {at}")
            try:
                selected = base["action_types"][int(prompt("Select: ")) - 1]
                result   = self._stats_api.get_audit_log("action", selected)
            except (ValueError, IndexError):
                error("Invalid choice."); pause(); return
        elif choice == "4":
            result = self._stats_api.get_audit_log("user", prompt("Username/card: "))
        else:
            result = self._stats_api.get_audit_log("all")
        entries = result.data["entries"]
        print()
        table_header(f"{'Timestamp':<22} {'Action':<25} {'User':<20} {'Details'}", THEME_ADMIN)
        table_divider(100, THEME_ADMIN)
        for e in entries:
            action    = e.get("action") or e.get("action_name", "")
            user      = e.get("user")   or e.get("performed_by", "")
            details   = e.get("details", "")
            timestamp = e.get("timestamp") or e.get("recorded_at", "")
            ac = (GREEN  if "CREATE" in action or action == "LOGIN"
                  else RED    if "DELETE" in action or "DEACTIVATE" in action
                  else YELLOW if "UPDATE" in action
                  else RESET)
            print(f"  {DIM}{timestamp[:19]}{RESET}  {ac}{action:<25}{RESET} "
                  f"{user:<20} {DIM}{details[:50]}{RESET}")
        pause()


# ── Main dashboard — composes all sections ────────────────────────────────────

class AdminDashboard:
    """
    Main admin menu loop.
    Composes all section screen classes — it does not contain any screen logic itself.
    """

    def __init__(self) -> None:
        renderer       = Renderer()
        self._auth     = AuthApi()
        self._candidates = CandidateScreens(CandidateApi(),        renderer)
        self._stations   = StationScreens(StationApi(),            renderer)
        self._positions  = PositionScreens(PositionApi(),          renderer)
        poll_api         = PollApi()
        self._polls      = PollScreens(poll_api,                   renderer)
        self._voters     = VoterManagementScreens(VoterAdminApi(), renderer)
        self._admins_mgmt = AdminManagementScreens(AdminManagementApi(), renderer)
        self._stats      = StatsScreens(poll_api, StatsApi(),      renderer)

    def run(self, current_user: dict) -> None:
        while True:
            clear_screen()
            header("ADMIN DASHBOARD", THEME_ADMIN)
            print(f"  {THEME_ADMIN}  ● {RESET}{BOLD}{current_user['full_name']}{RESET}"
                  f"  {DIM}│  Role: {current_user['role']}{RESET}")

            subheader("Candidate Management",      THEME_ADMIN_ACCENT)
            menu_item(1,  "Create Candidate",          THEME_ADMIN)
            menu_item(2,  "View All Candidates",        THEME_ADMIN)
            menu_item(3,  "Update Candidate",           THEME_ADMIN)
            menu_item(4,  "Delete Candidate",           THEME_ADMIN)
            menu_item(5,  "Search Candidates",          THEME_ADMIN)
            subheader("Voting Station Management", THEME_ADMIN_ACCENT)
            menu_item(6,  "Create Voting Station",      THEME_ADMIN)
            menu_item(7,  "View All Stations",          THEME_ADMIN)
            menu_item(8,  "Update Station",             THEME_ADMIN)
            menu_item(9,  "Delete Station",             THEME_ADMIN)
            subheader("Polls & Positions",         THEME_ADMIN_ACCENT)
            menu_item(10, "Create Position",            THEME_ADMIN)
            menu_item(11, "View Positions",             THEME_ADMIN)
            menu_item(12, "Update Position",            THEME_ADMIN)
            menu_item(13, "Delete Position",            THEME_ADMIN)
            menu_item(14, "Create Poll",                THEME_ADMIN)
            menu_item(15, "View All Polls",             THEME_ADMIN)
            menu_item(16, "Update Poll",                THEME_ADMIN)
            menu_item(17, "Delete Poll",                THEME_ADMIN)
            menu_item(18, "Open / Close Poll",          THEME_ADMIN)
            menu_item(19, "Assign Candidates to Poll",  THEME_ADMIN)
            subheader("Voter Management",          THEME_ADMIN_ACCENT)
            menu_item(20, "View All Voters",            THEME_ADMIN)
            menu_item(21, "Verify Voter",               THEME_ADMIN)
            menu_item(22, "Deactivate Voter",           THEME_ADMIN)
            menu_item(23, "Search Voters",              THEME_ADMIN)
            subheader("Admin Management",          THEME_ADMIN_ACCENT)
            menu_item(24, "Create Admin Account",       THEME_ADMIN)
            menu_item(25, "View Admins",                THEME_ADMIN)
            menu_item(26, "Deactivate Admin",           THEME_ADMIN)
            subheader("Results & Reports",         THEME_ADMIN_ACCENT)
            menu_item(27, "View Poll Results",          THEME_ADMIN)
            menu_item(28, "View Detailed Statistics",   THEME_ADMIN)
            menu_item(29, "View Audit Log",             THEME_ADMIN)
            menu_item(30, "Station-wise Results",       THEME_ADMIN)
            subheader("System",                    THEME_ADMIN_ACCENT)
            menu_item(31, "Save Data",                  THEME_ADMIN)
            menu_item(32, "Logout",                     THEME_ADMIN)
            print()

            choice = prompt("Enter choice: ")
            if   choice == "1":  self._candidates.create(current_user)
            elif choice == "2":  self._candidates.view_all()
            elif choice == "3":  self._candidates.update(current_user)
            elif choice == "4":  self._candidates.delete(current_user)
            elif choice == "5":  self._candidates.search()
            elif choice == "6":  self._stations.create(current_user)
            elif choice == "7":  self._stations.view_all()
            elif choice == "8":  self._stations.update(current_user)
            elif choice == "9":  self._stations.delete(current_user)
            elif choice == "10": self._positions.create(current_user)
            elif choice == "11": self._positions.view_all()
            elif choice == "12": self._positions.update(current_user)
            elif choice == "13": self._positions.delete(current_user)
            elif choice == "14": self._polls.create(current_user)
            elif choice == "15": self._polls.view_all()
            elif choice == "16": self._polls.update(current_user)
            elif choice == "17": self._polls.delete(current_user)
            elif choice == "18": self._polls.open_close(current_user)
            elif choice == "19": self._polls.assign_candidates(current_user)
            elif choice == "20": self._voters.view_all()
            elif choice == "21": self._voters.verify(current_user)
            elif choice == "22": self._voters.deactivate(current_user)
            elif choice == "23": self._voters.search()
            elif choice == "24": self._admins_mgmt.create(current_user)
            elif choice == "25": self._admins_mgmt.view_all()
            elif choice == "26": self._admins_mgmt.deactivate(current_user)
            elif choice == "27": self._stats.poll_results()
            elif choice == "28": self._stats.detailed_statistics()
            elif choice == "29": self._stats.audit_log()
            elif choice == "30": self._stats.station_wise_results()
            elif choice == "31": info("Data is saved automatically."); pause()
            elif choice == "32":
                self._auth.logout_admin(current_user["username"])
                break
            else:
                error("Invalid choice.")
                pause()


# ── Module-level entry point (called from main.py) ────────────────────────────

def admin_dashboard(current_user: dict) -> None:
    AdminDashboard().run(current_user)