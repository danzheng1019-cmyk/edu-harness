# Education Harness v1 工具速查

每个 MCP 调用的顶层参数为 `request_id` 与 `arguments`。启动时由操作员绑定学员及所领课时。终端运行 `call t01 工具名 请求ID 'JSON参数'`。原始尝试使用稳定的请求 ID，网络重试沿用同一 ID，修改作答时换新 ID。

| 工具 | arguments |
|---|---|
| get_curriculum、get_lesson、get_demo、get_teacher_profile、get_learning_goal、get_next_task | 空对象 |
| search_knowledge | `query`，可选 `limit` |
| submit_attempt | `task_id`、`dimension`、`raw_response`。第 2 轮附 `attempt_round: 2`、`correction_notes`。新情境用第 3 轮、纠错说明与 `is_transfer_check: true` |
| review_ppt | `proposed_changes` 数组，每项为页码、目标类别、修改前、修改后 |
| start_assessment | 空对象。给出合成题目和会话 ID |
| submit_assessment | `session_id`、`answers`（题号到原始作答）。考试中仅开放此操作 |
| submit_artifact | `artifact_type`、`file_path_or_ref`、`privacy_scrubbed`。问答记录附 `contains_raw_qa`，仅存本期内部用途的索引 |
| get_review_status、get_certificate | 空对象。返回复核状态及内部证书资格建议，无发证操作 |

反馈随作答保存，客户端无需再次写入。迁移练习中的规则标签属于软件演示。教研人员可由本机操作员登记设备安全、完整课时录像和最终签审。该入口仅在可信终端工作，Agent 工具侧没有人工签审权限。实地验收应以真实材料、设备记录、录像及教研结论为准。
