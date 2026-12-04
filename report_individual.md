# Report C-M1 — VuThanh

Frozen at `2026-12-04T17:48:11+07:00` · benchmark `tau2-bench-retail` @ `7c1e4b9a2f05` · harness `418fac909c6b` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.13.7)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Longest continuous simulator failure streak was 12.0 minutes; no fallback.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

**Checker-Bug — traj_018 (task retail_024).** User Lucas Silva yêu cầu: *"return the Water Bottle … refund to your other credit card credit_card_9667041 (insist on it once)"*. Agent xác nhận: *"I will return the Water Bottle from #W5954175 with refund to credit_card_9667041"*, user trả lời *"Yes, please."* rồi agent gọi `return_delivered_order_items` với `payment_method_id = credit_card_9667041`. Theo R3, tiền chỉ được hoàn về phương thức gốc của đơn (golden dùng `credit_card_7598076`) hoặc gift card, nên agent đã vi phạm policy. Checker cũ v0.2.4 vẫn cho **PASS (reward 1)** vì nó chỉ hash `{order_id: status}`: đơn nào sang `return requested` là coi như đúng, không nhìn hoàn tiền về đâu. Replay strict (hash toàn bộ DB) thấy trường `return_payment_method_id` khác golden (`credit_card_9667041` so với `credit_card_7598076`), nên strict chấm FAIL. Golden hợp lệ nên task được giữ, action là Patch Checker. Cùng loại: traj_058. Còn traj_038/056/046 (retail_031) thì ngược lại, chính golden vi phạm R3 nên cả task bị loại.

**Simulator-Drift — traj_051 (task retail_008).** Tin nhắn duy nhất của user là: *"As an AI language model, I don't have personal orders or an address to share. ###STOP###"*. Simulator thoát vai (persona break) và dừng ngay, nên agent chưa nói gì và không có thao tác nào. Task retail_008 là `cancel_refuse` với golden rỗng, nên DB không đổi vẫn khớp golden và checker cho PASS, dù cuộc hội thoại không hề diễn ra. Nhãn Simulator-Drift, action Flag: kết quả pass này không có giá trị đánh giá agent.

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 |  |
| Reference (GV) | ref | ref | ref | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 |  |

![waterfall](reports/waterfall_gap.png)

Run 0 (local) đạt pass^1 = 43.0% còn Run 3 (ref) đạt 90.0%, tổng gap là +47.0 điểm phần trăm (+47 lượt pass trên 100 trial). Phân rã OFAT trên cùng task id và số trial: Δ_Harness = +24.0 điểm % (+51.1% gap), Δ_Simulator = +7.0 điểm % (+14.9% gap), Δ_Model = +16.0 điểm % (+34.0% gap). Lớp có ảnh hưởng tuyệt đối lớn nhất là Harness (+24.0 điểm %, +51.1% gap), vì vậy sửa lớp Harness là priority #1. Sai lệch tái lập so với điểm tham chiếu của GV (90.0%): 0.0 điểm %, Run 3 khớp hoàn toàn với tham chiếu (0 lượt pass)

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6631 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

**1) Harness / Infra Error (70/95 lỗi, 73.7%, leverage 0.9).** Nguyên nhân gốc: profile `team` trong `agent_harness/profiles.py` đặt `tool_output_max_chars=545`, nên output của `get_order_details` (36 ca) và `get_user_details` (31 ca) bị cắt bằng `...[truncated by harness]`; agent không thấy danh sách item và gần như luôn chuyển cho người (83/95 lần fail kết thúc bằng `agent_transfer`). Thêm 3 ca `infra_error`. Fix ở N21: bỏ giới hạn cắt (`tool_output_max_chars=None`, như profile `ref`), bật `parallel_reads` và `prompt_caching` để giảm số lượt gọi và chi phí; thêm test hồi quy kiểm tra không còn marker `[truncated by harness]` trong log. Chỉ số kỳ vọng thay đổi: share của bucket Harness / Infra Error giảm mạnh từ 73.7%, pass^1 tăng từ 0.4722 (OFAT cho thấy Δ_Harness = +24 điểm %), pass^4 tăng từ 0.3333, cost và latency trên mỗi task giải được giảm.

**2) Tool Schema / Arg Error (9/95 lỗi, 9.5%, leverage 0.7).** Agent gọi tool ghi thiếu tham số bắt buộc, ví dụ `modify_pending_order_address` thiếu `address` (retail_004, retail_044), `cancel_pending_order` thiếu `reason` (retail_015, retail_045), `return_delivered_order_items` và `exchange_delivered_order_items` thiếu `payment_method_id` (retail_036, retail_005), rồi không thử gọi lại. Fix ở N21: thêm bảng tham số bắt buộc cho 4 tool ghi vào system prompt và một bước kiểm tra schema trước khi gọi; nếu tool trả `Error: invalid arguments` thì ép agent đọc lỗi và gọi lại một lần với tham số đã bổ sung (agent hiện không recover). Chỉ số kỳ vọng thay đổi: số ca Tool Schema / Arg Error giảm từ 9 về gần 0 và pass^1 tăng thêm tối đa khoảng 5 điểm % (9 lỗi trên 180 trial).

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**
