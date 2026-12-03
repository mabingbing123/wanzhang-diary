# 玩账日记 · 常用命令
# Windows 若没有 make，可直接执行下方对应命令

PY := .venv/Scripts/python.exe
ifeq ($(OS),Windows_NT)
	PY := .venv/Scripts/python.exe
else
	PY := .venv/bin/python
endif

.PHONY: help install dev test lint fmt check run docker-build docker-up

help:
	@echo "install      创建虚拟环境并安装依赖（含 dev）"
	@echo "test         跑测试"
	@echo "lint         静态检查"
	@echo "fmt          自动格式化"
	@echo "check        lint + test"
	@echo "run          本地启动（127.0.0.1:8000）"
	@echo "docker-build 构建镜像"
	@echo "docker-up    容器启动"

install:
	python -m venv .venv
	$(PY) -m pip install -U pip
	$(PY) -m pip install -e ".[dev]"

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

fmt:
	$(PY) -m ruff check --fix .
	$(PY) -m ruff format .

check: lint test

run:
	$(PY) -m app.main

docker-build:
	docker compose build

docker-up:
	docker compose up -d
