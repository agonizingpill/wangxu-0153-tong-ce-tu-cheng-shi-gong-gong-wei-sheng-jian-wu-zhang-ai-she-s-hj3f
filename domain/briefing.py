"""Hotline navigation-help ledger and frozen street/equipment briefings.

The hotline accepts every valid help ticket, including calls for which the map
finds no suitable accessible toilet.  A briefing never contains ticket numbers;
each published column has at least five tickets and every ticket in the period is
included exactly once.  Publication freezes the selected column names/counts so
later (late) arrivals belong to the next period.
"""
from __future__ import annotations

import json
from unicodedata import normalize

from domain.inputs import fail, rows

MIN_COLUMN_COUNT = 5
DIMENSIONS = ("block", "equipment")

DIMENSION_LABELS = {
    "block": "街区",
    "equipment": "设备",
    "total": "总数",
}

NEED_LABELS = {
    "rails": "扶手",
    "changing": "更换台",
    "alarm": "呼铃",
    "wash": "盥洗设备",
}

TICKET_KEYS = (
    "ticket", "ticket_id", "call_id", "call_no", "call_number",
    "hotline_call", "request", "request_id", "order", "order_id", "slip",
)
PERIOD_KEYS = (
    "period", "period_key", "period_id", "period_no", "issue_period",
    "report_period", "term", "cycle", "phase", "期号", "期",
)
STREET_KEYS = (
    "street", "street_name", "block", "block_name", "area", "neighborhood",
    "road", "location_name", "街区", "街道",
)
NEED_KEYS = (
    "need", "equipment", "equipment_type", "device", "device_type",
    "category", "demand", "facility_need", "requirement", "need_type", "设备",
)
FOUND_KEYS = ("found", "matched", "located", "has_facility", "resolved", "success", "ok")
FACILITY_KEYS = ("facility", "facility_id", "selected", "location", "toilet", "site")
DIMENSION_KEYS = (
    "dimension", "basis", "group_by", "grouping", "caliber",
    "report_dimension", "breakdown", "口径",
)
ISSUE_KEYS = ("issue", "issue_code", "issue_id", "issue_number", "issue_no")

CURRENT_PERIOD_VALUES = {
    "current", "open", "active", "now", "this", "latest", "current-period",
    "本期", "这期", "当前", "当前期",
}

DIMENSION_VALUES = {
    "block": "block", "blocks": "block", "street": "block", "streets": "block",
    "jiequ": "block", "jiedao": "block", "街区": "block", "街道": "block",
    "按街区": "block", "按街道": "block",
    "equipment": "equipment", "equipments": "equipment", "device": "equipment",
    "devices": "equipment", "need": "equipment", "needs": "equipment",
    "demand": "equipment", "device_type": "equipment", "equipment_type": "equipment",
    "设备": "equipment", "器材": "equipment", "按设备": "equipment",
    "按设备类型": "equipment",
    "total": "total", "totals": "total", "all": "total", "overall": "total",
    "summary": "total", "count-only": "total", "总数": "total", "合计": "total",
    "只报总数": "total", "全部": "total",
}

NEED_VALUES = {
    "rails": "rails", "rail": "rails", "handrail": "rails", "handrails": "rails",
    "grab-bar": "rails", "grab_bar": "rails", "grabbar": "rails",
    "扶手": "rails", "栏杆": "rails", "拉杆": "rails", "无障碍扶手": "rails",
    "changing": "changing", "changing-table": "changing", "changing_table": "changing",
    "changingtable": "changing", "change-table": "changing", "change_table": "changing",
    "changing-unit": "changing", "更换台": "changing", "更换床": "changing",
    "换台": "changing", "护理台": "changing", "更衣台": "changing",
    "alarm": "alarm", "alarms": "alarm", "call-bell": "alarm", "call_bell": "alarm",
    "callbell": "alarm", "emergency-call": "alarm", "呼铃": "alarm",
    "呼叫铃": "alarm", "紧急呼铃": "alarm",
    "wash": "wash", "washing": "wash", "washbasin": "wash", "sink": "wash",
    "洗手": "wash", "洗手台": "wash", "盥洗": "wash",
}

FOUND_TRUE = {"true", "1", "yes", "y", "found", "matched", "match", "located", "success", "ok", "resolved", "已找到", "找到", "是", "有"}
FOUND_FALSE = {"false", "0", "no", "n", "not-found", "not_found", "unmatched", "no-match", "no_match", "no_verified_access", "未找到", "没有", "无", "否", "失败"}


