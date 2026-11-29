# -*- coding: utf-8 -*-
"""AmirHesab license tool - run this only on the seller's own computer.

The private key is never in the repository or in the installed app. This tool:

    python tools/license_tool.py keygen
        Creates an RSA key pair in ``build/license-private-key.json``
        (this file is git-ignored). Put the printed ``n`` value into
        ``PUBLIC_KEY_N`` in ``amirhesab/core/licensing.py``.

    python tools/license_tool.py issue --request <request code> --customer "shop name"
        Prints a signed license for the customer's request code.
        Optional: ``--days 365`` for a license that stays active that many days
        starting today (empty or 0 = never expires).

    python tools/license_tool.py issue --any
        Creates a free key: no request code, no customer name, works on any
        computer (still single use).

    python tools/license_tool.py verify "<license text>"
        Checks the signature and the machine of this computer.

    python tools/license_tool.py show
        Shows the request code of this computer.

All console messages are English on purpose: the Windows command prompt does
not render Persian text correctly.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import secrets
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

try:                                   # the Windows console may be cp1252
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:                      # pragma: no cover - only old runtimes
    pass

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from amirhesab.core import licensing  # noqa: E402

DEFAULT_KEY_FILE = ROOT / "build" / "license-private-key.json"
EXPONENT = 65537
# بیشترین تعداد روزی که می‌توان برای یک کلید گذاشت (۱۰۰ سال).
MAX_DAYS = 36500


# ------------------------------------------------------------------ key pair
def _primes_below(limit: int) -> list[int]:
    flags = bytearray([1]) * limit
    flags[0:2] = b"\x00\x00"
    for number in range(2, int(limit ** 0.5) + 1):
        if flags[number]:
            flags[number * number::number] = b"\x00" * len(range(number * number, limit, number))
    return [index for index, flag in enumerate(flags) if flag]


_SMALL_PRIMES = _primes_below(3000)


def _is_probable_prime(number: int, rounds: int) -> bool:
    if number < 2:
        return False
    for prime in _SMALL_PRIMES[:40]:
        if number % prime == 0:
            return number == prime
    remaining, power = number - 1, 0
    while remaining % 2 == 0:
        remaining //= 2
        power += 1
    for _ in range(rounds):
        witness = secrets.randbelow(number - 3) + 2
        value = pow(witness, remaining, number)
        if value in (1, number - 1):
            continue
        for _ in range(power - 1):
            value = value * value % number
            if value == number - 1:
                break
        else:
            return False
    return True


def _random_prime(bits: int) -> int:
    """Random prime: quick sieve, then a strict 40-round Miller-Rabin check."""
    while True:
        candidate = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if any(candidate % prime == 0 for prime in _SMALL_PRIMES):
            continue
        if math.gcd(candidate - 1, EXPONENT) != 1:
            continue
        if _is_probable_prime(candidate, 4) and _is_probable_prime(candidate, 40):
            return candidate


def keygen(bits: int = 2048, out: Path = DEFAULT_KEY_FILE) -> dict:
    if bits % 2 or bits < 1024:
        raise SystemExit("Key size must be even and at least 1024 bits (2048 recommended).")
    print(f"Creating a {bits}-bit key... (this takes a few seconds)")
    while True:
        p = _random_prime(bits // 2)
        q = _random_prime(bits // 2)
        if p == q:
            continue
        n = p * q
        if n.bit_length() != bits:
            continue
        phi = (p - 1) * (q - 1)
        d = pow(EXPONENT, -1, phi)
        # Make sure the key is correct before saving it.
        if pow(pow(42, EXPONENT, n), d, n) == 42:
            break
    key = {"n": format(n, "x"), "e": str(EXPONENT), "d": format(d, "x"),
           "p": format(p, "x"), "q": format(q, "x"), "bits": bits}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(key, indent=2), encoding="utf-8")
    try:
        os.chmod(out, 0o600)
    except OSError:
        pass
    print(f"Private key saved to: {out}")
    print("Keep this file safe and never move it off this computer.")
    print("\nPublic value (for PUBLIC_KEY_N in licensing.py):\n")
    print(key["n"])
    return key


def load_key(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"Private key not found: {path}\n"
                         "Run 'python tools/license_tool.py keygen' first.")
    data = json.loads(path.read_text(encoding="utf-8"))
    for field in ("n", "d"):
        if not str(data.get(field) or "").strip():
            raise SystemExit(f"Private key is incomplete (missing '{field}').")
    return data


# ------------------------------------------------------------------ commands
def command_keygen(args) -> int:
    keygen(args.bits, Path(args.out))
    return 0


def days_to_expiry(days) -> str:
    """Turn a number of days into the ISO expiry date counted from today.

    Empty or 0 means “no expiry date”. The signed license keeps only this date,
    so the customer's app can check it offline and nobody can extend it.
    """
    text = str("" if days is None else days).strip()
    if not text or text == "0":
        return ""
    try:
        count = int(text)
    except ValueError:
        raise SystemExit("Days must be a whole number, like 365 "
                         "(empty or 0 = never expires).")
    if count < 0:
        raise SystemExit("Days must be zero or more (empty or 0 = never expires).")
    if count > MAX_DAYS:
        raise SystemExit(f"Days must be at most {MAX_DAYS}.")
    return (date.today() + timedelta(days=count)).isoformat()


def _validity_line(payload: dict) -> str:
    """One line with the issue date, the day count and the expiry date."""
    issued = str(payload.get("d") or "")
    expires = str(payload.get("x") or "")
    try:
        count = (date.fromisoformat(expires) - date.fromisoformat(issued)).days
        days = f"{count} days"
    except ValueError:
        days = "no limit"
    return f"Issued: {issued or '-'}   Days: {days}   Expires: {expires or 'never'}"


def _issue_text(request: str, customer: str, days, key_path: Path,
                any_machine: bool = False):
    """Build the license text and return (text, payload) for printing/copying."""
    key = load_key(key_path)
    if any_machine:
        machine = licensing.ANY_MACHINE
    else:
        machine = licensing.parse_request_code(request)
    expires = days_to_expiry(days)
    text = licensing.make_license(machine, int(key["n"], 16), int(key["d"], 16),
                                 customer=customer or "", expires=expires)
    payload = licensing.verify_license(
        text, machine=machine, today=_parse_date(expires) if expires else None)
    return text, payload


def _copy_to_clipboard(text: str) -> bool:
    """Copy the license text to the clipboard (the text is ASCII only)."""
    if os.name != "nt":
        return False
    try:
        subprocess.run(["clip"], input=text.encode("ascii"), check=True)
        return True
    except (OSError, subprocess.SubprocessError, UnicodeEncodeError):
        return False


def _report(text: str, payload: dict) -> None:
    print(f"License for: {payload.get('c') or '-'}  (id: {payload['i']})")
    if payload.get("m") == licensing.ANY_MACHINE:
        print("Free key: no request code and no customer name; works on any computer.")
    print(_validity_line(payload))
    print("\nLicense text (send this to the customer):\n")
    print(text)
    print("\nThis key is single use: it is consumed when the first new version is")
    print("installed. Issue a new key for the next install or update.")
    if _copy_to_clipboard(text):
        print("\n(License text copied to the clipboard - just press Ctrl+V.)")


def command_issue(args) -> int:
    any_machine = bool(getattr(args, "any", False))
    request = str(getattr(args, "request", "") or "").strip()
    if not any_machine and not request:
        raise SystemExit("A request code is required: pass --request, or --any for a free key.")
    text, payload = _issue_text(request, args.customer or "", args.days,
                                Path(args.key), any_machine)
    _report(text, payload)
    return 0


def command_new(_args) -> int:
    """Simple prompt-based mode (double-click make-license.cmd)."""
    print("=== AmirHesab license key ===")
    print("Each key works for a single install/update only.\n")
    request = input("1) Customer request code (empty = free key, no request code): ").strip()
    any_machine = not request
    customer = ""
    if not any_machine:
        customer = input("2) Customer or shop name (optional, empty = unnamed): ").strip()
    days = input("3) Days the key stays active, like 365 (empty or 0 = never): ").strip()
    print()
    text, payload = _issue_text(request, customer, days, DEFAULT_KEY_FILE,
                                any_machine)
    _report(text, payload)
    return 0


def _parse_date(text: str):
    from datetime import date
    return date.fromisoformat(text)


def command_verify(args) -> int:
    text = " ".join(args.license).strip()
    try:
        payload = licensing.verify_license(text)
    except licensing.LicenseError:
        print("Invalid license: wrong signature, wrong computer, expired, or already used.")
        return 1
    print("Valid.")
    print(f"Customer: {payload.get('c') or '-'}")
    print(f"Machine: {'any computer (free key)' if payload.get('m') == licensing.ANY_MACHINE else 'this computer'}")
    print(_validity_line(payload))
    return 0


def command_show(_args) -> int:
    print(licensing.request_code())
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Issue AmirHesab license keys (seller computer only)")
    sub = parser.add_subparsers(dest="command")

    keygen_parser = sub.add_parser("keygen", help="create the seller RSA key pair")
    keygen_parser.add_argument("--bits", type=int, default=2048)
    keygen_parser.add_argument("--out", default=str(DEFAULT_KEY_FILE))
    keygen_parser.set_defaults(handler=command_keygen)

    issue = sub.add_parser("issue", help="issue a license for a request code")
    issue.add_argument("--request", default="", help="customer computer request code")
    issue.add_argument("--any", action="store_true",
                       help="free key: no request code, works on any computer")
    issue.add_argument("--customer", default="", help="customer/shop name (optional)")
    issue.add_argument("--days", default="",
                       help="days the key stays active from today "
                            "(empty or 0 = never expires)")
    issue.add_argument("--key", default=str(DEFAULT_KEY_FILE))
    issue.set_defaults(handler=command_issue)

    verify = sub.add_parser("verify", help="check a license text")
    verify.add_argument("license", nargs="+")
    verify.set_defaults(handler=command_verify)

    show = sub.add_parser("show", help="request code of this computer")
    show.set_defaults(handler=command_show)

    new = sub.add_parser("new", help="guided key creation (easiest way)")
    new.set_defaults(handler=command_new)

    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None) or command_new
    try:
        return handler(args)
    except licensing.LicenseError:
        print("Error: the request code or license data could not be read.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
