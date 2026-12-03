# Launch PTV Investing Backend (FastAPI :8000) and Frontend (Next.js :3000)
Write-Host "Starting PTV Investing Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd 'E:\Dev\PTV-Investing\backend'; & '.\.venv\Scripts\uvicorn.exe' app.main:app --host 127.0.0.1 --port 8000 --reload"

Write-Host "Starting PTV Investing Frontend on http://localhost:3000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd 'E:\Dev\PTV-Investing\frontend'; npm run dev"

Start-Sleep -Seconds 3
Start-Process "http://localhost:3000"
