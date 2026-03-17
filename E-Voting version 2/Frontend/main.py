"""
main.py

E-Voting System entry point.
Responsibility: show the login menu and route to the correct dashboard.
"""
import sys
import os
from colors import *

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from Frontend.auth_service import admin_login, voter_login, register_voter
from Frontend.admin_dashboard import admin_dashboard
from Frontend.voter_dashboard import voter_dashboard
from Frontend.ui import clear_screen, header, menu_item, prompt, info, error, pause
from Frontend.colors import THEME_LOGIN, RESET


def login() -> tuple[dict | None, str | None]:
    """Displays the login menu. Returns (user_dict, role) or (None, None)."""
    clear_screen()
    header("E-VOTING SYSTEM", THEME_LOGIN)
    print()
    menu_item(1, "Login as Admin",    THEME_LOGIN)
    menu_item(2, "Login as Voter",    THEME_LOGIN)
    menu_item(3, "Register as Voter", THEME_LOGIN)
    menu_item(4, "Exit",              THEME_LOGIN)
    print()
    choice = prompt("Enter choice: ")

    if choice == "1":
        user = admin_login()
        return (user, "admin") if user else (None, None)
    elif choice == "2":
        user = voter_login()
        return (user, "voter") if user else (None, None)
    elif choice == "3":
        register_voter()
        return (None, None)
    elif choice == "4":
        print()
        info("Goodbye!")
        sys.exit(0)
    else:
        error("Invalid choice.")
        pause()
        return (None, None)


def main() -> None:
    print(f"\n  {THEME_LOGIN}Loading E-Voting System...{RESET}")
    while True:
        user, role = login()
        if user:
            if role == "admin":
                admin_dashboard(user)
            elif role == "voter":
                voter_dashboard(user)


if __name__ == "__main__":
    main()
