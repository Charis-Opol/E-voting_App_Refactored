"""
voter_dashboard.py

Voter dashboard — menu routing and terminal rendering only.

Design:
    - One class per concern (SRP).
    - VoterDashboard composes screen classes via dependency injection.
    - Renderer is the same shared helper used in admin_dashboard.
    - No logic, no data decisions — only input collection and display.

Classes:
    VoterRenderer       — voter-themed display helpers (extends Renderer pattern)
    PollBrowsingScreens — view open polls and available-to-vote polls
    VotingScreen        — cast vote flow
    ResultsScreens      — voting history and closed poll results
    ProfileScreens      — view profile and change password
    VoterDashboard      — main menu loop; composes all screen classes
"""

from ui import (clear_screen, header, subheader, menu_item, prompt, masked_input,
                pause, error, success, warning, info, status_badge)
from colors import (RESET, BOLD, DIM, ITALIC, GREEN, RED, GRAY,
                    BRIGHT_GREEN, BRIGHT_YELLOW, BG_GREEN, BLACK,
                    THEME_VOTER, THEME_VOTER_ACCENT)

from Backend.api import ApiResult, AuthApi, VoterApi


# ── Shared rendering helper ───────────────────────────────────────────────────

class VoterRenderer:
    """
    Voter-themed display utilities composed into every screen class.
    Knows nothing about data logic — only how to print.
    """

    def show(self, result: ApiResult) -> None:
        print()
        if result.ok:
            success(result.message)
        else:
            error(result.message)

    def status(self, is_active: bool, true_label: str = "Yes",
               false_label: str = "No") -> str:
        return status_badge(true_label, True) if is_active else status_badge(false_label, False)


# ── Screen classes ────────────────────────────────────────────────────────────

class PollBrowsingScreens:
    """Screens for viewing open polls and checking eligibility."""

    def __init__(self, api: VoterApi) -> None:
        self._api = api

    def view_open_polls(self, voter: dict) -> None:
        clear_screen()
        header("OPEN POLLS", THEME_VOTER)
        polls = self._api.get_open_polls(voter).data
        if not polls:
            print(); info("No open polls at this time."); pause(); return
        for poll in polls:
            vote_status = (f" {GREEN}[VOTED]{RESET}" if poll["already_voted"]
                           else f" {BRIGHT_YELLOW}[NOT YET VOTED]{RESET}")
            print(f"\n  {BOLD}{THEME_VOTER}Poll #{poll['id']}: {poll['title']}{RESET}{vote_status}")
            print(f"  {DIM}Type:{RESET} {poll['election_type']}  "
                  f"{DIM}│  Period:{RESET} {poll['start_date']} to {poll['end_date']}")
            for pos in poll["positions"]:
                print(f"    {THEME_VOTER_ACCENT}▸{RESET} {BOLD}{pos['position_title']}{RESET}")
                for c in pos["candidate_details"]:
                    print(f"      {DIM}•{RESET} {c['full_name']} "
                          f"{DIM}({c['party']}) │ Age: {c['age']} │ Edu: {c['education']}{RESET}")
        pause()


