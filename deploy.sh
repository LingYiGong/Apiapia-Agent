#!/usr/bin/env bash
# Apiapia-Agent deployment script (expects apiapia.zip in the same directory).
# Usage: bash deploy.sh [prod|test]  (or DEPLOY_MODE=prod|test)
#   prod (default): postgres + backend + cloudflared (frontend hosted on Cloudflare)
#   test:           postgres + backend + frontend
set -euo pipefail

cd "$(dirname "$0")"
DEPLOY_ROOT="$(pwd)"

ARCHIVE="$DEPLOY_ROOT/apiapia.zip"
RELEASE_DIR="$DEPLOY_ROOT/apiapia-release"
STAGING_DIR="$DEPLOY_ROOT/apiapia-release.staging"
BACKUP_DIR="$DEPLOY_ROOT/apiapia-release.old"
DATA_DIR="$DEPLOY_ROOT/data"
APP_CONTAINER="apiapia_backend"
POSTGRES_CONTAINER="apiapia_postgres"
DEFAULT_PROJECT="apiapia-release"

log() { printf '[deploy] %s\n' "$*"; }

DEPLOY_MODE="${DEPLOY_MODE:-}"

for arg in "$@"; do
  case "$arg" in
    prod|production|--prod|--production|-p)
      DEPLOY_MODE="prod"
      ;;
    test|dev|staging|--test|--dev|--staging|-t)
      DEPLOY_MODE="test"
      ;;
    -h|--help|help)
      echo "用法: bash deploy.sh [prod|test]"
      echo ""
      echo "模式选项:"
      echo "  prod, --prod (默认)   正式发布: 前端托管在 Cloudflare，启动 postgres + backend + cloudflared，不启动前端容器"
      echo "  test, --test          测试发布: 启动 postgres + backend + frontend，不启动 cloudflared 隧道"
      echo "  -h, --help            显示帮助信息"
      echo ""
      echo "环境变量:"
      echo "  DEPLOY_MODE=prod|test 通过环境变量指定模式"
      exit 0
      ;;
    *)
      log "ERROR: 未知参数 '$arg'。可用选项: prod | test"
      exit 1
      ;;
  esac
done

if [ -z "$DEPLOY_MODE" ]; then
  if [ -t 0 ]; then
    printf '\n==================================================\n'
    printf ' 请选择部署模式 (Deployment Mode):\n'
    printf '   1) 正式发布 (prod) - 启动 postgres + backend + cloudflared\n'
    printf '      (前端在 Cloudflare 上，不启动前端容器)\n'
    printf '   2) 测试发布 (test) - 启动 postgres + backend + frontend\n'
    printf '      (不启动 Cloudflare 隧道)\n'
    printf '==================================================\n'
    read -r -p "请输入模式 [1: 正式发布 (默认) / 2: 测试发布]: " user_choice || user_choice=""
    case "$user_choice" in
      2|test|dev|staging)
        DEPLOY_MODE="test"
        ;;
      1|prod|production|"")
        DEPLOY_MODE="prod"
        ;;
      *)
        log "未知输入 '$user_choice'，采用默认设置: 正式发布 (prod)"
        DEPLOY_MODE="prod"
        ;;
    esac
  else
    DEPLOY_MODE="prod"
  fi
fi

if [ "$DEPLOY_MODE" = "prod" ]; then
  MODE_LABEL="正式发布 (Production)"
  BUILD_SERVICES=("backend")
  UP_SERVICES=("postgres" "backend" "cloudflared")
  STOP_SERVICES=("frontend")
else
  MODE_LABEL="测试发布 (Test)"
  BUILD_SERVICES=("backend" "frontend")
  UP_SERVICES=("postgres" "backend" "frontend")
  STOP_SERVICES=("cloudflared")
fi

log "部署模式: $MODE_LABEL"
log "需要构建的服务: ${BUILD_SERVICES[*]}"
log "需要启动的服务: ${UP_SERVICES[*]}"

if ! command -v docker >/dev/null 2>&1; then
  log "ERROR: docker not found; install Docker and Docker Compose first"
  exit 1
fi

if [ ! -f "$ARCHIVE" ]; then
  log "ERROR: $ARCHIVE not found in $(pwd)"
  exit 1
fi

