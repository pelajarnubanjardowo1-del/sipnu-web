import os

port = os.environ.get("PORT", "5000")
bind = f"0.0.0.0:{port}"

# 1 worker, 4 thread: hemat RAM, cocok untuk free tier
workers = 1
threads = 4
worker_class = "gthread"

timeout = 120
graceful_timeout = 30
keepalive = 5
max_requests = 1000
max_requests_jitter = 100
accesslog = "-"
errorlog = "-"
loglevel = "info"
forwarded_allow_ips = "*"