# 通廁图 · 城市公共卫生间无障碍设施召回值班交接

上游提供公共卫生间开放通告、门宽坡度与设备实测，下游采用带开放及设施复验版号的可用位置导航结果。

未经核验设备、不具通行条件或被突发暂停的地点立即退出召回。在线计算依据为网格近场、别名查询倒数排名融合与多项无障碍设施硬门禁。

## 模块和业务规则

- 街区步行接入点。以局部网格坐标与可通行路径数维护公共地理接入点；封路作为在线硬约束。
- 公共卫生间名录。设施固定所属街区、登记门宽、坡度和空间类别。旧址注销后不能经别名召回。
- 设施可用性实测。检验单记录门净宽、拉杆与呼铃的存在情况，最新可信且未过期的验收才进入硬约束。
- 实际开放与突发暂停。开放窗须为登记设施，关闭通知对重叠窗具有优先效力，不允许迟到发布重新打开。
- 多路召回与设施导航凭证。近场与別名路并召回候选，用街区、开放和实测设施硬约束，再按倒数排名融合；版本改变在线不给出旧路线。

## 使用演示记录走完整班次

1. `search-access`（viewer）提交 `{"request": "req9", "x": 12, "y": 4, "minute": 22, "radius": 10, "min_door": 90, "max_slope": 0.08, "need": "rails", "query": "oak"}`。响应状态 200，核对 `{"reason": "matched"}`。
2. `save-navigation`（operator）提交 `{"request": "req9", "x": 12, "y": 4, "minute": 22, "radius": 10, "min_door": 90, "max_slope": 0.08, "need": "rails", "query": "oak"}`。响应状态 200，核对 `{"request": "req9"}`。
3. `request-record`（viewer）提交 `{"request": "req9"}`。响应状态 200，核对 `{"selected": "WC-3"}`。
4. `close-interval`（operator）提交 `{"closure": "leak", "facility": "WC-3", "begin": 20, "end": 40, "reason": "pipe repair"}`。响应状态 200，核对 `{"closure": "leak"}`。
5. `search-access`（viewer）提交 `{"request": "req9", "x": 12, "y": 4, "minute": 22, "radius": 10, "min_door": 90, "max_slope": 0.08, "need": "rails", "query": "oak"}`。响应状态 200，核对 `{"reason": "no_verified_access"}`。
6. `save-navigation`（operator）提交 `{"request": "repeat", "x": 12, "y": 4, "minute": 22, "radius": 10, "min_door": 90, "max_slope": 0.08, "need": "rails", "query": "oak"}`。响应状态 409，核对 `{"error": "no_verified_access"}`。

## 热线求助与街道简报

热线用通廁图登记导航求助。成功找到公厕和未找到合适公厕的有效求助单都进入 `hotline_calls`；未匹配单仍返回 `reason: "no_verified_access"` 与“没有合适公厕，已告知来电者”，但不按失败丢弃。旧的 `equipment-demand` 仍只统计已保存的导航凭证，因此不能代替热线全量台账。

本期十单的交叉分布为：

| 街区 | 扶手 `rails` | 更换台 `changing` | 合计 |
|---|---:|---:|---:|
| 榆街 `yu` | 2 | 3 | 5 |
| 柳街 `liu` | 3 | 2 | 5 |
| 合计 | 5 | 5 | 10 |

1. 操作员可用 `register-hotline-calls` 一次登记整期（外层 `period` 会作为各单缺省期号）：

```json
{
  "period": "current",
  "calls": [
    {"ticket": "yu-rails-1", "street": "yu", "need": "rails", "found": true},
    {"ticket": "yu-rails-2", "street": "yu", "need": "rails", "found": true},
    {"ticket": "yu-changing-1", "street": "yu", "need": "changing", "found": false},
    {"ticket": "yu-changing-2", "street": "yu", "need": "changing", "found": false},
    {"ticket": "yu-changing-3", "street": "yu", "need": "changing", "found": false},
    {"ticket": "liu-rails-1", "street": "liu", "need": "rails", "found": true},
    {"ticket": "liu-rails-2", "street": "liu", "need": "rails", "found": true},
    {"ticket": "liu-rails-3", "street": "liu", "need": "rails", "found": true},
    {"ticket": "liu-changing-1", "street": "liu", "need": "changing", "found": false},
    {"ticket": "liu-changing-2", "street": "liu", "need": "changing", "found": false}
  ]
}
```

中文入参 `榆街`、`柳街`、`扶手`、`更换台` 会保留街区原文，并把设备归一到既有词表 `rails`、`changing`，同时在 `label` 中返回中文栏名。

2. 出刊前用 `briefing-columns`（或 `briefing-preview`）连续读取整期栏名和单数：

```sh
python3 -m app call briefing-columns --role viewer --body '{"period":"current"}'
```

本期街区和设备两种分栏都满足“每栏至少五单”。通廁图的自动口径在两者均可分时按稳定策略选择街区口径；响应中同时返回 `block` 与 `equipment` 两套完整分组，核对自动结果为 `dimension: "block"`、`columns: [{"name":"yu","count":5},{"name":"liu","count":5}]`；设备视图为 `rails=5`、`changing=5`。性能回归在六万张旧期单下连查四十次，排序后第三十八次（零基索引 `37`）必须小于 4 毫秒。

3. 操作员出刊：

```sh
python3 -m app call publish-briefing --role operator --body '{"period":"current"}'
```

首次出刊返回 `issue: "B-0001"`，冻结当时的 `dimension`、栏名和单数。采购员需要设备口径时提交 `{"period":"current","dimension":"equipment"}`；指定口径若存在少于五单的栏目，返回 409 `column_below_minimum`。整期不足五单时 `publish-briefing` 返回 409 `period_too_small`，不生成期号。

4. 出刊后凭期号查询当时快照：

```sh
python3 -m app call briefing-record --role viewer --body '{"issue":"B-0001"}'
```

快照只含栏名和单数，不含单号。晚到的求助记录在已发布期号上登记时自动归入下一期（响应 `period_no: 2`、`late: 1`、`source_period_no: 1`），已发出的 `B-0001` 仍为十单。原单号重试返回同一条台账并标记 `replayed: true`，不重复计数；对同一期重复调用 `publish-briefing` 返回原期号和原快照，不另发一张。

若街区和设备两种维度都不能形成全部栏目不少于五单的拆分，`briefing-preview` 与 `publish-briefing` 只报 `dimension: "total"` 的整期总数。
