# Mission Answers — Day 14

## Part 1 — Localhost vs Production

### Exercise 1.1 — Anti-pattern trong bản develop

1. `develop/app.py:17–18` ghi mẫu API key và thông tin kết nối DB trực tiếp trong mã. Nếu dùng thông tin thật, người có quyền đọc repo, lịch sử Git hoặc bản build có thể lấy được chúng. Nếu key thật bị lộ, cần thu hồi và cấp lại key.
2. `develop/app.py:33–38` dùng `print()` để ghi câu hỏi, câu trả lời và API key. Cách này có thể đưa dữ liệu nhạy cảm vào log và gây khó khăn khi lọc sự kiện.
3. `develop/app.py:51` bind vào `localhost`. Trong container, tiến trình chỉ nhận được kết nối qua loopback của container. Bản production lấy địa chỉ từ `HOST` tại `production/config.py:17` và truyền vào Uvicorn tại `production/app.py:196`.
4. `develop/app.py:52` cố định cổng `8000`. Nền tảng deploy có thể cấp cổng khác qua biến `PORT`. Bản production đọc biến này tại `production/config.py:18` và dùng giá trị đó tại `production/app.py:197`.
5. `develop/app.py:53` bật `reload=True` cố định. Uvicorn có thể khởi động lại worker khi tệp thay đổi. Bản production điều khiển reload bằng `DEBUG`, mặc định là `false`.
6. `develop/app.py:42–43` thiếu endpoint health check. Hệ thống triển khai thiếu một điểm kiểm tra HTTP riêng để theo dõi ứng dụng.
7. Bản develop tạo `FastAPI` tại `develop/app.py:13` mà thiếu lifecycle hook của ứng dụng để dọn tài nguyên khi dừng.

### Exercise 1.2 — Chạy bản develop

Kiểm tra trên Ubuntu WSL2 với Python 3.14.4, chạy `python app.py` trong `01-localhost-vs-production/develop`.

```console
$ curl -sS -w '\nHTTP %{http_code}\n' -X POST 'http://localhost:8000/ask?question=Hello'
{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
HTTP 200
```

Lệnh JSON trong `CODE_LAB.md` trả `HTTP 422`, với `loc: ["query", "question"]`. Hàm `ask_agent(question: str)` đọc `question` từ query string. `GET /health` trả `HTTP 404`, cho thấy gọi được `/ask` vẫn chỉ xác nhận một endpoint hoạt động.

### Exercise 1.3 — So sánh develop và production

| Tính năng | Develop | Production | Tại sao quan trọng? |
|---|---|---|---|
| Cấu hình | Key mẫu, địa chỉ bind, cổng và reload nằm trong mã | `Settings` đọc `HOST`, `PORT`, `DEBUG` và các key từ biến môi trường | Có thể dùng cùng mã trên nhiều môi trường, cấp cấu hình lúc chạy và giữ secret thật ngoài repo. |
| Health check | Thiếu `/health` và `/ready` | `/health` tại `production/app.py:135`, `/ready` tại dòng 152 và trả `503` nếu agent chưa sẵn sàng | Trình điều phối có thể theo dõi sức khỏe, còn bộ cân bằng tải có thể chờ instance sẵn sàng trước khi gửi request. |
| Logging | `print()` cả dữ liệu request, response và key mẫu | Dùng `logging` và ghi sự kiện request/response với metadata tại `production/app.py:110–122` | Dễ lọc log để chẩn đoán và giảm dữ liệu nhạy cảm xuất hiện trong log. |
| Shutdown | Dựa vào cơ chế dừng mặc định của Uvicorn | Uvicorn xử lý dừng và gọi lifecycle hook tại `production/app.py:39–67` để hạ cờ readiness và chạy bước dọn dẹp | Khi deploy lại, server có thể cho request đang xử lý hoàn tất trong thời gian chờ và ứng dụng có chỗ để đóng tài nguyên. |

Đã chạy bản production trên cùng WSL2 với `HOST=127.0.0.1 PORT=18001 python app.py`. `GET /health` trả `HTTP 200` với `status: ok`, `GET /ready` trả `HTTP 200` với `{"ready":true}`, và `POST /ask` với JSON `{"question":"Hello"}` trả `HTTP 200` cùng câu trả lời mô phỏng. Đã gửi `SIGTERM` để dừng server. Lần chạy này chưa đo việc hoàn tất request đang xử lý khi nhận tín hiệu dừng.

