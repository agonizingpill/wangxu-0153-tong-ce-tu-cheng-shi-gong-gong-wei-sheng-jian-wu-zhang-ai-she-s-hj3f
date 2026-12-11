"""Hotline intake and period briefing regression tests."""
import time

from runtime.dispatch import canonical
from runtime.storage import connect, transaction
from tests.base import ScenarioCase


# 榆街：两单扶手、三单更换台。柳街正好相反。
NARRATIVE = [
    ("yu-rails-1", "yu", "rails", 1),
    ("yu-rails-2", "yu", "rails", 1),
    ("yu-changing-1", "yu", "changing", 0),
    ("yu-changing-2", "yu", "changing", 0),
    ("yu-changing-3", "yu", "changing", 0),
    ("liu-rails-1", "liu", "rails", 1),
    ("liu-rails-2", "liu", "rails", 1),
    ("liu-rails-3", "liu", "rails", 1),
    ("liu-changing-1", "liu", "changing", 0),
    ("liu-changing-2", "liu", "changing", 0),
]


def register_narrative(case, body_extra=None):
    for ticket, street, need, found in NARRATIVE:
        body = {
            "ticket": ticket,
            "period": "current",
            "street": street,
            "need": need,
            "found": bool(found),
        }
        if body_extra:
            body.update(body_extra)
        case.call("register-hotline-call", body, role="operator")


class NarrativeBriefingTests(ScenarioCase):
    def test_all_ten_valid_calls_count_including_unmatched(self):
        register_narrative(self)
        preview = self.call("briefing-columns", {"period": "current"}, role="viewer")

        self.assertEqual(preview["total"], 10)
        self.assertEqual(preview["minimum_column"], 5)
        self.assertTrue(preview["publishable"])
        # Both street and equipment partitions are valid; the map's deterministic
        # policy uses the geographic/street basis first for the street briefing.
        self.assertEqual(preview["dimension"], "block")
        self.assertEqual(
            [(column["name"], column["count"]) for column in preview["columns"]],
            [("yu", 5), ("liu", 5)],
        )
        self.assertEqual(
            {column["name"]: column["count"] for column in preview["equipment"]["columns"]},
            {"rails": 5, "changing": 5},
        )
        self.assertTrue(all(column["count"] >= 5 for column in preview["columns"]))

    def test_publish_freezes_street_columns_and_issue_can_be_queried(self):
        register_narrative(self)
        issue = self.call("publish-briefing", {"period": "current"}, role="operator")

        self.assertEqual(issue["issue"], "B-0001")
        self.assertEqual(issue["issue_no"], 1)
        self.assertEqual(issue["dimension"], "block")
        self.assertEqual(issue["total"], 10)
        self.assertEqual(
            [(column["name"], column["count"]) for column in issue["columns"]],
            [("yu", 5), ("liu", 5)],
        )

        # The printed briefing must not contain any ticket identifier.
        encoded = canonical(issue)
        self.assertNotIn("yu-rails-1", encoded)
        self.assertNotIn("liu-changing-2", encoded)

        recorded = self.call("briefing-record", {"issue": "B-0001"}, role="viewer")
        self.assertEqual(recorded["issue"], issue["issue"])
        self.assertEqual(recorded["dimension"], issue["dimension"])
        self.assertEqual(recorded["total"], issue["total"])
        self.assertEqual(
            [(column["name"], column["count"]) for column in recorded["columns"]],
            [(column["name"], column["count"]) for column in issue["columns"]],
        )

    def test_late_call_goes_to_next_period_and_does_not_change_issued_brief(self):
        register_narrative(self)
        issue = self.call("publish-briefing", {"period": "current"}, role="operator")

        late = self.call("register-hotline-call", {
            "ticket": "late-changing-1",
            "period": "current",
            "street": "yu",
            "need": "changing",
            "found": False,
        }, role="operator")
        self.assertEqual(late["period_no"], 2)
        self.assertEqual(late["late"], 1)
        self.assertEqual(late["source_period_no"], 1)
        self.assertEqual(late["reason"], "no_verified_access")
        self.assertIn("没有合适公厕", late["message"])

        old_issue = self.call("briefing-record", {"issue": issue["issue"]}, role="viewer")
        self.assertEqual(old_issue["total"], 10)
        self.assertEqual(
            sum(column["count"] for column in old_issue["columns"]), 10,
        )

        next_preview = self.call("briefing-preview", {}, role="viewer")
        self.assertEqual(next_preview["period_no"], 2)
        self.assertEqual(next_preview["total"], 1)
        self.assertFalse(next_preview["publishable"])

        # Republishing the same period/issue is a retry and never creates another sheet.
        retry = self.call("publish-briefing", {"period": "current"}, role="operator")
        self.assertEqual(retry["issue"], issue["issue"])
        self.assertTrue(retry["replayed"])
        with connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM briefing_issues").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM briefing_columns").fetchone()[0], 2)

    def test_same_ticket_retry_is_not_counted_twice(self):
        body = {
            "ticket": "retry-call-1",
            "period": "current",
            "street": "yu",
            "need": "rails",
            "found": True,
        }
        first = self.call("register-hotline-call", body, role="operator")
        second = self.call("register-hotline-call", body, role="operator")
        self.assertFalse(first["replayed"])
        self.assertTrue(second["replayed"])
        self.assertEqual(second["ticket"], first["ticket"])
        with connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM hotline_calls").fetchone()[0], 1)

    def test_explicit_equipment_basis_publishes_procurement_view(self):
        register_narrative(self)
        issue = self.call(
            "publish-briefing",
            {"period": "current", "dimension": "equipment"},
            role="operator",
        )
        self.assertEqual(issue["dimension"], "equipment")
        self.assertEqual(
            [(column["name"], column["count"]) for column in issue["columns"]],
            [("rails", 5), ("changing", 5)],
        )
        record = self.call("issue-record", {"issue_no": 1}, role="viewer")
        self.assertEqual(record["dimension"], "equipment")
        self.assertEqual(
            {column["name"]: column["count"] for column in record["columns"]},
            {"rails": 5, "changing": 5},
        )

    def test_chinese_equipment_values_are_canonicalized_with_labels(self):
        response = self.call("register-hotline-call", {
            "ticket": "cn-1",
            "period": "cn-period",
            "street": "榆街",
            "need": "扶手",
            "found": True,
        }, role="operator")
        self.assertEqual(response["need"], "rails")
        self.assertEqual(response["need_label"], "扶手")
        preview = self.call("briefing-preview", {"period": "cn-period"}, role="viewer")
        equipment = preview["equipment"]["columns"][0]
        self.assertEqual(equipment["name"], "rails")
        self.assertEqual(equipment["label"], "扶手")
        block = preview["block"]["columns"][0]
        self.assertEqual(block["name"], "榆街")
        self.assertEqual(block["label"], "榆街")

    def test_registration_can_derive_map_match_and_unmatched_outcome(self):
        map_query = {
            "x": 12, "y": 4, "minute": 22, "radius": 10,
            "min_door": 90, "max_slope": 0.08, "query": "oak",
        }
        rail = self.call("register-hotline-call", {
            **map_query, "ticket": "map-rail", "period": "map",
            "street": "oak", "need": "rails",
        }, role="operator")
        self.assertEqual(rail["found"], 1)
        self.assertEqual(rail["facility"], "WC-3")
        self.assertEqual(rail["reason"], "matched")

        changing = self.call("register-hotline-call", {
            **map_query, "ticket": "map-changing", "period": "map",
            "street": "oak", "need": "changing",
        }, role="operator")
        self.assertEqual(changing["found"], 0)
        self.assertIsNone(changing["facility"])
        self.assertEqual(changing["reason"], "no_verified_access")
        self.assertIn("没有合适公厕", changing["message"])

        demand = self.call("hotline-equipment-demand", {"period": "map"}, role="operator")
        self.assertEqual(
            {row["equipment"]: row["demand"] for row in demand["records"]},
            {"rails": 1, "changing": 1},
        )