# 确保宿主机的持久化数据目录存在
mkdir -p "$DATA_DIR/postgres" "$DATA_DIR/mem0" "$DATA_DIR/media"

PROJECT_NAME="$DEFAULT_PROJECT"
if docker inspect "$APP_CONTAINER" >/dev/null 2>&1; then
  discovered="$(docker inspect -f '{{ index .Config.Labels "com.docker.compose.project" }}' "$APP_CONTAINER" 2>/dev/null || true)"
  case "$discovered" in
    ""|"<no value>") ;;
    *) PROJECT_NAME="$discovered" ;;
  esac
fi
log "compose project: $PROJECT_NAME"

find_legacy_volume() {
  local container="$1"
  local mount_dest="$2"
  local suffix="$3"
  local vol=""

  if docker inspect "$container" >/dev/null 2>&1; then
    vol="$(docker inspect -f "{{range .Mounts}}{{if and (eq .Type \"volume\") (eq .Destination \"$mount_dest\")}}{{.Name}}{{end}}{{end}}" "$container" 2>/dev/null || true)"
  fi

  if [ -z "$vol" ]; then
    for candidate in "${PROJECT_NAME}_${suffix}" "apiapia_${suffix}"; do
      if docker volume inspect "$candidate" >/dev/null 2>&1; then
        vol="$candidate"
        break
      fi
    done
  fi

  if [ -z "$vol" ]; then
    vol="$(docker volume ls -q 2>/dev/null | grep -E "_${suffix}$" | head -n 1 || true)"
  fi

  printf '%s' "$vol"
}

OLD_PG_VOL="$(find_legacy_volume "$POSTGRES_CONTAINER" "/var/lib/postgresql/data" "apiapia_postgres_data")"
OLD_MEM0_VOL="$(find_legacy_volume "$APP_CONTAINER" "/app/data/mem0" "apiapia_mem0_data")"
OLD_MEDIA_VOL="$(find_legacy_volume "$APP_CONTAINER" "/app/data/media" "apiapia_media")"

log "unpacking $ARCHIVE into $STAGING_DIR"
rm -rf "$STAGING_DIR"
mkdir -p "$STAGING_DIR"

set +e
unzip -q "$ARCHIVE" -d "$STAGING_DIR"
UNZIP_RC=$?
set -e
if [ "$UNZIP_RC" -gt 1 ]; then
  log "ERROR: unzip failed with exit code $UNZIP_RC"
  rm -rf "$STAGING_DIR"
  exit 1
fi
if [ "$UNZIP_RC" -eq 1 ]; then
  log "unzip reported warnings; files were extracted anyway, continuing"
fi

if [ -f "$STAGING_DIR/docker-compose.yml" ]; then
  COMPOSE_FILE="$STAGING_DIR/docker-compose.yml"
else
  COMPOSE_FILE="$(find "$STAGING_DIR" -maxdepth 2 -name docker-compose.yml -print -quit)"
fi

if [ -z "$COMPOSE_FILE" ]; then
  log "ERROR: docker-compose.yml not found in the archive"
  rm -rf "$STAGING_DIR"
  exit 1
fi
NEW_DIR="$(dirname "$COMPOSE_FILE")"

# 优先使用本次打包自带的 .env；不存在时再尝试沿用当前运行目录或 .env.example
if [ -f "$NEW_DIR/.env" ]; then
  log "using .env from the archive"
elif [ -f "$RELEASE_DIR/.env" ]; then
  cp "$RELEASE_DIR/.env" "$NEW_DIR/.env"
  log "carried over .env from the current release"
elif [ -f "$NEW_DIR/.env.example" ]; then
  cp "$NEW_DIR/.env.example" "$NEW_DIR/.env"
  log "initialized .env from .env.example"
else
  log "ERROR: .env not found in the archive or the current release"
  rm -rf "$STAGING_DIR"
  exit 1
fi

if [ "$DEPLOY_MODE" = "prod" ]; then
  TUNNEL_VAL="$(grep -E '^[[:space:]]*CLOUDFLARE_TUNNEL_TOKEN=' "$NEW_DIR/.env" | tail -n 1 | cut -d'=' -f2- | tr -d '\r' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//")"
  if [ -z "$TUNNEL_VAL" ]; then
    log "ERROR: prod 模式需要在 .env 中配置非空的 CLOUDFLARE_TUNNEL_TOKEN"
    rm -rf "$STAGING_DIR"
    exit 1
  fi
fi

log "building new images for: ${BUILD_SERVICES[*]} (current stack still serving)"
( cd "$NEW_DIR" && docker compose -p "$PROJECT_NAME" build "${BUILD_SERVICES[@]}" )

if [ "$DEPLOY_MODE" = "prod" ]; then
  log "pulling cloudflared image (if needed)"
  ( cd "$NEW_DIR" && docker compose -p "$PROJECT_NAME" pull cloudflared ) || true
fi

log "stopping old stack"
if [ -d "$RELEASE_DIR" ]; then
  ( cd "$RELEASE_DIR" && docker compose -p "$PROJECT_NAME" down --remove-orphans ) || true
else
  ( cd "$NEW_DIR" && docker compose -p "$PROJECT_NAME" down --remove-orphans ) || true
fi

migrate_volume_to_dir() {
  local vol_name="$1"
  local target_dir="$2"
  local label="$3"

  if [ -n "$vol_name" ] && docker volume inspect "$vol_name" >/dev/null 2>&1; then
    if [ -z "$(ls -A "$target_dir" 2>/dev/null)" ]; then
      log "migrating legacy volume '$vol_name' ($label) -> $target_dir"
      docker run --rm -v "${vol_name}:/from:ro" -v "${target_dir}:/to" pgvector/pgvector:pg17 sh -c 'cp -a /from/. /to/'
      log "migrated $label (legacy docker volume '$vol_name' preserved as backup)"
    else
      log "skipping $label migration: $target_dir is already non-empty"
    fi
  fi
}

migrate_volume_to_dir "$OLD_PG_VOL" "$DATA_DIR/postgres" "postgres"
migrate_volume_to_dir "$OLD_MEM0_VOL" "$DATA_DIR/mem0" "mem0"
migrate_volume_to_dir "$OLD_MEDIA_VOL" "$DATA_DIR/media" "media"

log "swapping release directories"
rm -rf "$BACKUP_DIR"
if [ -d "$RELEASE_DIR" ]; then
  mv "$RELEASE_DIR" "$BACKUP_DIR"
fi
mv "$NEW_DIR" "$RELEASE_DIR"
rm -rf "$STAGING_DIR"

log "starting services: ${UP_SERVICES[*]}"
cd "$RELEASE_DIR"
docker compose -p "$PROJECT_NAME" up -d --no-build --remove-orphans --wait --wait-timeout 180 "${UP_SERVICES[@]}"

# 确保非当前模式所需的服务容器已被清理
docker compose -p "$PROJECT_NAME" rm -f -s "${STOP_SERVICES[@]}" >/dev/null 2>&1 || true

# 启动成功：删除压缩包和上一个版本目录。
rm -f "$ARCHIVE" || log "WARNING: could not remove $ARCHIVE"
rm -rf "$BACKUP_DIR" || log "WARNING: could not remove $BACKUP_DIR"
if [ -e "$ARCHIVE" ]; then log "WARNING: $ARCHIVE still exists"; fi
if [ -e "$BACKUP_DIR" ]; then log "WARNING: $BACKUP_DIR still exists (check permissions)"; fi
log "deploy finished ($MODE_LABEL); previous release removed"
log "data directory persisted at: $DATA_DIR"
if [ "$DEPLOY_MODE" = "prod" ]; then
  log "  - 前端: Cloudflare Pages / Workers (前端容器未启动)"
  log "  - 后端: http://<server-ip>:8000 (apiapia_backend)"
  log "  - 隧道: Cloudflare Tunnel (apiapia_cloudflared) 运行中"
else
  log "  - 前端: http://<server-ip>:3000 (apiapia_frontend)"
  log "  - 后端: http://<server-ip>:8000 (apiapia_backend)"
  log "  - 隧道: 已跳过 (测试模式未启动 cloudflared)"
fi

log "following logs (${UP_SERVICES[*]}); press Ctrl+C to stop watching (the stack keeps running)"
trap 'printf "\n[deploy] log stream closed; the stack is still running\n"; exit 0' INT
docker compose -p "$PROJECT_NAME" logs -f "${UP_SERVICES[@]}" || true
