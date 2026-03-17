"""
auth_service.py

Authentication and self-registration screens.

Design:
    - One class per concern (SRP).
    - AuthScreens composes AuthApi and StationApi — no logic of its own.
    - Renderer is a minimal shared display helper.
    - No business logic, no data decisions, no hashing.

Classes:
    AuthRenderer  — display helpers for auth screens
    AuthScreens   — admin login, voter login, voter registration
"""

from Frontend.ui import (clear_screen, header, subheader, prompt, masked_input,
                pause, error, success, warning, info)
from Frontend.colors import (RESET, BOLD, DIM, BRIGHT_BLUE, BRIGHT_YELLOW,
                    THEME_ADMIN, THEME_VOTER)

from Backend.api import ApiResult, AuthApi, StationApi


# ── Rendering helper ──────────────────────────────────────────────────────────

class AuthRenderer:
    """Display utilities for authentication screens."""

    def show(self, result: ApiResult) -> None:
        print()
        if result.ok:
            success(result.message)
        else:
            error(result.message)


# ── Auth screens ──────────────────────────────────────────────────────────────

class AuthScreens:
    """
    Admin login, voter login, and voter self-registration.
    Composed from AuthApi (all operations) and StationApi (station listing for registration).
    """

    def __init__(self, auth_api: AuthApi, station_api: StationApi,
                 renderer: AuthRenderer) -> None:
        self._auth     = auth_api
        self._stations = station_api
        self._renderer = renderer

    def admin_login(self) -> dict | None:
        """Returns admin dict on success, None on failure."""
        clear_screen()
        header("ADMIN LOGIN", THEME_ADMIN)
        print()
        username = prompt("Username: ")
        password = masked_input("Password: ").strip()
        result   = self._auth.login_admin(username, password)
        self._renderer.show(result)
        pause()
        return result.data if result.ok else None

    def voter_login(self) -> dict | None:
        """Returns voter dict on success, None on failure."""
        clear_screen()
        header("VOTER LOGIN", THEME_VOTER)
        print()
        voter_card = prompt("Voter Card Number: ")
        password   = masked_input("Password: ").strip()
        result     = self._auth.login_voter(voter_card, password)
        self._renderer.show(result)
        pause()
        return result.data if result.ok else None

    def register_voter(self) -> None:
        """Collects registration details and delegates to backend."""
        clear_screen()
        header("VOTER REGISTRATION", THEME_VOTER)
        print()

        full_name   = prompt("Full Name: ")
        national_id = prompt("National ID Number: ")
        dob_str     = prompt("Date of Birth (YYYY-MM-DD): ")
        gender      = prompt("Gender (M/F/Other): ").upper()
        address     = prompt("Residential Address: ")
        phone       = prompt("Phone Number: ")
        email       = prompt("Email Address: ")
        password    = masked_input("Create Password: ").strip()
        confirm     = masked_input("Confirm Password: ").strip()

        stations = [s for s in self._stations.get_all().data if s["is_active"]]
        if not stations:
            error("No voting stations available. Contact an admin.")
            pause()
            return

        subheader("Available Voting Stations", THEME_VOTER)
        for s in stations:
            print(f"    {BRIGHT_BLUE}{s['id']}.{RESET} {s['name']} "
                  f"{DIM}- {s['location']}{RESET}")
        try:
            station_id = int(prompt("\nSelect your voting station ID: "))
        except ValueError:
            error("Invalid input."); pause(); return

        if not any(s["id"] == station_id for s in stations):
            error("Invalid station selection."); pause(); return

        result = self._auth.register_voter(
            full_name=full_name, national_id=national_id, date_of_birth=dob_str,
            gender=gender, address=address, phone=phone, email=email,
            password=password, confirm_password=confirm, station_id=station_id,
        )
        if result.ok:
            card = result.data["voter_card_number"]
            print()
            success("Registration successful!")
            print(f"  {BOLD}Your Voter Card Number: {BRIGHT_YELLOW}{card}{RESET}")
            warning("IMPORTANT: Save this number! You need it to login.")
            info("Your registration is pending admin verification.")
        else:
            error(result.message)
        pause()


# ── Module-level functions (called from main.py) ──────────────────────────────

_screens = AuthScreens(AuthApi(), StationApi(), AuthRenderer())

def admin_login() -> dict | None:
    return _screens.admin_login()

def voter_login() -> dict | None:
    return _screens.voter_login()

def register_voter() -> None:
    _screens.register_voter()
