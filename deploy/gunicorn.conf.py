# Gunicorn settings for the SOULSKI website (used by deploy/systemd/soulski-gunicorn.service).
# Nginx talks to Gunicorn through this socket; nothing is exposed on a public port.
bind = "unix:/run/soulski/gunicorn.sock"
umask = 0o007            # socket readable by the www-data group (Nginx)

# Hostinger KVM 1 = 1 vCPU / 4 GB RAM: 3 workers is plenty. Raise to (2 x CPUs) + 1 on a bigger plan.
workers = 3
timeout = 60
graceful_timeout = 30
max_requests = 1000      # recycle workers now and then to keep memory steady
max_requests_jitter = 100

accesslog = "-"          # logs go to journald: journalctl -u soulski-gunicorn
errorlog = "-"
loglevel = "info"
