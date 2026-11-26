# Deployment Information — CP6

Agent đã triển khai lên Railway cùng Redis nội bộ trong project `day14-agent-cp6`, môi trường `production`. Mã được tải từ `06-lab-complete/` bằng `railway up 06-lab-complete --path-as-root --service agent --ci`. Railway build trực tiếp từ Dockerfile.

## Public URL và nền tảng

[Agent trên Railway](https://agent-production-62ba14bf.up.railway.app/health) · [Railway deployment](https://railway.com/project/34c73a1a-652c-43a3-b2c1-ab927f9bfc45/service/22594f8f-07fd-4c23-b492-918dc9f9c331?id=850d767e-1a10-4dd6-a2fd-9c50bc40d2c6) · [Cấu hình Railway](06-lab-complete/railway.toml)

## Cấu hình môi trường đã cấp

| Biến | Giá trị hoặc nguồn |
|---|---|
| `PORT` | `8000`, cổng đích của domain Railway. |
| `ENVIRONMENT` | `production` |
| `REDIS_URL` | Tham chiếu nội bộ `${{Redis.REDIS_URL}}`. |
| `AGENT_API_KEY` | Secret ngẫu nhiên lưu trong Variables của service. |
| `LOG_LEVEL` | `INFO` |
| `RATE_LIMIT_PER_MINUTE` | `10` |
| `MONTHLY_BUDGET_USD` | `10` |

## Lệnh xác minh sau deploy

Nạp `AGENT_API_KEY` từ Variables của service vào terminal trước khi chạy lượt gọi đã xác thực. Các lệnh chỉ in mã HTTP.

```bash
BASE=https://agent-production-62ba14bf.up.railway.app
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'
```

| Kiểm tra qua HTTPS | HTTP đã xác nhận |
|---|---:|
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` thiếu API key | 401 |
| `POST /ask` có API key hợp lệ | 200 |

## Ảnh xác minh

- [Trạng thái agent và Redis từ Railway CLI](screenshots/dashboard.png)
- [Trang `/health` của service public](screenshots/running.png)
- [Kết quả bốn request qua HTTPS](screenshots/test.png)