def _clean_text(value, key, maximum=160):
    if not isinstance(value, str):
        fail(f"{key} requires text", 400, "invalid_input")
    result = normalize("NFKC", value).strip()
    if not result or len(result) > maximum or any(ord(char) < 32 for char in result):
        fail(f"{key} contains invalid text", 400, "invalid_input")
    return result


def _pick(body, keys):
    for key in keys:
        if key in body and body[key] is not None:
            return key, body[key]
    return None, None


def _optional_int(body, keys, minimum=1, maximum=10**9):
    _, raw = _pick(body, keys)
    if raw is None:
        return None
    if type(raw) is not int or not minimum <= raw <= maximum:
        fail(f"{'/'.join(keys)} requires an integer within [{minimum}, {maximum}]", 400, "invalid_input")
    return raw


def parse_dimension(body):
    _, raw = _pick(body, DIMENSION_KEYS)
    if raw is None:
        return None
    if not isinstance(raw, str):
        fail("dimension requires text", 400, "invalid_input")
    value = normalize("NFKC", raw).strip().casefold().replace(" ", "_")
    # Chinese keys are not affected by case folding; check the original normalized
    # form as well because replacing spaces is only useful for English phrases.
    original = normalize("NFKC", raw).strip()
    return DIMENSION_VALUES.get(value) or DIMENSION_VALUES.get(original)


def normalize_need(raw):
    value = _clean_text(raw, "need", 80)
    folded = value.casefold().replace("-", "_").replace(" ", "_")
    return NEED_VALUES.get(folded) or NEED_VALUES.get(value) or value


def need_label(need):
    return NEED_LABELS.get(need, need)


def parse_found(body):
    for key in FOUND_KEYS:
        if key in body and body[key] is not None:
            value = body[key]
            if isinstance(value, bool):
                return int(value)
            if type(value) is int and value in (0, 1):
                return value
            if isinstance(value, str):
                token = normalize("NFKC", value).strip().casefold()
                if token in FOUND_TRUE:
                    return 1
                if token in FOUND_FALSE:
                    return 0
            fail("found must be a boolean or a supported match result", 400, "invalid_input")
    for key in ("reason", "result", "status"):
        if key in body and isinstance(body[key], str):
            token = body[key].strip().casefold()
            if token in FOUND_TRUE:
                return 1
            if token in FOUND_FALSE:
                return 0
    return None


def _period_by_key_or_no(conn, raw):
    if isinstance(raw, int):
        row = conn.execute("SELECT * FROM briefing_periods WHERE period_no=?", (raw,)).fetchone()
        return dict(row) if row else None
    value = _clean_text(raw, "period", 96)
    if value.isdigit():
        row = conn.execute("SELECT * FROM briefing_periods WHERE period_no=?", (int(value),)).fetchone()
        if row:
            return dict(row)
    row = conn.execute("SELECT * FROM briefing_periods WHERE period_key=?", (value,)).fetchone()
    return dict(row) if row else None


def resolve_period(conn, body=None, *, create=True):
    """Resolve the period named by the body, or the current open/latest period."""
    body = body or {}
    _, raw = _pick(body, PERIOD_KEYS)
    if raw is None:
        row = conn.execute(
            "SELECT * FROM briefing_periods WHERE state='open' ORDER BY period_no DESC LIMIT 1"
        ).fetchone()
        if row is None:
            row = conn.execute(
                "SELECT * FROM briefing_periods ORDER BY period_no DESC LIMIT 1"
            ).fetchone()
        if row is not None:
            return dict(row)
        if not create:
            return None
        conn.execute(
            "INSERT INTO briefing_periods(period_no, period_key, state) VALUES (1, 'current', 'open')"
        )
        row = conn.execute("SELECT * FROM briefing_periods WHERE period_no=1").fetchone()
        return dict(row)

    if isinstance(raw, str) and normalize("NFKC", raw).strip().casefold() in CURRENT_PERIOD_VALUES:
        # The literal 'current' period is the issue workflow under discussion.
        # Prefer its stable key so a retry after rollover still finds that issue.
        row = conn.execute("SELECT * FROM briefing_periods WHERE period_key='current'").fetchone()
        if row is not None:
            return dict(row)
        row = conn.execute(
            "SELECT * FROM briefing_periods WHERE state='open' ORDER BY period_no DESC LIMIT 1"
        ).fetchone()
        if row is not None:
            return dict(row)
        row = conn.execute("SELECT * FROM briefing_periods ORDER BY period_no DESC LIMIT 1").fetchone()
        if row is not None:
            return dict(row)
        if not create:
            return None
        conn.execute(
            "INSERT INTO briefing_periods(period_no, period_key, state) VALUES (1, 'current', 'open')"
        )
        row = conn.execute("SELECT * FROM briefing_periods WHERE period_no=1").fetchone()
        return dict(row)

    period = _period_by_key_or_no(conn, raw)
    if period is not None or not create:
        return period
    key = _clean_text(raw, "period", 96)
    conn.execute(
        "INSERT INTO briefing_periods(period_key, state) VALUES (?, 'open')",
        (key,),
    )
    row = conn.execute("SELECT * FROM briefing_periods WHERE period_key=?", (key,)).fetchone()
    return dict(row)