`production/config.py` đọc biến môi trường qua `os.getenv()`. Với `python app.py`, tệp `.env` cần được nạp vào môi trường nếu muốn áp dụng giá trị trong tệp. Phép thử truyền trực tiếp `HOST` và `PORT` để xác nhận hành vi này.

## Part 2 — Docker Containerization

### Exercise 2.1 — Dockerfile cơ bản

1. Base image là `python:3.11`, khai báo bằng `FROM`.
2. Working directory là `/app`, khai báo bằng `WORKDIR`.
3. Dockerfile chép `requirements.txt` và cài thư viện trước khi chép mã nguồn. Khi chỉ sửa mã nguồn, Docker có thể dùng lại lớp đã cài thư viện. Thay đổi `requirements.txt` sẽ làm bước cài thư viện chạy lại.
4. `CMD` cung cấp lệnh mặc định hoặc đối số mặc định cho `ENTRYPOINT`. Đối số sau tên image trong `docker run` thay thế `CMD`. `ENTRYPOINT` đặt chương trình khởi động cố định và có thể được ghi đè bằng `docker run --entrypoint`. Image develop dùng `CMD ["python", "app.py"]`.

### Exercise 2.2 — Build, chạy và gọi container develop

Từ thư mục gốc, build bằng `docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .`. Build context là thư mục gốc vì Dockerfile lấy cả `02-docker/develop/app.py` và `utils/mock_llm.py`.

Kết quả khi chạy container với cổng host `54104` được Docker cấp tự động:

```console
$ curl -i -X POST 'http://127.0.0.1:54104/ask?question=What%20is%20Docker%3F'
HTTP/1.1 200 OK
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

Gửi câu hỏi bằng JSON như lệnh mẫu trong `CODE_LAB.md` trả `422 Unprocessable Entity`, với `loc: ["query", "question"]`. Handler develop đọc câu hỏi từ query string.

### Exercise 2.3 — Multi-stage build

- **Builder** dùng `python:3.11-slim`, cài `gcc` và `libpq-dev`, sau đó dùng `pip install --user` để cài thư viện vào `/root/.local`.
- **Runtime** bắt đầu từ một `python:3.11-slim` mới, chép thư viện đã cài và mã ứng dụng, rồi chạy Uvicorn bằng user `appuser`.
- Image cuối nhỏ hơn nhờ base `slim` và vì lớp chứa compiler cùng các gói phục vụ build chỉ nằm ở builder.

Build production từ thư mục gốc bằng `docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .`. Kết quả `docker images --filter 'reference=my-agent:*'`:

| Image | ID | Disk usage | Content size |
|---|---|---:|---:|
| `my-agent:develop` | `60774d234ba8` | 1.67 GB | 426 MB |
| `my-agent:advanced` | `f63672b2d10e` | 240 MB | 57.4 MB |

Theo số byte từ `docker image inspect`, disk usage giảm **85,62%**: `(1.667.783.961 − 239.815.243) / 1.667.783.961 × 100`.

### Exercise 2.4 — Docker Compose qua Nginx

```mermaid
flowchart LR
    Client[Client] -->|HTTP qua cổng host 80| Nginx[Nginx]
    subgraph Internal[Mạng bridge internal]
        Nginx -->|HTTP agent:8000| Agent[FastAPI agent]
        Agent -.->|Chờ Redis healthy| Redis[Redis cổng 6379]
        Agent -.->|Chờ Qdrant healthy| Qdrant[Qdrant cổng 6333]
    end
    Redis --- RedisData[(redis_data)]
    Qdrant --- QdrantData[(qdrant_data)]
```

Compose khởi động bốn service và cấp DNS nội bộ theo tên service. Nginx nhận request HTTP và chuyển tiếp tới `agent:8000`. Compose chờ Redis và Qdrant healthy trước khi khởi động agent. Hai URL nội bộ được truyền qua `REDIS_URL` và `QDRANT_URL`. Handler `/ask` trong lab gọi mock LLM. Stack mặc định có một container agent, chạy hai worker Uvicorn.

Đã tạo `.env.local` rỗng theo README và chạy `docker compose -p day14-cp2 up -d --build --wait` trong `02-docker/production`. Lần tải đầu gặp HTTP `429` từ Docker Hub. Sau khi tải lại từng image, cả bốn service chạy và `agent`, `redis`, `qdrant` đều báo `healthy` trong `docker compose ps`.

```console
$ curl -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx

