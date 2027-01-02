import unittest

from qualification.power import finish, machine
from qualification.protocol import Fault


class Monitor:
    def __init__(self, events, at_quit):
        self.events = events
        self.at_quit = at_quit

    def command(self, name):
        if name == "query-status":
            return {"running": True}
        if name == "quit":
            self.events.extend(self.at_quit)


class Power(unittest.TestCase):
    def test_fixed_machines(self):
        for case in ("sleep", "deep", "route"):
            args = machine(case)
            self.assertEqual(args[args.index("-accel")+1], "tcg")
            self.assertEqual(args[args.index("-nic")+1], "none")
            self.assertEqual(args[args.index("-smp")+1], "4")
            board = args[args.index("-machine")+1].split(",")
            self.assertIn("virtualization=on", board)
            self.assertEqual("secure=on" in board, case == "deep")
        with self.assertRaises(Fault):
            machine("custom")

    def test_host_quit(self):
        finish(Monitor([], []))
        finish(Monitor([], [("SHUTDOWN", False)]))

    def test_guest_events_and_premature_stop(self):
        with self.assertRaises(Fault):
            finish(Monitor([("SHUTDOWN", False)], []))
        for event in ("RESET", "SHUTDOWN", "GUEST_PANICKED"):
            with self.assertRaises(Fault):
                finish(Monitor([], [(event, True)]))

    def test_wrong_or_early_route_output(self):
        from unittest.mock import Mock
        from qualification.power import EXPECTED, lifecycle
        qmp, console = Mock(), Mock()
        console.line.return_value = b"PASS"
        with self.assertRaisesRegex(Fault, "delivery"):
            lifecycle(qmp, console)
        console.line.return_value = EXPECTED["route"]
        qmp.command.return_value = {"running": True}
        qmp.events = [("RESET", True)]
        with self.assertRaisesRegex(Fault, "early_event"):
            lifecycle(qmp, console)
        console.proc.stdin.write.assert_not_called()