def ensure_next_open_period(conn):
    row = conn.execute(
        "SELECT * FROM briefing_periods WHERE state='open' ORDER BY period_no DESC LIMIT 1"
    ).fetchone()
    if row is not None:
        return dict(row)
    next_no = conn.execute("SELECT COALESCE(MAX(period_no), 0) + 1 FROM briefing_periods").fetchone()[0]
    key = f"period-{next_no:04d}"
    conn.execute(
        "INSERT INTO briefing_periods(period_no, period_key, state) VALUES (?, ?, 'open')",
        (next_no, key),
    )
    row = conn.execute("SELECT * FROM briefing_periods WHERE period_no=?", (next_no,)).fetchone()
    return dict(row)


def ticket_view(row):
    item = dict(row)
    item["block"] = item["street"]
    item["equipment"] = item["need"]
    item["equipment_label"] = need_label(item["need"])
    item["matched"] = bool(item["found"]) if item["found"] is not None else None
    item["counted"] = True
    item["state"] = "recorded"
    return item


def register_hotline_call(conn, body, role=None):
    _, ticket_raw = _pick(body, TICKET_KEYS)
    if ticket_raw is None:
        fail("ticket requires the hotline call number", 400, "invalid_input")
    ticket = _clean_text(ticket_raw, "ticket", 96)

    existing = conn.execute("SELECT * FROM hotline_calls WHERE ticket=?", (ticket,)).fetchone()
    if existing is not None:
        # A retried original ticket is the same help order and never counts twice.
        view = ticket_view(existing)
        view["replayed"] = True
        view["duplicate"] = True
        return view

    _, street_raw = _pick(body, STREET_KEYS)
    if street_raw is None:
        fail("street requires the caller's street or block", 400, "invalid_input")
    street = _clean_text(street_raw, "street", 160)

    _, need_raw = _pick(body, NEED_KEYS)
    if need_raw is None:
        fail("need requires the requested equipment", 400, "invalid_input")
    need = normalize_need(need_raw)
    found = parse_found(body)

    _, facility_raw = _pick(body, FACILITY_KEYS)
    facility = _clean_text(facility_raw, "facility", 96) if facility_raw is not None else None

    if found is None and all(
        key in body for key in ("x", "y", "minute", "radius", "min_door", "max_slope", "query")
    ):
        # When the operator registers through the map query itself, derive the
        # outcome with the same hard gates as online navigation.  Unmatched
        # changing-table requests are still valid hotline tickets.
        from domain.request import search_access

        lookup = search_access(conn, body, role or "operator")
        if lookup.get("candidates"):
            found = 1
            if facility is None:
                facility = lookup["candidates"][0]["facility"]
        else:
            found = 0

    period = resolve_period(conn, body)
    late = 0
    source_period_no = None
    if period["state"] == "published":
        # A record arriving after the issue cutoff is carried into the next period.
        late = 1
        source_period_no = period["period_no"]
        period = ensure_next_open_period(conn)

    sequence = conn.execute(
        "SELECT COALESCE(MAX(sequence), 0) + 1 FROM hotline_calls WHERE period_no=?",
        (period["period_no"],),
    ).fetchone()[0]

    conn.execute(
        "INSERT INTO hotline_calls "
        "(ticket, period_no, period_key, source_period_no, street, need, need_label, "
        "found, facility, late, sequence) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            ticket, period["period_no"], period["period_key"], source_period_no,
            street, need, need_label(need), found, facility, late, sequence,
        ),
    )
    row = conn.execute("SELECT * FROM hotline_calls WHERE ticket=?", (ticket,)).fetchone()
    view = ticket_view(row)
    view["replayed"] = False
    view["duplicate"] = False
    if found == 0:
        view["reason"] = "no_verified_access"
        view["message"] = "没有合适公厕，已告知来电者"
    elif found == 1:
        view["reason"] = "matched"
        view["message"] = "已找到合适公厕并登记导航结果"
    else:
        view["reason"] = "recorded"
        view["message"] = "求助单已登记"
    return view