{"status":"ok","uptime_seconds":3.7,"version":"2.0.0","timestamp":"2026-11-26T08:27:43.192111"}

$ curl -i -X POST -H 'Content-Type: application/json' -d '{"question":"Explain microservices"}' http://localhost/ask
HTTP/1.1 200 OK
Server: nginx

{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

Các lệnh trên minh họa cú pháp Bash. Lần kiểm tra dùng `curl.exe` từ Windows. Stack thử nghiệm được dừng bằng `docker compose -p day14-cp2 down` sau khi xác nhận kết quả.

Để xem log, chạy `docker compose logs --tail 30 nginx agent` trong `02-docker/production`. Để kiểm tra agent từ bên trong container, chạy `docker compose exec agent python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').status)"`.

## Part 3 — Cloud Deployment (CP6)

Agent Part 6 chạy trên Railway cùng Redis nội bộ. `GET /health` và `GET /ready` đều trả 200. `POST /ask` trả 401 khi thiếu key và 200 khi gửi đúng key. [URL public](https://agent-production-62ba14bf.up.railway.app/health) · [Bằng chứng deploy](DEPLOYMENT.md)

| Cấu hình | Railway | Render |
|---|---|---|
| Đóng gói | `railway.toml` chọn builder `DOCKERFILE` và dùng `06-lab-complete` làm root của service | `render.yaml` chọn `runtime: docker` và khai báo `rootDir: 06-lab-complete` |
| Health | `healthcheckPath = "/health"` | `healthCheckPath: /health` |
| Secret và Redis | Cấp `AGENT_API_KEY` trong Variables của service và tham chiếu `REDIS_URL` từ Redis trong cùng project | Blueprint sinh `AGENT_API_KEY` và nhận `REDIS_URL` từ dịch vụ Redis tương thích đã chọn |

Ở Exercise 3.3, `cloudbuild.yaml` mô tả chuỗi test → build image gắn tag commit → push lên registry → deploy revision Cloud Run. Revision dùng biến môi trường và nhận secret từ Secret Manager. Có thể dùng Artifact Registry cho triển khai mới, rồi xác minh URL và health khi revision sẵn sàng.

## Part 4 — API Security (CP3)

### Exercise 4.1–4.3 — API key, JWT và rate limiting

Đã thử trên hai tiến trình local. Bản develop kiểm tra `X-API-Key`. Bản production cấp JWT `bearer` hạn 60 phút qua `POST /auth/token` cho tài khoản demo `student`. Sau đó dùng token này trong header `Authorization` để gọi `/ask`. Key và token đã được lược khỏi bằng chứng.

Trích kết quả `curl -i` của bản develop:

```http
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

HTTP/1.1 200 OK
content-type: application/json

{"question":"What is Docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

Trích kết quả `curl -i` của bản production:

```http
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

HTTP/1.1 200 OK
content-type: application/json

{"question":"What is Docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}

HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

Vòng lặp nhận `200` ở 10 request đầu và `429` ở request thứ 11. Bản mẫu đặt quota theo role và đếm request của từng user trong cửa sổ 60 giây. Client có thể dùng `Retry-After` để biết thời gian chờ.

### Exercise 4.4 — Cost guard

Handler gọi `check_budget(username)` trước khi gọi mock LLM. Sau khi có kết quả, `record_usage()` ước lượng số token đầu vào và đầu ra, tính chi phí với đơn giá tương ứng rồi cộng dồn theo user và toàn ứng dụng. Khi budget cạn, guard chặn lượt gọi tiếp theo. Rate limit giới hạn tần suất, còn cost guard giới hạn tổng chi phí vì hai request có cùng tần suất vẫn có thể tiêu số token rất khác nhau. Bản mẫu CP3 lưu bộ đếm trong process. Agent CP5 dùng Redis để chia sẻ bộ đếm giữa các worker.

## Part 5 — Scaling & Reliability (CP4)

### Exercise 5.1–5.5 — Health, shutdown, state và cân bằng tải

1. `/health` dùng để theo dõi tiến trình. Khi Redis mất kết nối, nhánh demo báo `status: degraded` nhưng vẫn trả 200. `/ready` trả 503 để nền tảng có thể tạm ngừng gửi traffic đến instance phụ thuộc Redis.
2. Khi nhận SIGTERM, Uvicorn ngừng nhận kết nối mới và chờ request đang xử lý. FastAPI gọi phần dọn tài nguyên của `lifespan` sau khi xử lý xong. Nginx và Redis là tiến trình riêng. Lệnh dừng agent cần đủ thời gian cho in-flight request hoàn tất.
3. Nếu mỗi container giữ lịch sử trong RAM, request sau có thể sang replica khác và mất ngữ cảnh. Với Redis, session ID trỏ tới cùng lịch sử từ mọi replica. RAM fallback của ví dụ chỉ phù hợp khi chạy một process.
4. Nginx nhận lưu lượng trên cổng host 8080, phân phối đến các replica `agent:8000` trên mạng `agent_net`. Agent kết nối Redis qua DNS nội bộ `redis`.
5. Đã chạy Compose với ba replica và cổng host 18080 để tránh trùng với stack CP8. Bài `test_stateless.py` gửi năm request trên cùng session. Kết quả cho thấy cả ba instance phục vụ request và lịch sử vẫn đủ mười tin nhắn (năm cặp hỏi đáp).

```text
Total requests: 5
Instances used: {'instance-c08c44', 'instance-0671da', 'instance-f3ba9f'}
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

Trong phép thử bản production, sau khi dừng Redis, `/health` trả 200 với `status: degraded` và `redis_connected: false`, còn `/ready` trả 503. Bản develop chạy riêng trên Linux trả 200 ở cả hai probe khi sẵn sàng. Hai request `/ask` đều trả 200 sau khi gửi SIGTERM ở mốc 0,5 giây, rồi tiến trình thoát với mã 0.

## Part 6 — Final Project (CP5)

Đã chạy bản đầy đủ của `python check_production_ready.py` trong Linux trên Docker Desktop. Script build image 274 MB, kiểm tra bộ đếm rate limit vẫn còn sau khi restart agent, nhận HTTP 402 khi ngân sách cạn và xác nhận request đang xử lý vẫn trả 200 sau SIGTERM. `docker stop` kết thúc sau 0,9 giây với exit code 0.

```text
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

Agent dùng Redis để chia sẻ quota và ngân sách giữa các worker. Redis giữ trước chi phí tối đa cho mỗi lượt gọi bằng thao tác nguyên tử, rồi hoàn phần chênh lệch sau khi biết số token thực tế. Khi Redis ngắt kết nối, `/health` vẫn trả 200 để xác nhận tiến trình còn sống và `/ready` trả 503 để báo instance tạm thời chưa thể xử lý request.

## AI log

- Yêu cầu “làm cp1 đi” với môi trường Windows dùng WSL2. Codex đối chiếu mã nguồn, soạn bản nháp câu trả lời và chạy hai phiên bản trên Ubuntu WSL2. Kết quả kiểm tra ghi ở Part 1. Người làm bài cần tự chạy lại và ghi phần tự kiểm tra vào mục này trước khi nộp.
- Yêu cầu “làm CP2”. Codex đọc Dockerfile, Compose và cấu hình Nginx, soạn bản nháp câu trả lời và sơ đồ, build hai image, đo dung lượng và kiểm tra HTTP trên máy. Lệnh build chạy từ Ubuntu và dùng Docker Desktop. Lệnh đo dung lượng và kiểm tra Compose chạy bằng Docker CLI Windows vì Ubuntu chưa bật tích hợp Docker trực tiếp. Người làm bài ghi phần tự kiểm tra tại đây trước khi nộp.
- Phần tiếp theo của lab. Codex hỗ trợ ghi lại mã HTTP của bài API gateway, kiểm tra agent Part 6 bằng script chấm và tổng hợp benchmark từ kết quả chạy local. Bản chấm đầy đủ chạy trong Linux vì bài kiểm tra request đang xử lý cần SIGTERM. Kết quả tự kiểm tra của học viên được bổ sung sau khi học viên chạy lại.
- Yêu cầu “check lại code và làm tiếp đi”. Học viên xác nhận đăng nhập Railway. Codex kiểm tra gói dùng thử, triển khai agent Part 6 cùng Redis nội bộ, xác minh bốn mã HTTP qua HTTPS và đối chiếu báo cáo benchmark với JSON, CSV gốc.
