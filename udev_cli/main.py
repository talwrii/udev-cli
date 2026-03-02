"""udev-cli: Print, filter, and react to udev events."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Optional


def device_to_dict(device, action: Optional[str] = None) -> dict:
    """Convert a pyudev Device to a JSON-serialisable dict."""
    d = {
        "action": action or device.action,
        "sys_path": device.sys_path,
        "sys_name": device.sys_name,
        "device_node": device.device_node,
        "device_type": device.device_type,
        "subsystem": device.subsystem,
        "driver": device.driver,
        "device_path": device.device_path,
        "tags": list(device.tags),
        "properties": dict(device.properties),
    }
    return d


def load_values_file(path: str) -> list[str]:
    """Load values from a file, one per line."""
    values = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            values.append(line)
    return values


def resolve_filters(raw_filters: list[list[str]]) -> list[tuple[str, list[str]]]:
    """Resolve -f args into (key, [values]) pairs.

    -f KEY VALUE  ->  (KEY, [VALUE])
    -f KEY @file  ->  (KEY, [val1, val2, ...])

    All pairs must match (AND). Multiple values = any can match (OR).
    """
    resolved = []
    for parts in raw_filters:
        if len(parts) != 2:
            print(f"Error: -f expects KEY VALUE, got: {' '.join(parts)}", file=sys.stderr)
            sys.exit(1)
        key, value = parts
        if value.startswith("@"):
            path = value[1:]
            values = load_values_file(path)
            if not values:
                print(f"Warning: no values in {path}", file=sys.stderr)
            resolved.append((key, values))
        else:
            resolved.append((key, [value]))
    return resolved


def matches_filters(device, action: Optional[str], filters: list[tuple[str, list[str]]], actions: list[str]) -> bool:
    """Check if a device event matches filters.

    All filter keys must match (AND).
    For each key, device value must be in the values list (OR).
    """
    act = action or device.action
    if actions and act not in actions:
        return False

    for key, values in filters:
        dev_value = device.get(key)
        if dev_value is None or dev_value not in values:
            return False

    return True


def cmd_monitor(args):
    """Monitor udev events and print as JSONL."""
    import pyudev

    context = pyudev.Context()
    monitor = pyudev.Monitor.from_netlink(context)

    if args.subsystem:
        for sub in args.subsystem:
            monitor.filter_by(sub)

    filters = resolve_filters(args.filter or [])
    actions = [a.strip() for a in args.action.split(",")] if args.action else []

    for device in iter(monitor.poll, None):
        action = device.action

        if not matches_filters(device, action, filters, actions):
            continue

        event = device_to_dict(device, action)

        line = json.dumps(event)
        print(line, flush=True)

        if args.run:
            try:
                subprocess.Popen(
                    [args.run, line],
                    stdout=None, stderr=None,
                )
            except Exception as e:
                print(json.dumps({"error": str(e)}), file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Print, filter, and react to udev events as JSONL",
        prog="udev-cli",
    )
    parser.add_argument("-s", "--subsystem", action="append", help="Filter by subsystem (e.g. block, usb, input)")
    parser.add_argument("-a", "--action", help="Filter by action (comma-separated: add,remove,change)")
    parser.add_argument("-f", "--filter", nargs=2, action="append", metavar=("KEY", "VALUE"), help="Filter by property: KEY VALUE or KEY @filepath")
    parser.add_argument("--run", help="Run command on match (event JSON passed as first arg)")

    args = parser.parse_args()
    cmd_monitor(args)


if __name__ == "__main__":
    main()