def register_hotline_calls(conn, body, role=None):
    _, raw = _pick(body, ("calls", "tickets", "records", "items", "entries"))
    if raw is None:
        return register_hotline_call(conn, body, role)
    if not isinstance(raw, list) or not raw:
        fail("calls requires a non-empty list of hotline tickets", 400, "invalid_input")

    calls = []
    inserted = 0
    duplicates = 0
    container_keys = ("calls", "tickets", "records", "items", "entries")
    defaults = {key: value for key, value in body.items() if key not in container_keys}
    for item in raw:
        if not isinstance(item, dict):
            fail("each hotline call must be an object", 400, "invalid_input")
        result = register_hotline_call(conn, {**defaults, **item}, role)
        calls.append(result)
        if result.get("replayed"):
            duplicates += 1
        else:
            inserted += 1
    return {
        "received": len(raw),
        "inserted": inserted,
        "duplicates": duplicates,
        "count": len(calls),
        "records": calls,
        "calls": calls,
    }


def hotline_calls(conn, body, role=None):
    period = resolve_period(conn, body)
    limit = _optional_int(body, ("limit", "page_size"), minimum=1, maximum=1000) or 100
    data = rows(
        conn,
        "SELECT ticket, period_no, period_key, source_period_no, street, need, need_label, "
        "found, facility, late, sequence, created_at FROM hotline_calls "
        "WHERE period_no=? ORDER BY sequence LIMIT ?",
        (period["period_no"], limit),
    )
    return {
        "period": period["period_key"],
        "period_no": period["period_no"],
        "records": data,
        "count": len(data),
        "truncated": len(data) == limit,
    }


def hotline_equipment_demand(conn, body, role=None):
    """Complete demand count from the hotline ledger, including unmatched calls."""
    period = resolve_period(conn, body)
    data = rows(
        conn,
        "SELECT need AS equipment, need_label AS label, COUNT(*) AS demand, "
        "SUM(CASE WHEN found=1 THEN 1 ELSE 0 END) AS found, "
        "SUM(CASE WHEN found=0 THEN 1 ELSE 0 END) AS not_found "
        "FROM hotline_calls WHERE period_no=? GROUP BY need "
        "ORDER BY demand DESC, need",
        (period["period_no"],),
    )
    return {
        "period": period["period_key"],
        "period_no": period["period_no"],
        "records": data,
        "count": len(data),
        "total": sum(item["demand"] for item in data),
        "truncated": len(data) == 100,
    }


def _group_columns(group_rows, dimension):
    field = "street" if dimension == "block" else "need"
    aggregated = {}
    for source in group_rows:
        key = source[field]
        group = aggregated.get(key)
        if group is None:
            label = key if dimension == "block" else need_label(key)
            group = {
                "dimension": dimension,
                "name": key,
                "key": key,
                "column": key,
                "label": label,
                "display_name": label,
                "count": 0,
                "first_sequence": source["first_sequence"],
            }
            aggregated[key] = group
        group["count"] += source["count"]
        group["first_sequence"] = min(group["first_sequence"], source["first_sequence"])

    columns = list(aggregated.values())
    # Equal counts retain the order in which the groups first arrived in the period.
    columns.sort(key=lambda item: (-item["count"], item["first_sequence"], item["name"]))
    for ordinal, column in enumerate(columns, 1):
        column["ordinal"] = ordinal
    return columns


