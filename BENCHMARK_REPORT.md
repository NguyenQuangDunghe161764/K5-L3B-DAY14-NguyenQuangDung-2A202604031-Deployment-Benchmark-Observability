# Benchmark & Observability Report — Day 14

- **Họ tên:** Nguyễn Quang Dũng
- **Ngày chạy:** 2026-11-26 (GMT+7)
- **Môi trường:** Windows 11, Python 3.12.10 cho benchmark develop, Docker Desktop với Linux Engine cho stack production.

## 1. SLO của agent

| SLI | SLO | Lý do |
|---|---|---|
| p95 latency `/ask` | ≤ 500 ms | Giữ thời gian chờ ở mức chấp nhận được cho phần lớn request. |
| Error rate `/ask` | ≤ 2% | Giới hạn số lượt người dùng phải thử lại. |
| Accuracy trên golden dataset | ≥ 85% trong CI | Chặn thay đổi làm chất lượng xuống dưới ngưỡng. Sau khi sửa KB, chạy thêm gate 100% cho bộ kiểm tra hiện tại. |

## 2. Benchmark hiệu năng

Mỗi phép đo sử dụng 300 request với agent v2 trước khi sửa knowledge base. Kết quả gốc nằm trong [reports](reports/).

### 2.1 Concurrency và latency

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 4.30 | 200.8 | 233.1 | 1708.0 | 1.67% | PASS |
| 10 | 38.58 | 190.3 | 231.7 | 1696.2 | 1.00% | PASS |
| 50 | 107.62 | 206.1 | 353.6 | 1729.6 | 0.33% | PASS |
| 100 | 60.01 | 779.3 | 4004.5 | 4538.9 | 1.33% | FAIL |

RPS tăng đến concurrency 50, rồi giảm ở 100 trong lần đo này. p50 và p95 cùng tăng mạnh, phù hợp với việc request phải chờ lâu hơn khi tải cao. Client và server chạy chung máy, nên phép thử này chưa xác định được hàng đợi nằm ở client, server hay hệ điều hành.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | Avg (ms) | p95 (ms) | p99 (ms) |
|---:|---:|---:|---:|
| 0 | 191.5 | 226.3 | 236.0 |
| 0.03 | 216.5 | 240.6 | 1662.8 |
| 0.1 | 345.8 | 1688.3 | 1731.5 |

Ở mức 3%, p99 tăng từ 236 lên 1662.8 ms trong khi p95 chỉ tăng 14.3 ms. Ở mức 10%, nhóm chậm đủ lớn để đẩy cả p95 lên 1688.3 ms. Các percentile cho thấy độ chậm mà nhóm request ở đuôi phải chịu, điều mà trung bình che bớt.

## 3. Benchmark chất lượng

Các lần eval tắt lỗi upstream ngẫu nhiên (`MOCK_ERROR_RATE=0`) để đánh giá nội dung trả lời. Golden dataset giữ nguyên.

| Chỉ số | Agent v1 | Agent v2 | Agent v2 sau sửa KB |
|---|---:|---:|---:|
| Accuracy | 4.35% (1/23) | 91.30% (21/23) | 100% (23/23) |
| Avg tokens / câu | 57.3 | 108.8 | 113.9 |
| Tổng cost mô phỏng (USD) | 0.000407 | 0.000758 | 0.000793 |
| Cost / câu đúng (USD) | 0.00040695 | 0.00003607 | 0.00003446 |
| Quality gate | FAIL (ngưỡng 80%) | PASS (ngưỡng 80%) | PASS (ngưỡng 100%, 0 regression) |

| ID | Keyword thiếu | Thay đổi trong knowledge base |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm tài liệu về JWT và vòng đời API key. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm tài liệu về chỉ số đầu vào của Kubernetes HPA. |

Retrieval làm tăng số token trung bình và tổng chi phí mô phỏng. Số câu đúng tăng đủ để chi phí trên mỗi câu đúng giảm. p50 tăng từ 172.5 ms ở v1 lên 204.9 ms ở v2 trước sửa. p95 của eval dao động mạnh vì chỉ có 23 mẫu và mock vẫn bật độ chậm ngẫu nhiên, nên dùng kết quả load test để phân tích latency.