class VotingScreen:
    """The cast-vote flow — poll selection, ballot collection, confirmation."""

    def __init__(self, api: VoterApi, renderer: VoterRenderer) -> None:
        self._api      = api
        self._renderer = renderer

    def cast_vote(self, voter: dict) -> None:
        clear_screen()
        header("CAST YOUR VOTE", THEME_VOTER)
        available = self._api.get_available_polls(voter).data
        if not available:
            print(); info("No available polls to vote in."); pause(); return

        subheader("Available Polls", THEME_VOTER_ACCENT)
        poll_map = {p["id"]: p for p in available}
        for poll in available:
            print(f"  {THEME_VOTER}{poll['id']}.{RESET} {poll['title']} "
                  f"{DIM}({poll['election_type']}){RESET}")
        try:
            poll_id = int(prompt("\nSelect Poll ID to vote: "))
        except ValueError:
            error("Invalid input."); pause(); return
        if poll_id not in poll_map:
            error("Invalid poll selection."); pause(); return

        poll             = poll_map[poll_id]
        vote_selections  = self._collect_ballot(poll)

        self._show_summary(vote_selections)
        if prompt("Confirm your votes? This cannot be undone. (yes/no): ").lower() != "yes":
            info("Vote cancelled."); pause(); return

        self._renderer.show(self._api.cast_vote(voter, poll_id, vote_selections))
        pause()

    def _collect_ballot(self, poll: dict) -> list[dict]:
        """Walks the voter through each position and records their choice."""
        print()
        header(f"Voting: {poll['title']}", THEME_VOTER)
        info("Please select ONE candidate for each position.\n")
        selections = []
        for pos in poll["positions"]:
            subheader(pos["position_title"], THEME_VOTER_ACCENT)
            candidates = pos["candidate_details"]
            if not candidates:
                info("No candidates for this position."); continue
            for idx, c in enumerate(candidates, 1):
                print(f"    {THEME_VOTER}{BOLD}{idx}.{RESET} {c['full_name']} "
                      f"{DIM}({c['party']}){RESET}")
                print(f"       {DIM}Age: {c['age']} │ Edu: {c['education']} "
                      f"│ Exp: {c['years_experience']} yrs{RESET}")
                if c["manifesto"]:
                    print(f"       {ITALIC}{DIM}{c['manifesto'][:80]}...{RESET}")
            print(f"    {GRAY}{BOLD}0.{RESET} {GRAY}Abstain / Skip{RESET}")
            try:
                choice = int(prompt(f"\nYour choice for {pos['position_title']}: "))
            except ValueError:
                warning("Invalid input. Marking as abstain."); choice = 0

            if 1 <= choice <= len(candidates):
                c = candidates[choice - 1]
                selections.append({
                    "position_id":    pos["position_id"],
                    "position_title": pos["position_title"],
                    "candidate_id":   c["id"],
                    "candidate_name": c["full_name"],
                    "abstained":      False,
                })
            else:
                selections.append({
                    "position_id":    pos["position_id"],
                    "position_title": pos["position_title"],
                    "candidate_id":   None,
                    "abstained":      True,
                })
        return selections

    def _show_summary(self, selections: list[dict]) -> None:
        subheader("VOTE SUMMARY", BRIGHT_YELLOW)
        for sel in selections:
            if sel["abstained"]:
                print(f"  {sel['position_title']}: {GRAY}ABSTAINED{RESET}")
            else:
                print(f"  {sel['position_title']}: {BRIGHT_GREEN}{BOLD}{sel['candidate_name']}{RESET}")
        print()


class ResultsScreens:
    """Voting history and closed poll results screens."""

    def __init__(self, api: VoterApi) -> None:
        self._api = api

    def view_history(self, voter: dict) -> None:
        clear_screen()
        header("MY VOTING HISTORY", THEME_VOTER)
        history = self._api.get_voting_history(voter).data
        if not history:
            print(); info("You have not voted in any polls yet."); pause(); return
        print(f"\n  {DIM}You have voted in {len(history)} poll(s):{RESET}\n")
        for entry in history:
            sc = GREEN if entry["status"] == "open" else RED
            print(f"  {BOLD}{THEME_VOTER}Poll #{entry['poll_id']}: {entry['poll_title']}{RESET}")
            print(f"  {DIM}Type:{RESET} {entry['type']}  "
                  f"{DIM}│  Status:{RESET} {sc}{entry['status'].upper()}{RESET}")
            for v in entry["votes"]:
                if v["abstained"]:
                    print(f"    {THEME_VOTER_ACCENT}▸{RESET} {v['position_title']}: "
                          f"{GRAY}ABSTAINED{RESET}")
                else:
                    print(f"    {THEME_VOTER_ACCENT}▸{RESET} {v['position_title']}: "
                          f"{BRIGHT_GREEN}{v['candidate_name']}{RESET}")
            print()
        pause()

    def view_closed_results(self) -> None:
        clear_screen()
        header("ELECTION RESULTS", THEME_VOTER)
        results = self._api.get_closed_results().data
        if not results:
            print(); info("No closed polls with results."); pause(); return
        for poll in results:
            print(f"\n  {BOLD}{THEME_VOTER}{poll['title']}{RESET}")
            print(f"  {DIM}Type:{RESET} {poll['type']}  {DIM}│  Votes:{RESET} {poll['total_votes']}")
            for pos in poll["positions"]:
                subheader(pos["position_title"], THEME_VOTER_ACCENT)
                for r in pos["ranking"]:
                    bar_len = int(r["pct"] / 2)
                    bar     = f"{THEME_VOTER}{'█'*bar_len}{GRAY}{'░'*(50-bar_len)}{RESET}"
                    winner  = (f" {BG_GREEN}{BLACK}{BOLD} WINNER {RESET}"
                               if r["is_winner"] else "")
                    print(f"    {BOLD}{r['rank']}. {r['name']}{RESET} "
                          f"{DIM}({r['party']}){RESET}")
                    print(f"       {bar} {BOLD}{r['votes']}{RESET} ({r['pct']}%){winner}")
                if pos["abstain_count"] > 0:
                    print(f"    {GRAY}Abstained: {pos['abstain_count']} "
                          f"({pos['abstain_pct']}%){RESET}")
        pause()