def _assessment(dimension, columns, total):
    below = [column["name"] for column in columns if column["count"] < MIN_COLUMN_COUNT]
    cells_ready = bool(columns) and not below
    # A usable split needs at least two columns; a single healthy cell can still
    # be published when a caller explicitly names that grouping.
    eligible = len(columns) >= 2 and cells_ready
    if not columns:
        reason = "empty_period"
    elif below:
        reason = "column_below_minimum"
    elif len(columns) < 2:
        reason = "single_column"
    else:
        reason = "columns_ready"
    return {
        "dimension": dimension,
        "label": DIMENSION_LABELS[dimension],
        "columns": columns,
        "column_count": len(columns),
        "total": total,
        "minimum_column": MIN_COLUMN_COUNT,
        "cells_ready": cells_ready,
        "eligible": eligible,
        "reason": reason,
        "below_minimum": below,
    }


def build_analysis(conn, period):
    group_rows = rows(
        conn,
        "SELECT street, need, COUNT(*) AS count, MIN(sequence) AS first_sequence "
        "FROM hotline_calls WHERE period_no=? GROUP BY street, need",
        (period["period_no"],),
    )
    total = sum(item["count"] for item in group_rows)
    block = _assessment("block", _group_columns(group_rows, "block"), total)
    equipment = _assessment("equipment", _group_columns(group_rows, "equipment"), total)
    return {"total": total, "block": block, "equipment": equipment}


def total_column(total):
    return [{
        "dimension": "total",
        "name": "total",
        "key": "total",
        "column": "total",
        "label": "总数",
        "display_name": "总数",
        "count": total,
        "ordinal": 1,
    }]


def choose_dimension(analysis, requested=None):
    if requested == "total":
        return "total", "requested_total"
    if requested in DIMENSIONS:
        if analysis[requested].get("cells_ready", analysis[requested]["eligible"]):
            return requested, "requested_dimension"
        # An explicit unusable basis is reported by the publisher; preview still
        # exposes the map's automatic fallback together with the requested view.
    candidates = [dim for dim in DIMENSIONS if analysis[dim]["eligible"]]
    if not candidates:
        return "total", "no_separable_dimension"

    def score(dimension):
        columns = analysis[dimension]["columns"]
        counts = [column["count"] for column in columns]
        mean = analysis["total"] / len(counts)
        imbalance = sum((count - mean) ** 2 for count in counts)
        # More usable columns first, then a stronger minimum cell, then balance;
        # the listed business precedence is block/street before equipment.
        return (-len(columns), -min(counts), imbalance, DIMENSIONS.index(dimension))

    chosen = sorted(candidates, key=score)[0]
    return chosen, "map_policy"


def _public_assessment(assessment):
    return {key: value for key, value in assessment.items()}


def briefing_preview(conn, body, role=None):
    period = resolve_period(conn, body)
    analysis = build_analysis(conn, period)
    requested = parse_dimension(body)
    dimension, reason = choose_dimension(analysis, requested)
    columns = (
        analysis[dimension]["columns"]
        if dimension in DIMENSIONS
        else total_column(analysis["total"])
    )
    existing = conn.execute(
        "SELECT issue_code, dimension FROM briefing_issues WHERE period_no=?",
        (period["period_no"],),
    ).fetchone()

    return {
        "period": period["period_key"],
        "period_key": period["period_key"],
        "period_no": period["period_no"],
        "total": analysis["total"],
        "count": analysis["total"],
        "ticket_count": analysis["total"],
        "minimum_column": MIN_COLUMN_COUNT,
        "dimension": dimension,
        "basis": dimension,
        "group_by": dimension,
        "grouping": dimension,
        "caliber": dimension,
        "selected_dimension": dimension,
        "selection_reason": reason,
        "requested_dimension": requested,
        "publishable": analysis["total"] >= MIN_COLUMN_COUNT,
        "can_publish": analysis["total"] >= MIN_COLUMN_COUNT,
        "columns": columns,
        "column_names": [column["name"] for column in columns],
        "column_counts": [column["count"] for column in columns],
        "groups": columns,
        "block": _public_assessment(analysis["block"]),
        "equipment": _public_assessment(analysis["equipment"]),
        "breakdowns": {
            "block": _public_assessment(analysis["block"]),
            "equipment": _public_assessment(analysis["equipment"]),
            "total": {
                "dimension": "total",
                "label": DIMENSION_LABELS["total"],
                "columns": total_column(analysis["total"]),
                "column_count": 1,
                "total": analysis["total"],
                "minimum_column": MIN_COLUMN_COUNT,
                "eligible": analysis["total"] >= MIN_COLUMN_COUNT,
                "reason": "total_only" if analysis["total"] >= MIN_COLUMN_COUNT else "period_too_small",
            },
        },
        "issued": existing is not None,
        "issue": existing["issue_code"] if existing else None,
    }


