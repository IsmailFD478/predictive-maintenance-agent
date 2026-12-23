curl.exe -sS http://127.0.0.1:18002/health
docker ps --format '{{.Names}}  {{.Status}}'
Start-Process http://127.0.0.1:18002/ui
