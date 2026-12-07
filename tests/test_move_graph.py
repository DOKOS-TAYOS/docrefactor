import unittest

from docrefactor.move_graph import historical_move_graph


def candidate(item: str, origin: str, target: str, *blockers: str) -> dict:
    return {"item_id": item, "source_path": origin, "target_path": target,
            "blockers": list(blockers)}


class MoveGraphTests(unittest.TestCase):
    def test_chain_and_independent_operation(self) -> None:
        rows = [candidate("a", "x/a.txt", "y/a.txt", "observed_target_collision"),
                candidate("b", "y/a.txt", "z/a.txt"),
                candidate("c", "x/c.txt", "z/c.txt")]
        result = historical_move_graph(rows)
        self.assertEqual(result["status"], "hypothetical_order")
        self.assertEqual(result["edge_count"], 1)
        self.assertEqual(result["layers"], [["b", "c"], ["a"]])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result, historical_move_graph(list(reversed(rows))))

    def test_cycle_suppresses_all_layers(self) -> None:
        rows = [candidate("a", "x/a.txt", "y/a.txt"),
                candidate("b", "y/a.txt", "x/a.txt"),
                candidate("c", "x/c.txt", "z/c.txt")]
        result = historical_move_graph(rows)
        self.assertEqual(result["status"], "cycle")
        self.assertEqual(result["cycle_count"], 2)
        self.assertEqual(result["layers"], [])
        self.assertFalse(result["execution_authorized"])

    def test_three_node_cycle(self) -> None:
        rows = [candidate("a", "a.txt", "b.txt"),
                candidate("b", "b.txt", "c.txt"),
                candidate("c", "c.txt", "a.txt")]
        self.assertEqual(historical_move_graph(rows)["cycle_count"], 3)

    def test_collision_and_excluded_occupant(self) -> None:
        scenarios = [
            [candidate("a", "x/a.txt", "z/a.txt"),
             candidate("b", "y/a.txt", "z/A.txt")],
            [candidate("a", "x/a.txt", "z/a.txt", "observed_target_collision")],
            [candidate("a", "x/a.txt", "x/A.txt")],
            [candidate("a", "x/a.txt", "y/a.txt"),
             candidate("b", "y/A.txt", "z/a.txt")],
            [candidate("a", "x/a.txt", "z/a.txt"),
             candidate("b", "x/A.txt", "z/b.txt")],
        ]
        for rows in scenarios:
            with self.subTest(rows=rows):
                result = historical_move_graph(rows)
                self.assertEqual(result["status"], "structural_conflict")
                self.assertGreater(result["conflict_count"], 0)
                self.assertEqual(result["layers"], [])
                self.assertFalse(result["execution_authorized"])

    def test_historical_blockers_are_not_cleared(self) -> None:
        for blocker in ("explicit_operation_denial", "link_identity_unverified",
                        "ambiguous_source_spelling", "candidate_target_collision"):
            rows = [candidate("a", "x/a.txt", "z/a.txt", blocker)]
            self.assertEqual(historical_move_graph(rows)["status"], "structural_conflict")
            self.assertEqual(rows[0]["blockers"], [blocker])

    def test_empty_invalid_and_limit(self) -> None:
        self.assertEqual(historical_move_graph([])["status"], "empty")
        rows = [candidate("a", "x/a.txt", "z/a.txt")] * 2
        self.assertEqual(historical_move_graph(rows)["status"], "invalid")
        self.assertEqual(historical_move_graph(rows * 65)["status"], "limit")