# The performance wording refers to repeatedly reading the complete current
# issue's column names and counts; this is the same complete preview contract.
briefing_columns = briefing_preview
briefing_draft = briefing_preview
current_briefing = briefing_preview
briefing_summary = briefing_preview


def _issue_identifier(body):
    issue_no = _optional_int(body, ("issue_no", "issue_number", "issue_seq"), minimum=1)
    _, issue_raw = _pick(body, ("issue_code", "issue_id", "issue"))
    issue_code = None
    if isinstance(issue_raw, int):
        if issue_no is None:
            issue_no = issue_raw
    elif issue_raw is not None:
        issue_code = _clean_text(issue_raw, "issue", 96)
    _, code_raw = _pick(body, ("issue_code", "issue_id"))
    if code_raw is not None and isinstance(code_raw, str):
        issue_code = _clean_text(code_raw, "issue_code", 96)
    return issue_no, issue_code


def publish_briefing(conn, body, role=None):
    period = resolve_period(conn, body)
    existing = conn.execute(
        "SELECT * FROM briefing_issues WHERE period_no=?",
        (period["period_no"],),
    ).fetchone()
    requested = parse_dimension(body)

    if existing is not None:
        snapshot = json.loads(existing["snapshot"])
        if requested is not None and requested != existing["dimension"]:
            fail("This period already issued a briefing with another grouping", 409, "briefing_locked")
        persisted_columns = rows(
            conn,
            "SELECT dimension, ordinal, name, label, count FROM briefing_columns "
            "WHERE issue_no=? ORDER BY ordinal",
            (existing["issue_no"],),
        )
        result = dict(snapshot)
        result.update({
            "found": True,
            "published": True,
            "replayed": True,
            "issue_no": existing["issue_no"],
            "issue_code": existing["issue_code"],
            "issue": existing["issue_code"],
            "dimension": existing["dimension"],
            "columns": snapshot.get("columns", persisted_columns),
            "persisted_columns": persisted_columns,
            "published_at": existing["published_at"],
            "message": "该期简报已出刊，返回原期号冻结快照",
        })
        return result

    preview = briefing_preview(conn, body, role)
    total = preview["total"]
    if total < MIN_COLUMN_COUNT:
        fail("本期有效求助单不足五单，先不发简报", 409, "period_too_small")

    if requested in DIMENSIONS and not preview["breakdowns"][requested].get(
        "cells_ready", preview["breakdowns"][requested]["eligible"]
    ):
        fail("所选口径存在不足五单的栏目，不能出刊", 409, "column_below_minimum")

    dimension = requested if requested in ("block", "equipment", "total") else preview["dimension"]
    if dimension in DIMENSIONS:
        columns = preview["breakdowns"][dimension]["columns"]
    else:
        columns = total_column(total)
    reason = "requested_dimension" if requested in ("block", "equipment", "total") else preview["selection_reason"]

    explicit_no, explicit_code = _issue_identifier(body)
    next_no = conn.execute("SELECT COALESCE(MAX(issue_no), 0) + 1 FROM briefing_issues").fetchone()[0]
    issue_no = explicit_no or next_no
    if explicit_no is not None:
        clash = conn.execute("SELECT 1 FROM briefing_issues WHERE issue_no=?", (issue_no,)).fetchone()
        if clash:
            fail("Briefing issue number already exists", 409, "constraint")
    issue_code = explicit_code or f"B-{issue_no:04d}"
    code_clash = conn.execute("SELECT 1 FROM briefing_issues WHERE issue_code=?", (issue_code,)).fetchone()
    if code_clash:
        fail("Briefing issue code already exists", 409, "constraint")

    snapshot = {
        "issue": issue_code,
        "issue_code": issue_code,
        "issue_no": issue_no,
        "period": period["period_key"],
        "period_key": period["period_key"],
        "period_no": period["period_no"],
        "dimension": dimension,
        "basis": dimension,
        "group_by": dimension,
        "total": total,
        "count": total,
        "minimum_column": MIN_COLUMN_COUNT,
        "selection_reason": reason,
        "columns": columns,
    }

    conn.execute(
        "INSERT INTO briefing_issues "
        "(issue_no, issue_code, period_no, dimension, total, minimum_column, "
        "selection_reason, snapshot) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (issue_no, issue_code, period["period_no"], dimension, total,
         MIN_COLUMN_COUNT, reason, json.dumps(snapshot, ensure_ascii=False, sort_keys=True)),
    )
    for column in columns:
        conn.execute(
            "INSERT INTO briefing_columns "
            "(issue_no, ordinal, dimension, name, label, count) VALUES (?, ?, ?, ?, ?, ?)",
            (issue_no, column["ordinal"], dimension, column["name"], column["label"], column["count"]),
        )
    conn.execute(
        "UPDATE briefing_periods SET state='published', issue_no=? WHERE period_no=?",
        (issue_no, period["period_no"]),
    )
    published = conn.execute("SELECT published_at FROM briefing_issues WHERE issue_no=?", (issue_no,)).fetchone()

    return {
        **snapshot,
        "found": True,
        "published": True,
        "replayed": False,
        "published_at": published["published_at"] if published else None,
        "message": "简报已出刊，栏名和单数已按期号冻结",
    }


