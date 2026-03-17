"""
ui.py - Shared UI helpers matching the original e_voting_console_app.py exactly.
"""
import sys
import os
import colors as c


def colored(text, color):
    return f"{color}{text}{c.RESET}"


def header(title, theme_color):
    width = 58
    top = f"  {theme_color}{'═' * width}{c.RESET}"
    mid = f"  {theme_color}{c.BOLD} {title.center(width - 2)} {c.RESET}{theme_color} {c.RESET}"
    bot = f"  {theme_color}{'═' * width}{c.RESET}"
    print(top)
    print(mid)
    print(bot)


def subheader(title, theme_color):
    print(f"\n  {theme_color}{c.BOLD}▸ {title}{c.RESET}")


def table_header(format_str, theme_color):
    print(f"  {theme_color}{c.BOLD}{format_str}{c.RESET}")


def table_divider(width, theme_color):
    print(f"  {theme_color}{'─' * width}{c.RESET}")


def error(msg):
    print(f"  {c.RED}{c.BOLD} {msg}{c.RESET}")


def success(msg):
    print(f"  {c.GREEN}{c.BOLD} {msg}{c.RESET}")


def warning(msg):
    print(f"  {c.YELLOW}{c.BOLD} {msg}{c.RESET}")


def info(msg):
    print(f"  {c.GRAY}{msg}{c.RESET}")


def menu_item(number, text, color):
    print(f"  {color}{c.BOLD}{number:>3}.{c.RESET}  {text}")


def status_badge(text, is_good):
    if is_good:
        return f"{c.GREEN}{text}{c.RESET}"
    return f"{c.RED}{text}{c.RESET}"


def prompt(text):
    return input(f"  {c.BRIGHT_WHITE}{text}{c.RESET}").strip()


def masked_input(prompt_text="Password: "):
    print(f"  {c.BRIGHT_WHITE}{prompt_text}{c.RESET}", end="", flush=True)
    password = ""
    if sys.platform == "win32":
        import msvcrt
        while True:
            ch = msvcrt.getwch()
            if ch == "\r" or ch == "\n":
                print()
                break
            elif ch == "\x08" or ch == "\b":
                if len(password) > 0:
                    password = password[:-1]
                    sys.stdout.write("\b \b")
                    sys.stdout.flush()
            elif ch == "\x03":
                raise KeyboardInterrupt
            else:
                password += ch
                sys.stdout.write(f"{c.YELLOW}*{c.RESET}")
                sys.stdout.flush()
    else:
        import tty
        import termios
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            while True:
                ch = sys.stdin.read(1)
                if ch == "\r" or ch == "\n":
                    print()
                    break
                elif ch == "\x7f" or ch == "\x08":
                    if len(password) > 0:
                        password = password[:-1]
                        sys.stdout.write("\b \b")
                        sys.stdout.flush()
                elif ch == "\x03":
                    raise KeyboardInterrupt
                else:
                    password += ch
                    sys.stdout.write(f"{c.YELLOW}*{c.RESET}")
                    sys.stdout.flush()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    return password


def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')


def pause():
    input(f"\n  {c.DIM}Press Enter to continue...{c.RESET}")