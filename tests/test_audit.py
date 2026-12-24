"""“Audit my PC”: who gets it, what it says, and the doctor's port and log checks."""
import importlib.machinery
import importlib.util
import json
import pathlib

import pytest

from core import audit

ROOT = pathlib.Path(__file__).resolve().parents[1]


def doctor():
    ldr = importlib.machinery.SourceFileLoader("mkos_doctor", str(ROOT / "iso/airootfs/usr/local/bin/mkos-doctor"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("mkos_doctor", ldr))
    ldr.exec_module(m)
    return m


@pytest.mark.parametrize("text,want", [
    ("audit my pc", True), ("Check my computer", True), ("please check my system for problems", True), ("run a health check", True),
    ("is my pc safe?", True), ("diagnose this laptop", True), ("run a full security check", True),
    ("check my email", False), ("why is my pc slow?", False), ("check the weather", False), ("scan this document", False), ("audit the budget file", False)])
def test_who_gets_the_audit(text, want):
    assert audit.wants(text) is want


def test_report_puts_problems_first_and_invents_nothing():
    f = lambda i, st, t, **k: {"id": i, "area": "System", "status": st, "title": t, "detail": "", "fix": "", "auto": False, **k}
    t = audit.report([f("a", "ok", "Fine thing"), f("b", "warn", "Disk 95% full", fix="Clear it", auto=True), f("c", "info", "6 GB free")])
    assert t.index("Disk 95% full") < t.index("6 GB free") and "mkos-doctor --fix b" in t and "1 thing to look at" in t
    assert audit.report([f("a", "ok", "x")]).startswith("**All good")


def test_ports_only_what_others_can_reach():
    ss = """tcp LISTEN 0 128 0.0.0.0:22 0.0.0.0:*
tcp LISTEN 0 128 [::]:22 [::]:*
tcp LISTEN 0 128 127.0.0.1:8778 0.0.0.0:*
tcp LISTEN 0 128 [::1]:5432 [::]:*
tcp LISTEN 0 128 100.84.17.46%tailscale0:443 0.0.0.0:*
udp UNCONN 0 0 127.0.0.53%lo:53 0.0.0.0:*
udp UNCONN 0 0 0.0.0.0:41641 0.0.0.0:*
udp UNCONN 0 0 172.16.38.27:44360 0.0.0.0:*
udp UNCONN 0 0 224.0.0.251:5353 0.0.0.0:*
tcp LISTEN 0 128 *:3000 *:*"""
    assert doctor().open_ports(ss) == {"tcp 22", "tcp 3000"}


def test_log_counts_repeats_and_drops_the_harmless():
    j = lambda who, m: json.dumps({"SYSLOG_IDENTIFIER": who, "MESSAGE": m})
    g = doctor().log_groups([j("bluetoothd", "Host is down")] * 3 + [j("kernel", "ACPI Error: x"), j("a", None), "not json", j("foo", "broke")])
    assert g == [(3, "bluetoothd", "Host is down"), (1, "foo", "broke")]
