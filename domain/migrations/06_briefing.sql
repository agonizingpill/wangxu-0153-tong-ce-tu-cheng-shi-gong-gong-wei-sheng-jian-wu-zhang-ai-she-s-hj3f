-- 热线求助单与按期冻结的街道/设备简报。
-- 每张有效求助单只在 hotline_calls 中出现一次；简报发布时把栏名和单数快照进 issues/columns。
CREATE TABLE briefing_periods (
    period_no INTEGER PRIMARY KEY AUTOINCREMENT,
    period_key TEXT NOT NULL UNIQUE,
    state TEXT NOT NULL DEFAULT 'open' CHECK(state IN ('open','published')),
    issue_no INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE hotline_calls (
    ticket TEXT PRIMARY KEY,
    period_no INTEGER NOT NULL REFERENCES briefing_periods(period_no),
    period_key TEXT NOT NULL,
    source_period_no INTEGER REFERENCES briefing_periods(period_no),
    street TEXT NOT NULL,
    need TEXT NOT NULL,
    need_label TEXT NOT NULL,
    found INTEGER CHECK(found IN (0,1)),
    facility TEXT,
    late INTEGER NOT NULL DEFAULT 0 CHECK(late IN (0,1)),
    sequence INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(period_no, sequence)
);

CREATE TABLE briefing_issues (
    issue_no INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_code TEXT NOT NULL UNIQUE,
    period_no INTEGER NOT NULL UNIQUE REFERENCES briefing_periods(period_no),
    dimension TEXT NOT NULL CHECK(dimension IN ('block','equipment','total')),
    total INTEGER NOT NULL CHECK(total >= 0),
    minimum_column INTEGER NOT NULL DEFAULT 5,
    selection_reason TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE briefing_columns (
    issue_no INTEGER NOT NULL REFERENCES briefing_issues(issue_no),
    ordinal INTEGER NOT NULL,
    dimension TEXT NOT NULL CHECK(dimension IN ('block','equipment','total')),
    name TEXT NOT NULL,
    label TEXT NOT NULL,
    count INTEGER NOT NULL CHECK(count >= 0),
    PRIMARY KEY(issue_no, ordinal)
);

-- 本期聚合只扫一个期号；六万张旧期单不会进入本期分组或 4ms 级查询。
CREATE INDEX idx_hotline_calls_period_sequence ON hotline_calls(period_no, sequence);
CREATE INDEX idx_hotline_calls_period_street ON hotline_calls(period_no, street);
CREATE INDEX idx_hotline_calls_period_need ON hotline_calls(period_no, need);
CREATE INDEX idx_briefing_columns_issue ON briefing_columns(issue_no, ordinal);