class ProfileScreens:
    """Voter profile and password management screens."""

    def __init__(self, api: VoterApi, renderer: VoterRenderer) -> None:
        self._api      = api
        self._renderer = renderer

    def view_profile(self, voter: dict) -> None:
        clear_screen()
        header("MY PROFILE", THEME_VOTER)
        p = self._api.get_profile(voter).data
        print()
        for label, value in [
            ("Name",          p["full_name"]),
            ("National ID",   p["national_id"]),
            ("Voter Card",    f"{BRIGHT_YELLOW}{p['voter_card_number']}{RESET}"),
            ("Date of Birth", p["date_of_birth"]),
            ("Age",           p["age"]),
            ("Gender",        p["gender"]),
            ("Address",       p["address"]),
            ("Phone",         p["phone"]),
            ("Email",         p["email"]),
            ("Station",       p["station_name"]),
            ("Verified",      self._renderer.status(p["is_verified"])),
            ("Registered",    p["registered_at"]),
            ("Polls Voted",   p["polls_voted_in"]),
        ]:
            print(f"  {THEME_VOTER}{label + ':':<16}{RESET} {value}")
        pause()

    def change_password(self, voter: dict) -> None:
        clear_screen()
        header("CHANGE PASSWORD", THEME_VOTER)
        print()
        old_pass     = masked_input("Current Password: ").strip()
        new_pass     = masked_input("New Password: ").strip()
        confirm_pass = masked_input("Confirm New Password: ").strip()
        self._renderer.show(
            self._api.change_password(voter, old_pass, new_pass, confirm_pass)
        )
        pause()


# ── Main dashboard — composes all sections ────────────────────────────────────

class VoterDashboard:
    """
    Main voter menu loop.
    Composes all screen classes — contains no screen logic itself.
    """

    def __init__(self) -> None:
        renderer        = VoterRenderer()
        voter_api       = VoterApi()
        self._auth      = AuthApi()
        self._browsing  = PollBrowsingScreens(voter_api)
        self._voting    = VotingScreen(voter_api, renderer)
        self._results   = ResultsScreens(voter_api)
        self._profile   = ProfileScreens(voter_api, renderer)

    def run(self, current_user: dict) -> None:
        while True:
            clear_screen()
            header("VOTER DASHBOARD", THEME_VOTER)
            station_name = self._profile._api.get_profile(current_user).data["station_name"]
            print(f"  {THEME_VOTER}  ● {RESET}{BOLD}{current_user['full_name']}{RESET}")
            print(f"  {DIM}    Card: {current_user['voter_card_number']}  "
                  f"│  Station: {station_name}{RESET}")
            print()
            menu_item(1, "View Open Polls",             THEME_VOTER)
            menu_item(2, "Cast Vote",                   THEME_VOTER)
            menu_item(3, "View My Voting History",      THEME_VOTER)
            menu_item(4, "View Results (Closed Polls)", THEME_VOTER)
            menu_item(5, "View My Profile",             THEME_VOTER)
            menu_item(6, "Change Password",             THEME_VOTER)
            menu_item(7, "Logout",                      THEME_VOTER)
            print()
            choice = prompt("Enter choice: ")
            if   choice == "1": self._browsing.view_open_polls(current_user)
            elif choice == "2": self._voting.cast_vote(current_user)
            elif choice == "3": self._results.view_history(current_user)
            elif choice == "4": self._results.view_closed_results()
            elif choice == "5": self._profile.view_profile(current_user)
            elif choice == "6": self._profile.change_password(current_user)
            elif choice == "7":
                self._auth.logout_voter(current_user["voter_card_number"])
                break
            else:
                error("Invalid choice.")
                pause()


# ── Module-level entry point (called from main.py) ────────────────────────────

def voter_dashboard(current_user: dict) -> None:
    VoterDashboard().run(current_user)