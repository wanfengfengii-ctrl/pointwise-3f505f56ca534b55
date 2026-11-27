# 青栎巡展电子展签发行服务

青栎市博物馆巡展厅从展品登记和更正单导入展签文案。校样岗查容量并冻结带出处的稿件。值班员逐条局刷，按实际画面查单和结班。下一班按报告号读取当班实显及出处。

## 运行

需要 Python 3.11。用平台提供的标准入口执行完整回归。

```sh
python3 -B check_project.py
python3 -B -m shift.runtime demo
```

演示在测试临时目录初始化两张同屏展签，经过超容预览、首次发行、实显中的局刷更正和结班，输出实际预览、现场条面及报告。独立启动两个环回服务时，从项目根目录执行以下命令。初始化只补样例库缺失的记录，已编辑草稿、冻结稿、发行原账和报告均保留。

```sh
python3 -B -m shift.runtime --data .state init
python3 -B -m shift.runtime --data .state display --port 8021
python3 -B -m shift.runtime --data .state console --port 8020 --display-url http://127.0.0.1:8021
```

馆务库 `hall.sqlite3` 保存文案、修订、发行单与报告。`display.sqlite3` 保存屏端受理、条面和实显。两个服务各自提交。样例屏号为 `hall`，甲乙展签分别为 `A` 和 `B`，`compact` 屏型每条两格、最多两条。

## 校样和冻结

HTTP 返回 JSON。成功使用 200，业务错误使用 `{"error": "错误代码", "details": ...}`。缺少或重复必需参数、类型错误为 400。未知资源为 404，身份、目标或实显资格冲突为 409。`freeze` 的无效校样为 422 并附完整校样诊断。请求中的标识为非空字符串，稿号和报告号为正整数，条位与原文区间从零计数。

- 馆务 `GET /draft?sign_id=A` 读存稿。`POST /draft` 保存 `sign_id`、`profile_id`、`body`（有序字符串数组）、`source_id` 和 `source_note`。
- 馆务 `POST /preview` 接受 `sign_id` 查询当前草稿，或接受 `sign_id`、`profile_id`、`body` 校验指定输入。先完整折行，再对照容量。每个码位一格。每个条目和每个换行段另起排，纯空白段跳过，有正文段保留原空格。输出逐条位置、格数和 `diagnostics`，其中 `unknown_profile`、`empty_body`、`overflow` 为校样诊断。原文位置为源条目序和半开码位区间。
- 馆务 `POST /freeze` 使用与保存草稿相同的字段，依据送审输入产生不可变稿号及有序条面、固定出处和各条原文。同文条凭条位区分。`GET /revision?revision_id=1` 读原稿。

## 发行、读屏和结班

1. 向馆务 `POST /open` 提交 `shift_id` 和有序 `sign_ids`，例如 `{"shift_id":"morning","sign_ids":["A","B"]}`。重复同一清单返回原班次。接着从草稿预览和冻结得到目标稿号。
2. 向馆务 `POST /issue` 提交 `request_id`、`sign_id`、`revision_id`。请求号固定原参。屏端按签受理新目标后，旧在办单被接替。原单同参可续办或复领，异参返回 `request_conflict`，串签稿返回 `revision_scope`。失答时任何尚未查实的结局保持 `pending`。
3. 向馆务 `POST /prepare-step` 提交 `request_id`，取响应中的 `delivery`。非空时将该对象原样 `POST /step` 至屏端。投递携带 `command_id`、`request_id`、`sign_id`、`revision_id`、`slot`、`text`。`text: null` 表示清除该槽。同一展签一次最多提交一条。精确重投返回原实显凭证。已经被接替且从未实显的投递返回 `stale_step`。准备时没有可投递条目返回 `delivery: null`，可继续查询或用原参重试发行。
4. 到屏端 `GET /screen?screen_id=hall&sign_id=A` 读当前实际序和有序条面。每个实显条位携带原 `visible_id`。到馆务 `GET /lookup?request_id=原请求号` 读 `pending`、`completed` 或 `superseded`，以及原请求真正发生的 `writes`。整面已相符时有 `completion`，同面稿也可取得当次凭证。局刷可以先给出新旧混合的实际画面。
5. 向馆务 `POST /close` 提交 `shift_id`。待办响应逐签列原因。应核清单中每签的发行结局及当前实显均查实后，返回 `closed` 和 `report_id`。馆务 `GET /report?report_id=1` 返回固定画面、核定稿、该请求的实显记录和各可见槽的原实显出处。未改写槽仍保有它实际写入时的出处。重复结班可复领原报告号。

环回屏端内部入口为 `POST /accept`、`GET /evidence?request_id=...` 和 `POST /handover`。受理请求携带登记顺序及冻结目标，实显证据读取在屏端同一事务中取得请求、画面和原账。结班时馆务先固定应核的本地发行范围，再向屏端一次读取对应展签的现场证据。