class BriefingSelectionTests(ScenarioCase):
    def add_calls(self, records, period="selection"):
        for index, (street, need, found) in enumerate(records, 1):
            self.call("register-hotline-call", {
                "ticket": f"{period}-{index:03d}",
                "period": period,
                "street": street,
                "need": need,
                "found": found,
            }, role="operator")

    def test_period_below_five_is_not_published(self):
        self.add_calls([("yu", "rails", 1)] * 4, period="small")
        preview = self.call("briefing-preview", {"period": "small"}, role="viewer")
        self.assertEqual(preview["total"], 4)
        self.assertFalse(preview["publishable"])
        self.rejected(
            409, "publish-briefing", {"period": "small"},
            role="operator", code="period_too_small",
        )
        self.assertEqual(self.call("briefing-list", {}, role="viewer")["count"], 0)

    def test_five_identical_calls_report_total_only(self):
        self.add_calls([("yu", "rails", 1)] * 5, period="single")
        preview = self.call("briefing-preview", {"period": "single"}, role="viewer")
        self.assertEqual(preview["dimension"], "total")
        self.assertEqual(preview["columns"][0]["count"], 5)
        issue = self.call("publish-briefing", {"period": "single"}, role="operator")
        self.assertEqual(issue["dimension"], "total")
        self.assertEqual(issue["total"], 5)

    def test_equipment_is_chosen_when_street_cells_are_too_small(self):
        # 街区 6/4 cannot form two five-plus columns; equipment is exactly 5/5.
        records = [
            ("yu", "rails", 1), ("yu", "rails", 1), ("yu", "rails", 1),
            ("yu", "changing", 0), ("yu", "changing", 0), ("yu", "changing", 0),
            ("liu", "rails", 1), ("liu", "rails", 1),
            ("liu", "changing", 0), ("liu", "changing", 0),
        ]
        self.add_calls(records, period="mixed")
        preview = self.call("briefing-columns", {"period": "mixed"}, role="viewer")
        self.assertEqual(preview["dimension"], "equipment")
        self.assertEqual(
            [(column["name"], column["count"]) for column in preview["columns"]],
            [("rails", 5), ("changing", 5)],
        )
        self.rejected(
            409, "publish-briefing",
            {"period": "mixed", "dimension": "block"},
            role="operator", code="column_below_minimum",
        )
        issue = self.call("publish-briefing", {"period": "mixed"}, role="operator")
        self.assertEqual(issue["dimension"], "equipment")

    def test_neither_dimension_separates_and_total_is_published(self):
        # Street marginal 6/4 and equipment marginal 7/3 both have a cell below 5.
        records = [
            ("yu", "rails", 1), ("yu", "rails", 1), ("yu", "rails", 1),
            ("yu", "changing", 0), ("yu", "changing", 0), ("yu", "changing", 0),
            ("liu", "rails", 1), ("liu", "rails", 1), ("liu", "rails", 1),
            ("liu", "changing", 0),
        ]
        self.add_calls(records, period="unsplittable")
        preview = self.call("briefing-preview", {"period": "unsplittable"}, role="viewer")
        self.assertEqual(preview["dimension"], "total")
        self.assertEqual(preview["columns"], [{
            "dimension": "total", "name": "total", "key": "total",
            "column": "total", "label": "总数", "display_name": "总数",
            "count": 10, "ordinal": 1,
        }])
        issue = self.call("publish-briefing", {"period": "unsplittable"}, role="operator")
        self.assertEqual(issue["dimension"], "total")
        self.assertEqual(issue["columns"][0]["count"], 10)

    def test_viewer_can_read_but_cannot_register_or_publish(self):
        body = {"ticket": "role-1", "period": "role", "street": "yu", "need": "rails", "found": True}
        self.rejected(403, "register-hotline-call", body, role="viewer", code="forbidden")
        self.rejected(403, "publish-briefing", {"period": "role"}, role="viewer", code="forbidden")
        # Admin can perform the same staff workflow.
        self.call("register-hotline-call", body, role="admin")
        self.assertEqual(
            self.call("hotline-calls", {"period": "role"}, role="viewer")["count"], 1,
        )


