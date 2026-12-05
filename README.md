# 社区电台固定提示与交班节目册

编务登记音效单里的整数短音并冻结固定提示稿。主持台装稿后依次实发，口述席独立装稿后只凭本轮来音报出提示。晚班场记核对两席原执后封册，次日接班人按册号复领。

## 本机运行

使用 Python 3.11 标准库。在项目根目录运行 `python3 -B check_project.py` 执行原回归。独立运行 `python3 -B -m unittest discover -s tests -t .` 也会发现完整测试。`python3 -B demo.py` 在临时目录启动真实环回 HTTP 服务，用 `samples/sounds.json` 发听并封册。演示只向口述席传实际返回的符号，并核对发行停机后的办理及两席停机后的原册复领。

也可用四个独立终端持久运行，下列数据库路径均相对于项目根目录。

```sh
python3 -B -m app workbench --db workbench.sqlite --port 8120
python3 -B -m app studio --db studio.sqlite --port 8121
python3 -B -m app reader --db reader.sqlite --port 8122
python3 -B -m app logbook --db logbook.sqlite --port 8123 --studio-url http://127.0.0.1:8121 --reader-url http://127.0.0.1:8122
```

各服务仅监听 `127.0.0.1`。同一服务重开时继续用原数据库路径。初始化补建缺失的表，保留用户数据。场记只在封册时访问配置的两席地址。

## JSON 接口

业务成功返回 200，失败返回带 `error` 的 JSON 对象。下面的路径相对于各服务地址。若场次号含路径保留字符，请对该路径段进行百分号编码。

| 服务及入口 | 请求 | 成功结果 |
| --- | --- | --- |
| 编务 `POST /sounds` | `name`、`symbols` | `sound_id`、`version_id`、`symbols`、`digest`、`retired` |
| 编务 `POST /previews` | `cues`，按稿序列出含 `cue_id`、`version_id` 的条目 | `preview_id`、附轮次与实际符号的 `cues`、按稿序排列的 `problem_cue_ids` |
| 编务 `POST /editions` | `preview_id` | `edition_id` 与可装载的 `edition` |
| 两席各自 `POST /shows` | `show_id`、完整 `edition` | `show_id`、`edition_id`、`first_round` |
| 主持 `POST /shows/{id}/emit` | `round`、`request_id` | 主持实发首执 |
| 口述 `POST /shows/{id}/hear` | `round`、`request_id`、`symbols` | 口述译读首执 |
| 两席各自 `GET /receipts/{id}` | 路径中的 `receipt_id` | 本席原执 |
| 场记 `POST /books` | `show_id`、`emission_ids`、`reading_ids` | `book_id`、`show_id`、`edition_id`、有序 `rounds` |
| 场记 `GET /books/{id}` | 路径中的 `book_id` | 原封存件 |

原音是非空的有序 JSON 整数数组。布尔值、小数、字符串和空值均不可充当整数。预检用完整串比较，跨版本的相同音值仍算重音。`cues` 中提示号须唯一。发行件的 `format` 为 `fixed-v1`，携带发行号及有序提示。编务可在已有库上用 `app.editions.workbench.open_workbench` 打开连接，调用 `SoundCatalog.revise_sound(sound_id, symbols)` 追加版本，或调用 `SoundCatalog.retire_version(version_id)` 停用具体版本。停用后的版本不能签发新稿，先前所发的原件仍可装载。

两席的首执包括 `seat`、`receipt_id`、`show_id`、`request_id`、`edition_id`、`edition_fingerprint`、`round_count`、`round`、`cue_id` 及 `symbols`。主持首执的 `symbols` 是实发音，口述首执的是实收音。轮次从 1 开始。两席的请求号按本席、本场解释。成功原号及有效参数相同便复领原执，进度保持原值。同场重复装载同一快照时返回原装场信息，已办轮次保持原值。节目册每轮保留 `emission_ref`、`reading_ref` 和相应的完整 `emission`、`reading` 原执。提交时可按任意顺序列引用，封册按原稿轮次排序。

字段或结构非法返回 400，未知版本、预检、场次、首执或册号返回 404。重音或停用版本签发、同场异版装载、错音、跳轮、同号改参、原据缺失或错配返回 409。错音和跳轮拒绝后可重新用正确参数办理。首执写入失败时轮次一并回滚。封册后即使原席端已停机，历史册仍由本地存档提供。
