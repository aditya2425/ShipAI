import os
from dotenv import load_dotenv

load_dotenv()

# ── Application ─────────────────────────────────────────────
APP_NAME = os.getenv("APP_NAME", "ShipAI")
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
APP_ENV = os.getenv("APP_ENV", "development")  # development, staging, production
DEBUG = os.getenv("DEBUG", "true").lower() == "true"

# ── API Server ──────────────────────────────────────────────
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))
API_WORKERS = int(os.getenv("API_WORKERS", "1"))
API_RELOAD = os.getenv("API_RELOAD", "true").lower() == "true"

# ── CORS ────────────────────────────────────────────────────
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8501").split(",")

# ── Rate Limiting ───────────────────────────────────────────
RATE_LIMIT_ENABLED = os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true"
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "60"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

# ── LLM Provider Keys ──────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# ── Database ────────────────────────────────────────────────
DATABASE_PATH = os.getenv("DATABASE_PATH", "./data/shipai.db")

# ── Redis ───────────────────────────────────────────────────
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# ── Docker ──────────────────────────────────────────────────
DOCKER_REGISTRY = os.getenv("DOCKER_REGISTRY", "")
DOCKER_IMAGE_NAME = os.getenv("DOCKER_IMAGE_NAME", "shipai")
DOCKER_TAG = os.getenv("DOCKER_TAG", "latest")

# ── Health Check ────────────────────────────────────────────
HEALTH_CHECK_TIMEOUT_SECONDS = int(os.getenv("HEALTH_CHECK_TIMEOUT_SECONDS", "5"))

# ── CI/CD ──────────────────────────────────────────────────
CI_PYTHON_VERSION = os.getenv("CI_PYTHON_VERSION", "3.12")
CI_DOCKER_REGISTRY = os.getenv("CI_DOCKER_REGISTRY", "ghcr.io")
LINT_LINE_LENGTH = int(os.getenv("LINT_LINE_LENGTH", "100"))
LINT_TARGET_VERSION = os.getenv("LINT_TARGET_VERSION", "py312")

# ── Security Scanning ─────────────────────────────────────
SCAN_FAIL_ON_HIGH = os.getenv("SCAN_FAIL_ON_HIGH", "true").lower() == "true"

# ── Deployment ────────────────────────────────────────────
DEPLOY_PROVIDER = os.getenv("DEPLOY_PROVIDER", "aws")  # aws, google, azurerm
DEPLOY_REGION = os.getenv("DEPLOY_REGION", "us-east-1")
DEPLOY_ENVIRONMENT = os.getenv("DEPLOY_ENVIRONMENT", "production")
K8S_NAMESPACE = os.getenv("K8S_NAMESPACE", "default")
K8S_REPLICAS = int(os.getenv("K8S_REPLICAS", "2"))
