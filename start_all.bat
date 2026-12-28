@echo off
chcp 65001 >nul
title Mini-IPFS P2P Network Starter
echo ============================================================
echo Запуск Mini-IPFS P2P сети (In-Memory режим, без БД)
echo ============================================================
echo.

cd /d C:\Projects\vuz\python_vuz\mini-ipfs
set PYTHON_EXE=.\.venv\Scripts\python.exe

echo [1/3] Запуск Ноды 1 (Seed) на порту 8001...
start "IPFS Node 1 (Port 8001)" cmd /k "set PYTHONPATH=node && set IPFS_SELF_URL=http://127.0.0.1:8001 && %PYTHON_EXE% -m uvicorn ipfs_node.main_inmem:app --host 127.0.0.1 --port 8001"
timeout /t 2 >nul

echo [2/3] Запуск Ноды 2 (Peer) на порту 8002...
start "IPFS Node 2 (Port 8002)" cmd /k "set PYTHONPATH=node && set IPFS_SELF_URL=http://127.0.0.1:8002 && set IPFS_PEER=http://127.0.0.1:8001 && %PYTHON_EXE% -m uvicorn ipfs_node.main_inmem:app --host 127.0.0.1 --port 8002"
timeout /t 2 >nul

echo [3/3] Запуск Uploader (Client) на порту 8000...
start "IPFS Uploader (Port 8000)" cmd /k "set PYTHONPATH=uploader && set IPFS_NODE_URL=http://127.0.0.1:8001 && %PYTHON_EXE% -m uvicorn uploader.main:app --host 127.0.0.1 --port 8000"

echo.
echo ============================================================
echo Все сервисы запущены!
echo - Node 1: http://127.0.0.1:8001/docs
echo - Node 2: http://127.0.0.1:8002/docs
echo - Uploader: http://127.0.0.1:8000/docs
echo ============================================================
echo.
echo Открываю Uploader в браузере через 3 секунды...
timeout /t 3 >nul
start http://127.0.0.1:8000/docs

echo.
echo Нажми любую клавишу, чтобы закрыть это окно-лаунчер.
echo (Окна с нодами и uploader продолжат работать).
pause >nul