**Cổng chất lượng trong CI.** Job PR khởi động v2 với `MOCK_ERROR_RATE=0`, chờ `/health`, rồi chạy `python eval/run_eval.py --url http://127.0.0.1:8000 --min-accuracy 0.85`. Có thể thêm `--baseline reports/eval_v2_fixed.json` để chặn cả hồi quy từng câu. Script thoát mã 1 khi gate không đạt. Đặt job làm status check bắt buộc của nhánh đích để PR chỉ merge khi eval thành công.

## 4. Observability stack

### 4.1 Ảnh từ stack production

- Grafana trong lúc Locust tạo tải, hiển thị 15.5 request/giây, lỗi 18.99%, p95 1.89 giây và 3 instance sẵn sàng. [Dashboard Grafana](screenshots/grafana-dashboard.png)
- Jaeger hiển thị một request chậm và sự kiện `exception` trong một request trả 503. [Trace chậm](screenshots/jaeger-slow-trace.png) · [Trace lỗi](screenshots/jaeger-error-trace.png)
- Prometheus hiển thị hai alert cùng ở trạng thái firing. `promtool test rules` cũng trả `SUCCESS`. [Prometheus Alerts](screenshots/prometheus-alert-firing.png)

### 4.2 Thí nghiệm gây lỗi

Locust tạo tải với 30 user. Thay đổi A và B được áp dụng cùng lúc để quan sát hai alert cùng firing. Thời gian tính từ lúc bắt đầu áp dụng cấu hình Compose đến lần đầu API Prometheus trả trạng thái `firing`. Cả thời gian khởi động, time window của truy vấn và nhịp đánh giá 5 giây đều ảnh hưởng đến phép đo. [Dữ liệu alert và trace](benchmark-results/cp8-evidence.json)

| Thí nghiệm | Thay đổi | Alert firing | Thời gian | Panel quan sát |
|---|---|---|---:|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 87.5 s | Error rate |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 148.0 s | Latency p95 |
| C | Chuyển từ v1/model nhỏ sang v2/`mock-llm-large` | `LLMCostBurnRateHigh` | 152.1 s | Cost burn rate |
| D | `docker pause` một replica | `AgentInstanceDown` | 42.6 s | Instances up |
| E | `AGENT_VERSION=v1` và `mock-llm-small` | Không có trong 126.9 giây quan sát | — | Phiên bản đang chạy, Retrieval hit ratio |

Các rule dùng ngưỡng 5% trong ít nhất 1 phút và 1 giây trong ít nhất 2 phút. Ngưỡng cảnh báo này dành cho bài gây lỗi. SLO mục 1 dùng để đánh giá benchmark.

- C. Prometheus đo tốc độ chi phí mô phỏng 15.78 USD/giờ khi alert firing, vượt ngưỡng 2 USD/giờ. p95 của span LLM khoảng 497 ms. Lượt này đổi cả phiên bản agent lẫn model nên phép đo chi phí chịu ảnh hưởng của cả hai. [Grafana](screenshots/grafana-experiment-c.png) · [Prometheus](screenshots/prometheus-experiment-c.png)
- D. `Instances up` giảm từ 3 còn 2. Locust ghi 25 lỗi HTTP 504 trên `/ask` trong lượt C/D. Nginx tạo các 504 khi upstream không trả lời đúng hạn, nên cần quan sát ở cả tầng proxy để đo lỗi người dùng gặp. `docker pause` giữ mục tiêu trong Docker DNS để Prometheus vẫn thử scrape. [Grafana](screenshots/grafana-experiment-d.png) · [Prometheus](screenshots/prometheus-experiment-d.png) · [CSV lỗi](benchmark-results/experiment_cd_failures.csv)
- E. Prometheus ghi nhận cả 3 replica đang dùng v1 và truy vấn retrieval không có chuỗi dữ liệu. Một kiểm tra chất lượng định kỳ qua golden dataset sẽ phát hiện phiên bản trả lời kém dù các alert hạ tầng ở trạng thái inactive. [Grafana](screenshots/grafana-experiment-e.png) · [Prometheus](screenshots/prometheus-experiment-e.png) · [Số đo C–E](benchmark-results/cp8-extra.json)

