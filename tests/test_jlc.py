"""Tests for the read-only JLC EDA bridge."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from boardlens.jlc import (
    JLCBridge,
    JLCError,
    normalize_drc,
    select_pcb,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "example"

INFO = {
    "data": [
        {
            "name": "Board1",
            "pcb": {"uuid": "pcb-1", "name": "PCB1"},
        }
    ]
}

DRC = {
    "state": "failed",
    "totalCount": 3,
    "checkedAt": 123,
    "violations": [
        {
            "ruleName": "Common",
            "errorType": "No Connection",
            "layerIds": [1],
            "position": {"x": 1.0, "y": 2.0},
            "obj1": "pad-1",
            "obj1Type": "SMD Pad",
            "explanation": "Common",
        },
        {
            "ruleName": "Common",
            "errorType": "No Connection",
            "layerIds": [1],
            "position": {"x": 3.0, "y": 4.0},
            "obj1": "pad-2",
            "obj1Type": "SMD Pad",
            "explanation": "Common",
        },
        {
            "ruleName": "Import Changes",
            "errorType": "Netlist Error",
            "layerIds": [],
            "position": {"x": 0, "y": 0},
            "obj1": "",
            "obj1Type": "Schematic Netlist",
            "explanation": "PCB and schematic netlist does not match.",
        },
    ],
}


class SelectPcbTests(unittest.TestCase):
    def test_first_pcb(self):
        self.assertEqual(select_pcb(INFO)["uuid"], "pcb-1")

    def test_by_name(self):
        self.assertEqual(select_pcb(INFO, "PCB1")["uuid"], "pcb-1")

    def test_missing_name_raises(self):
        with self.assertRaises(JLCError):
            select_pcb(INFO, "NOPE")


class NormalizeDrcTests(unittest.TestCase):
    def test_counts_and_fields(self):
        data = normalize_drc(DRC)
        self.assertEqual(data["state"], "failed")
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["counts"], {"No Connection": 2, "Netlist Error": 1})
        self.assertEqual(data["violations"][0]["x"], 1.0)
        self.assertFalse(data["truncated"])

    def test_limit_truncates(self):
        data = normalize_drc(DRC, limit=2)
        self.assertEqual(len(data["violations"]), 2)
        self.assertTrue(data["truncated"])


class BridgeRunTests(unittest.TestCase):
    def test_run_drc_opens_and_closes(self):
        calls: list[list[str]] = []

        def runner(args, timeout):
            calls.append(list(args))
            if args[0] == "open":
                return {"sessionId": "s1"}
            if args[0] == "invoke":
                code = args[args.index("--code") + 1]
                if "getCurrentProjectInfo" in code:
                    return INFO
                if "checkDetailed" in code:
                    return {"tabId": "t1", "r": DRC}
            if args[0] == "session":
                return {"status": "closed"}
            raise AssertionError(f"unexpected args: {args}")

        bridge = JLCBridge(exe="fake-lceda-pro.exe", runner=runner)
        result = bridge.run_drc(FIXTURE)
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["pcb"]["name"], "PCB1")
        self.assertEqual(result["session"], "s1")

        methods = [call[0] for call in calls]
        self.assertEqual(methods[0], "open")
        self.assertEqual(methods[-1], "session")
        self.assertIn("--destroy", calls[-1])

        args_call = next(call for call in calls if call[0] == "invoke" and "checkDetailed" in call[call.index("--code") + 1])
        payload = json.loads(args_call[args_call.index("--args") + 1])
        self.assertEqual(payload["pcb"], "pcb-1")

    def test_unknown_pcb_raises_and_closes(self):
        def runner(args, timeout):
            if args[0] == "open":
                return {"sessionId": "s2"}
            if args[0] == "invoke":
                return INFO
            if args[0] == "session":
                return {"status": "closed"}
            raise AssertionError(f"unexpected args: {args}")

        bridge = JLCBridge(exe="fake-lceda-pro.exe", runner=runner)
        with self.assertRaises(JLCError):
            bridge.run_drc(FIXTURE, pcb="NOPE")


if __name__ == "__main__":
    unittest.main()