def publish_block_briefing(conn, body, role=None):
    forced = dict(body or {})
    forced.setdefault("dimension", "block")
    return publish_briefing(conn, forced, role)


def publish_equipment_briefing(conn, body, role=None):
    forced = dict(body or {})
    forced.setdefault("dimension", "equipment")
    return publish_briefing(conn, forced, role)


def briefing_record(conn, body, role=None):
    issue_no, issue_code = _issue_identifier(body)
    supplied_issue = issue_no is not None or issue_code is not None or any(
        key in body and body[key] is not None for key in ISSUE_KEYS
    )
    row = None
    if issue_no is not None:
        row = conn.execute("SELECT * FROM briefing_issues WHERE issue_no=?", (issue_no,)).fetchone()
    if row is None and issue_code is not None:
        row = conn.execute("SELECT * FROM briefing_issues WHERE issue_code=?", (issue_code,)).fetchone()
    if row is None and not supplied_issue:
        period = resolve_period(conn, body, create=False)
        if period is not None:
            row = conn.execute(
                "SELECT * FROM briefing_issues WHERE period_no=?", (period["period_no"],)
            ).fetchone()
    if row is None:
        fail("Unknown briefing issue reference", 404, "missing_record")

    snapshot = json.loads(row["snapshot"])
    columns = rows(
        conn,
        "SELECT dimension, ordinal, name, label, count FROM briefing_columns "
        "WHERE issue_no=? ORDER BY ordinal",
        (row["issue_no"],),
    )
    return {
        **snapshot,
        "issue": row["issue_code"],
        "issue_code": row["issue_code"],
        "issue_no": row["issue_no"],
        "period_no": row["period_no"],
        "dimension": row["dimension"],
        "total": row["total"],
        "columns": snapshot.get("columns", columns),
        "persisted_columns": columns,
        "found": True,
        "published_at": row["published_at"],
    }


issue_record = briefing_record
briefing_get = briefing_record
briefing_issue_record = briefing_record


def briefing_list(conn, body, role=None):
    data = rows(
        conn,
        "SELECT issue_no, issue_code, period_no, dimension, total, "
        "minimum_column, selection_reason, published_at "
        "FROM briefing_issues ORDER BY issue_no",
    )
    return {"records": data, "count": len(data), "truncated": False}


# Descriptive aliases used by callers that name the workflow in Chinese-adjacent
# English vocabulary rather than the canonical briefing verbs.
hotline_call = register_hotline_call
record_hotline_call = register_hotline_call
log_hotline_call = register_hotline_call
hotline_request_record = register_hotline_call
register_hotline_request = register_hotline_call
register_help_call = register_hotline_call
register_help_request = register_hotline_call
hotline_calls_record = hotline_calls
hotline_requests = hotline_calls
hotline_demand = hotline_equipment_demand
equipment_briefing_demand = hotline_equipment_demand
briefing_publish = publish_briefing
issue_briefing = publish_briefing
release_briefing = publish_briefing
publish_street_briefing = publish_block_briefing
publish_block_report = publish_block_briefing
publish_equipment_report = publish_equipment_briefing
def preview_block_briefing(conn, body, role=None):
    forced = dict(body or {})
    forced.setdefault("dimension", "block")
    return briefing_preview(conn, forced, role)


def preview_equipment_briefing(conn, body, role=None):
    forced = dict(body or {})
    forced.setdefault("dimension", "equipment")
    return briefing_preview(conn, forced, role)