### 4.3 Đối chiếu trace với log

**Trace chậm** `c30027e0564d864a93ad8ef788664289` mất 1715.811 ms. Span `chat mock-llm-small` mất 1698.368 ms, chiếm 99.0% tổng thời gian. [Trace chậm](screenshots/jaeger-slow-trace.png)

```json
{"ts":"2026-11-26T10:08:40.698754+00:00","level":"INFO","service":"observable-agent","instance":"8c092bae2448","event":"llm_call","trace_id":"c30027e0564d864a93ad8ef788664289","span_id":"8c40401af421272e","request_id":"3ad75f157e61","model":"mock-llm-small","agent_version":"v2","input_tokens":95,"output_tokens":55,"cost_usd":0.000047,"llm_ms":1697.6}
```

**Trace lỗi** `6473b1483fc625b5615e658ce833cf43` từ một lượt gây lỗi riêng. Request trả HTTP 503 sau 115.416 ms. Span `chat mock-llm-small` mất 89.115 ms và chứa `exception.type=utils.mock_llm.LLMError` cùng thông báo lỗi upstream. [Trace lỗi](screenshots/jaeger-error-trace.png)

```json
{"ts":"2026-11-26T10:35:32.787522+00:00","level":"INFO","service":"observable-agent","instance":"4e9055265d92","event":"llm_error","trace_id":"6473b1483fc625b5615e658ce833cf43","span_id":"632c445731f18394","request_id":"ecd9c84db863","error":"Upstream LLM error: 503 Service Unavailable (mock)"}
```

## 5. Benchmark scaling với Locust headless

Mỗi lần chạy dùng 100 user, tốc độ tăng 10 user/giây và thời lượng 2 phút. Agent v2 chạy `mock-llm-small` với `MOCK_SLOW_RATE=0.03` và `MOCK_ERROR_RATE=0.01`. Nginx nhận traffic và Prometheus đã thấy đủ 1 hoặc 3 replica khỏe trước khi bắt đầu. Bảng lấy dòng `POST /ask` từ CSV của Locust. [1 replica](benchmark-results/scale_1_stats.csv) · [3 replica](benchmark-results/scale_3_stats.csv)

| Replica | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---:|---:|---:|---:|---:|---:|
| 1 | 59.55 | 190 | 320 | 1700 | 66/7117 (0.93%) |
| 3 | 60.21 | 190 | 230 | 1700 | 73/7197 (1.01%) |

Scale từ 1 lên 3 giảm p95 90 ms (28.1%), còn tổng thông lượng `/ask` chỉ tăng khoảng 1.1%. p50 và p99 giữ nguyên. Locust cho mỗi user nghỉ 0,5–2 giây giữa các lần gọi, nên phép đo này cũng chịu giới hạn từ nhịp gửi tải. p99 khoảng 1,7 giây ở cả hai lượt, phù hợp với mock có một nhóm request cộng thêm 1,5 giây. Toàn bộ lỗi ghi ở hai lượt là HTTP 503 từ mock LLM. [Lỗi với 1 replica](benchmark-results/scale_1_failures.csv) · [Lỗi với 3 replica](benchmark-results/scale_3_failures.csv)

## 6. Kết luận

- P95 và p99 phản ánh tác động của request chậm ở các tỷ lệ khác nhau.
- Accuracy và chi phí trên một câu đúng cho thấy giá trị của retrieval rõ hơn tổng chi phí.
- Dùng metric để phát hiện thay đổi trong toàn hệ thống, và dùng trace kết hợp log để xác định công đoạn bị lỗi hoặc chậm.

Khi chạy production, nên bổ sung tỷ lệ thành công đo từ bên ngoài Nginx, kết hợp cảnh báo tốc độ tiêu error budget và eval định kỳ trên bộ câu hỏi đại diện.
