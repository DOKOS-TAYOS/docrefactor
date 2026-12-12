"""Local generated move/inverse profile; no external source or write authority."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_generated_recovery as controller
from docrefactor import local_namespace

OLD, NEW = "fictional.txt", "nested/fictional.txt"


class LocalGeneratedMoveTests(unittest.TestCase):
    def test_distinct_exact_confirmation_and_selection(self) -> None:
        selected = controller.preview(source=OLD, target=NEW, move=True)
        recovery = controller.preview(source=OLD, target=NEW)
        self.assertNotEqual(selected["scenario_digest"], recovery["scenario_digest"])
        self.assertNotEqual(selected["code_digest"], recovery["code_digest"])
        self.assertEqual(selected, controller.preview(source=OLD, target=NEW, move=True))
        for flag in ("execution_authorized", "source_writes", "existing_source_accepted",
                     "egress_authorized", "move_verified", "inverse_verified"):
            self.assertIs(selected[flag], False)
        for source, target in ((None, None), (OLD, "nested/other.txt"), ("empty.txt", NEW)):
            with self.assertRaises(RuntimeError):
                controller.preview(source=source, target=target, move=True)
        with patch.object(controller.namespace, "check") as witness:
            with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                controller.execute(recovery["scenario_digest"], confirmed=True,
                                   source=OLD, target=NEW, move=True)
            witness.assert_not_called()

    def test_move_sequence_stops_at_first_unverified_phase(self) -> None:
        anchor, approval = "a" * 64, "b" * 64
        expected = ["move-review", "move-forward", "move-check-forward", "move-inverse",
                    "move-check-inverse", "move-inverse", "move-check-inverse"]
        for stop in range(len(expected) + 1):
            calls = []

            def phase(command, *args):
                self.assertEqual(args, (anchor,) if not calls else (anchor, approval))
                calls.append(command)
                if len(calls) == stop:
                    raise RuntimeError("trace_unconfirmed")
                return approval if command == "move-review" else ""

            if stop:
                with self.assertRaisesRegex(RuntimeError, "trace_unconfirmed"):
                    controller._move_sequence(phase, anchor)
                self.assertEqual(calls, expected[:stop])
            else:
                controller._move_sequence(phase, anchor)
                self.assertEqual(calls, expected)

    def test_interruption_confirmation_and_sequence(self) -> None:
        normal = controller.preview(source=OLD, target=NEW, move=True)
        scenarios = [normal["scenario_digest"]]
        for point in controller.INTERRUPT_POINTS:
            selected = controller.preview(source=OLD, target=NEW, move=True, interrupt=point)
            scenarios.append(selected["scenario_digest"])
            self.assertFalse(selected["abrupt_interruption_verified"])
            self.assertFalse(selected["restart_reconciliation_verified"])
            with patch.object(controller.namespace, "check") as witness:
                with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                    controller.execute(normal["scenario_digest"], confirmed=True, source=OLD,
                                       target=NEW, move=True, interrupt=point)
                witness.assert_not_called()
            initial_check = "move-check-inverse" if point == "intent" else "move-check-forward"
            expected = (["move-review", "move-forward", "move-check-forward",
                         "move-interrupt-inverse", "move-check-inverse"]
                        if point == "inverse" else
                        ["move-review", "move-interrupt-" + point, initial_check,
                         "move-inverse", "move-check-inverse"])
            expected += ["move-inverse", "move-check-inverse"]
            for stop in range(len(expected) + 1):
                calls = []

                def phase(command, *args):
                    self.assertEqual(args, ("a" * 64,) if not calls else ("a" * 64, "b" * 64))
                    calls.append(command)
                    if len(calls) == stop:
                        raise RuntimeError("trace_unconfirmed")
                    return "b" * 64 if command == "move-review" else ""

                if stop:
                    with self.assertRaisesRegex(RuntimeError, "trace_unconfirmed"):
                        controller._interrupt_sequence(phase, "a" * 64, point)
                    self.assertEqual(calls, expected[:stop])
                else:
                    controller._interrupt_sequence(phase, "a" * 64, point)
                    self.assertEqual(calls, expected)
        self.assertEqual(len(set(scenarios)), 4)
        with self.assertRaisesRegex(RuntimeError, "local_interrupt_selection_invalid"):
            controller.preview(source=OLD, target=NEW, interrupt="forward")

    def test_batch_is_distinct_and_prefix_rollback_never_replays_forward(self) -> None:
        normal = controller.preview(source=OLD, target=NEW, move=True)
        batch = controller.preview(source=OLD, target=NEW, move=True, batch=True)
        interrupted = controller.preview(source=OLD, target=NEW, move=True,
                                         batch=True, interrupt="forward")
        self.assertEqual(len({normal["scenario_digest"], batch["scenario_digest"],
                              interrupted["scenario_digest"]}), 3)
        self.assertEqual(batch["selection"]["moves"],
                         [[OLD, NEW], ["empty.txt", "nested/empty.txt"]])
        self.assertFalse(batch["batch_verified"])
        self.assertFalse(batch["partial_batch_rollback_verified"])
        for options in ({"batch": True}, {"batch": True, "move": True, "interrupt": "unknown"}):
            with self.assertRaisesRegex(RuntimeError, "local_batch_selection_invalid"):
                controller.preview(source=OLD, target=NEW, **options)
        with patch.object(controller.namespace, "check") as witness:
            with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                controller.execute(normal["scenario_digest"], confirmed=True, source=OLD,
                                   target=NEW, move=True, batch=True)
            witness.assert_not_called()
        scenarios = {normal["scenario_digest"], batch["scenario_digest"]}
        for point in controller.BATCH_INTERRUPT_POINTS:
            selected = controller.preview(source=OLD, target=NEW, move=True,
                                          batch=True, interrupt=point)
            scenarios.add(selected["scenario_digest"])
            expected = ["move-review"]
            if point in {"inverse", "inverse-last"}:
                expected += ["move-forward", "move-check-forward"]
            expected += ["move-interrupt-" + point, {
                "intent": "move-check-inverse", "forward": "move-check-prefix",
                "forward-last": "move-check-forward", "inverse": "move-check-prefix",
                "inverse-last": "move-check-inverse",
            }[point]]
            if point != "inverse-last":
                expected += ["move-inverse", "move-check-inverse"]
            expected += ["move-inverse", "move-check-inverse"]
            for stop in range(len(expected) + 1):
                calls = []

                def phase(command, *args):
                    self.assertEqual(args, ("a" * 64,) if not calls else ("a" * 64, "b" * 64))
                    calls.append(command)
                    if len(calls) == stop:
                        raise RuntimeError("trace_unconfirmed")
                    return "b" * 64 if command == "move-review" else ""

                if stop:
                    with self.assertRaisesRegex(RuntimeError, "trace_unconfirmed"):
                        controller._interrupt_sequence(phase, "a" * 64, point, batch=True)
                    self.assertEqual(calls, expected[:stop])
                else:
                    controller._interrupt_sequence(phase, "a" * 64, point, batch=True)
                    self.assertEqual(calls, expected)
        self.assertEqual(len(scenarios), 7)
        for point in ("forward-last", "inverse-last"):
            with self.assertRaisesRegex(RuntimeError, "local_interrupt_selection_invalid"):
                controller.preview(source=OLD, target=NEW, move=True, interrupt=point)

    @unittest.skipUnless(sys.platform == "linux", "Linux descriptor-relative namespace checks only")
    def test_batch_prefix_refuses_ambiguous_names_and_nonprefix_without_mutation(self) -> None:
        import local_generated_move as move

        moves = [[OLD, NEW], ["empty.txt", "nested/empty.txt"]]
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            root = Path(temp)
            nested = root / "nested"
            nested.mkdir(mode=0o700)
            left = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, left)
            right = os.open(nested, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, right)
            parents = [(left, right)] * 2
            original = {OLD: b"fictional bytes", "empty.txt": b""}
            for first, second, expected in (
                ("old", "old", 0), ("new", "old", 1), ("new", "new", 2),
                ("old", "new", "prefix_conflict"),
                ("both", "old", "name_conflict"), ("new", "both", "name_conflict"),
                ("missing", "new", "name_conflict"), ("new", "missing", "name_conflict"),
            ):
                with self.subTest(first=first, second=second):
                    for path in (root / OLD, root / NEW, root / "empty.txt", nested / "empty.txt"):
                        if path.exists():
                            path.unlink()
                    for (old, new), state in zip(moves, (first, second), strict=True):
                        if state in {"old", "both"}:
                            (root / old).write_bytes(original[old])
                        if state in {"new", "both"}:
                            (root / new).write_bytes(b"intervening" if state == "both" else original[old])
                    def snapshot():
                        return {str(path.relative_to(root)): (
                            path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns,
                            path.stat().st_ctime_ns) for path in root.rglob("*") if path.is_file()}
                    before = snapshot()
                    if isinstance(expected, int):
                        self.assertEqual(move._observed_prefix(moves, parents), expected)
                    else:
                        with self.assertRaisesRegex(RuntimeError, "local_move_" + expected):
                            move._observed_prefix(moves, parents)
                    self.assertEqual(snapshot(), before)

    @unittest.skipUnless(sys.platform == "linux", "Linux exclusive rename only")
    def test_native_rename_never_overwrites_and_retains_inode(self) -> None:
        import local_generated_move as move

        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            root = Path(temp)
            nested = root / "nested"
            nested.mkdir(mode=0o700)
            original = root / OLD
            target = root / NEW
            original.write_bytes(b"fictional bytes")
            target.write_bytes(b"intervening bytes")
            before = original.stat()
            left = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, left)
            right = os.open(nested, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, right)
            with self.assertRaises(FileExistsError):
                move._rename(left, OLD, right, OLD)
            self.assertEqual(target.read_bytes(), b"intervening bytes")
            self.assertTrue(os.path.samestat(original.stat(), before))
            target.unlink()
            move._rename(left, OLD, right, OLD)
            self.assertFalse(original.exists())
            self.assertTrue(os.path.samestat(target.stat(), before))
            self.assertEqual(target.read_bytes(), b"fictional bytes")
            move._rename(right, OLD, left, OLD)
            self.assertFalse(target.exists())
            self.assertTrue(os.path.samestat(original.stat(), before))

    @unittest.skipUnless(sys.platform == "linux", "Linux private intent only")
    def test_intent_exclusive_exact_and_never_rewritten(self) -> None:
        import local_generated_move as move
        from docrefactor.generated_recovery_record import digest

        binding = {"fixture": "fictional", "revision": "a" * 64}
        approval = digest(binding)
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            root = Path(temp)
            parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, parent)
            with self.assertRaises(RuntimeError):
                move._intent(stack, parent, binding, "0" * 64, create=True)
            self.assertFalse((root / move.INTENT).exists())
            move._intent(stack, parent, binding, approval, create=True)
            record = root / move.INTENT
            before = record.stat()
            raw = record.read_bytes()
            move._intent(stack, parent, binding, approval, create=False)
            with self.assertRaises(FileExistsError):
                move._intent(stack, parent, binding, approval, create=True)
            self.assertEqual(record.read_bytes(), raw)
            self.assertEqual(record.stat().st_mtime_ns, before.st_mtime_ns)
            record.write_bytes(b"x" * len(raw))
            with self.assertRaisesRegex(RuntimeError, "local_move_intent_changed"):
                move._intent(stack, parent, binding, approval, create=False)

    @unittest.skipUnless(sys.platform == "linux", "Linux local native move only")
    def test_native_move_inverse_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        selected = controller.preview(source=OLD, target=NEW, move=True)
        result = controller.execute(selected["scenario_digest"], confirmed=True,
                                    source=OLD, target=NEW, move=True)
        self.assertEqual(result["status"], "verified_generated_move_inverse", result)
        for flag in ("recovery_verified", "plan_bound", "move_verified", "inverse_verified",
                     "independent_recovery_worker_observation_verified",
                     "source_offline_restoration_verified"):
            self.assertTrue(result[flag])
        for flag in ("execution_authorized", "egress_authorized", "source_writes",
                     "existing_source_accepted"):
            self.assertFalse(result[flag])
        self.assertEqual(result["blockers"], ["local_abrupt_interruption_unverified"])

    @unittest.skipUnless(sys.platform == "linux", "Linux local native interruption only")
    def test_native_interruptions_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        for point in controller.INTERRUPT_POINTS:
            with self.subTest(point=point):
                selected = controller.preview(source=OLD, target=NEW, move=True, interrupt=point)
                result = controller.execute(selected["scenario_digest"], confirmed=True,
                                            source=OLD, target=NEW, move=True, interrupt=point)
                self.assertEqual(result["status"], "verified_generated_interruption", result)
                for flag in ("abrupt_interruption_verified", "restart_reconciliation_verified",
                             "recovery_verified", "plan_bound",
                             "independent_recovery_worker_observation_verified",
                             "source_offline_restoration_verified"):
                    self.assertTrue(result[flag])
                for flag in ("execution_authorized", "egress_authorized", "source_writes",
                             "existing_source_accepted"):
                    self.assertFalse(result[flag])
                self.assertIs(result["move_verified"], point != "intent")
                self.assertIs(result["inverse_verified"], point != "intent")
                self.assertEqual(result["blockers"], ["local_other_interruption_cases_unverified",
                                                      "local_multi_operation_unverified"])

    @unittest.skipUnless(sys.platform == "linux", "Linux local native batch only")
    def test_native_batch_and_partial_rollback_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        for point in (None, *controller.BATCH_INTERRUPT_POINTS):
            with self.subTest(point=point):
                selected = controller.preview(source=OLD, target=NEW, move=True,
                                              batch=True, interrupt=point)
                result = controller.execute(selected["scenario_digest"], confirmed=True,
                                            source=OLD, target=NEW, move=True,
                                            batch=True, interrupt=point)
                self.assertEqual(result["status"], "verified_generated_batch_rollback" if point
                                 else "verified_generated_batch_inverse", result)
                full = point not in {"intent", "forward"}
                self.assertIs(result["batch_verified"], full)
                self.assertIs(result["partial_batch_rollback_verified"], point in {"forward", "inverse"})
                self.assertIs(result["move_verified"], full)
                self.assertIs(result["inverse_verified"], point != "intent")
                for flag in ("recovery_verified", "plan_bound",
                             "independent_recovery_worker_observation_verified",
                             "source_offline_restoration_verified"):
                    self.assertTrue(result[flag])
                for flag in ("execution_authorized", "egress_authorized", "source_writes",
                             "existing_source_accepted"):
                    self.assertFalse(result[flag])
                if point:
                    self.assertTrue(result["abrupt_interruption_verified"])
                    self.assertTrue(result["restart_reconciliation_verified"])


if __name__ == "__main__":
    unittest.main()
