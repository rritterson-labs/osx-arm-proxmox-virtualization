"""Strict records from the synthetic guest. Never forward console text."""
import re

READY = {"efi": 0x101, "storage": 0x102, "el2": 0x103, "smp": 0x104}
FIELDS = {
    "efi": ("el", "timer", "mmfr0", "descriptors", "freepages", "acpi",
            "fdt", "gic", "gicd", "uart", "cpus"),
    "el2": ("el", "roundtrip"),
    "smp": ("el", "secondaries", "ticks", "irq"),
    "storage": ("el", "timer", "gic", "before", "prior", "disk", "variable"),
}


class Fault(Exception):
    """Only fixed failure categories may enter a public report."""


def require(condition, code):
    if not condition:
        raise Fault(code)


class Boot:
    def __init__(self, kind, nonce):
        self.keys = iter(("ready", "nonce", *FIELDS[kind], "done"))
        self.ready = READY[kind]
        self.nonce = nonce
        self.values = {}
        self.complete = False

    def line(self, data):
        require(not re.search(rb"panic|fatal|synchronous exception|assertion failed", data, re.I),
                "guest_failure")
        # Firmware may prepend terminal escape sequences before the first marker.
        if b"@" not in data:
            return
        event = re.fullmatch(rb"@([a-z0-9]+)=([a-f0-9]{16})", data[data.index(b"@"):])
        require(event is not None, "invalid_record")
        key = event[1].decode()
        value = int(event[2], 16)
        require(key == next(self.keys, None), "event_order")
        if key == "ready":
            require(value == self.ready, "fixture_or_schema")
        elif key in ("nonce", "done"):
            require(value == self.nonce, "stale_boot")
            self.complete = key == "done"
        else:
            self.values[key] = value
        return key

    def result(self, kind, el, gic, cpus):
        require(self.complete, "incomplete")
        return observations(self.values.copy(), kind, el, gic, cpus)


def observations(v, kind, el, gic, cpus):
    require(v["el"] == el, "incompatible_exception_level")
    if kind == "efi":
        require(v["descriptors"] and v["freepages"] and v["timer"], "missing_inventory")
        require(v["acpi"] == 1 and v["fdt"] in (0, 1), "missing_acpi")
        require(v["uart"] and v["gicd"], "missing_device")
        require(v["gic"] == gic and v["cpus"] == cpus, "topology")
        granule = (v["mmfr0"] >> 20) & 15
        v["granule_16k"] = {0: "absent", 1: "supported", 2: "supported"}.get(granule, "unknown")
    elif kind == "storage":
        require(v["gic"] == gic, "topology")
    elif kind == "el2":
        require(v["roundtrip"] == 0x51, "transition")
    else:
        require(v["irq"] == 27 and v["ticks"] >= 10000, "timer")
        require(v["secondaries"] == 14 and cpus == 4, "secondary_start")
    return v
