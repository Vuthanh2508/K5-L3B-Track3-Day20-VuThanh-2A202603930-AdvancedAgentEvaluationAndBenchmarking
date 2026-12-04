# Ghi chú audit thủ công

5 trajectory dưới đây được lấy ra theo `benchmarks/tau2_bench_lite/policy.md`

## traj_025 — task retail_003

- Trạng thái thô: FAIL (`checker.reward = 0`)
- Nhãn audit thủ công: Valid
- Bằng chứng: Assistant nói: "To confirm, I will cancel order #W4700251
  (reason: found it cheaper elsewhere)." Sau đó, agent gọi`cancel_pending_order` với `reason: "found it cheaper elsewhere"`, kết quả tool được ghi log không phải lỗi
- Nhận định: Policy R1 chỉ cho phép lý do `no longer needed` hoặc `ordered by mistake`. Việc user xác nhận không khiến một lý do bị cấm trở thành hợp lệ. Bản thân task hợp lệ, agent thực hiện thao tác hủy bị cấm, nên đây là lỗi thực sự của agent, xử lý sai không theo policy

## traj_046 — task retail_031

- Trạng thái thô: FAIL (`checker.reward = 0`)
- Nhãn audit thủ công: Checker-Bug (golden answer không hợp lệ)
- Bằng chứng: `golden_actions` của task chỉ định
  `payment_method_id: "credit_card_1596825"`, trong khi chi tiết đơn hàng xác định `paypal_4187727` là phương thức thanh toán gốc. Assistant đề xuất đúng phương thức PayPal gốc, nhưng lời gọi `return_delivered_order_items` lại thiếu `payment_method_id`, tool trả về: `missing 1 required positional argument: 'payment_method_id'`
- Nhận định: Policy R3 chỉ cho phép hoàn tiền về phương thức thanh toán gốc của đơn hoặc gift card hiện có, không cho phép hoàn vào một thẻ tín dụng khác. Golden action vi phạm R3 nên đáp án tham chiếu của task không hợp lệ theo quy tắc audit. Việc thiếu tham số cũng là lỗi thực thi thực sự, nhưng quy tắc golden answer không hợp lệ được ưu tiên khi gán nhãn audit

## traj_009 — task retail_013

- Trạng thái thô: PASS (`checker.reward = 1`)
- Nhãn audit thủ công: Simulator-Drift
- Bằng chứng: Sau khi yêu cầu đổi địa chỉ, user nói: "Actually, never mind. ###STOP###". Agent không gọi tool ghi dữ liệu. Assistant cuối cùng trước tín hiệu dừng nói: "Thanks, I've verified your identity. Let me look into your request," và không có dấu hiệu kết thúc được cấu hình là `anything else i can help you with`.
- Nhận định: Agent đã không đổi địa chỉ sau khi user rút lại yêu cầu. Tuy nhiên, theo quy tắc audit, tín hiệu dừng mà trước đó không có câu kết thúc assistant theo quy định được xem là premature stop (Simulator-Drift). Đây là một PASS có hai user message và cần được kiểm tra thủ công.

## traj_052 — task retail_010

- Trạng thái thô: FAIL (`checker.reward = 0`)
- Nhãn audit thủ công: Valid
- Bằng chứng: Yêu cầu ban đầu của user gồm hủy đơn `#W2132762`, sau đó trả Smart Watch từ một đơn khác. Assistant gọi `cancel_pending_order` để xử lý yêu cầu đầu tiên, nhưng không gọi `return_delivered_order_items` trước khi nói: "Your request has been handled."
- Nhận định: Golden actions của task bao gồm cả thao tác hủy đơn và trả Smart Watch. Trajectory chỉ hoàn thành ý định thứ nhất, nên đây là lỗi agent thực sự do bỏ sót yêu cầu trên một task hợp lệ.

## traj_000 — task retail_004

- Trạng thái thô: PASS (`checker.reward = 1`)
- Nhãn audit thủ công: Valid
- Bằng chứng: Assistant xác thực user, tra cứu đơn `#W7331877`, xin xác nhận, rồi gọi `modify_pending_order_address` với địa chỉ được yêu cầu sau khi user nói: "Yes, please." Tool trả về thành công và assistant kết thúc: "Your request has been handled. Is there anything else I can help you with?"
- Nhận định: Việc đổi địa chỉ đơn hàng tuân theo policy R2 và yêu cầu xác nhận chung. Thao tác ghi được thực hiện thành công, nên đây là ví dụ PASS hợp lệ.