class BriefingPerformanceTests(ScenarioCase):
    def test_38th_of_40_complete_current_queries_is_under_4ms(self):
        with transaction(self.db) as conn:
            conn.execute(
                "INSERT INTO briefing_periods(period_no, period_key, state, issue_no) "
                "VALUES (1, 'old', 'published', 1)"
            )
            conn.execute(
                "INSERT INTO briefing_issues"
                "(issue_no, issue_code, period_no, dimension, total, selection_reason, snapshot) "
                "VALUES (1, 'B-0001', 1, 'total', 60000, 'old_period', '{}')"
            )
            conn.executemany(
                "INSERT INTO hotline_calls "
                "(ticket, period_no, period_key, street, need, need_label, found, late, sequence) "
                "VALUES (?, 1, 'old', ?, ?, ?, 1, 0, ?)",
                [
                    (
                        f"old-{index:05d}",
                        f"street-{index % 7}",
                        "rails" if index % 2 == 0 else "changing",
                        "扶手" if index % 2 == 0 else "更换台",
                        index + 1,
                    )
                    for index in range(60_000)
                ],
            )
            conn.execute(
                "INSERT INTO briefing_periods(period_no, period_key, state) "
                "VALUES (2, 'current', 'open')"
            )
            conn.executemany(
                "INSERT INTO hotline_calls "
                "(ticket, period_no, period_key, street, need, need_label, found, late, sequence) "
                "VALUES (?, 2, 'current', ?, ?, ?, ?, 0, ?)",
                [
                    (ticket, street, need, "扶手" if need == "rails" else "更换台", found, index + 1)
                    for index, (ticket, street, need, found) in enumerate(NARRATIVE)
                ],
            )

        # Warm the connection/schema caches once; the measured contract is forty
        # complete period reads after that.
        warm = self.call("briefing-columns", {}, role="viewer")
        self.assertEqual(warm["total"], 10)

        latencies_ms = []
        response = None
        for _ in range(40):
            started = time.perf_counter()
            response = self.call("briefing-columns", {}, role="viewer")
            latencies_ms.append((time.perf_counter() - started) * 1000)
            self.assertEqual(response["total"], 10)
            self.assertEqual(sum(column["count"] for column in response["columns"]), 10)

        latencies_ms.sort()
        self.assertLess(
            latencies_ms[37], 4.0,
            f"38th complete briefing read took {latencies_ms[37]:.3f} ms; "
            f"readings={[round(value, 3) for value in latencies_ms]}",
        )
