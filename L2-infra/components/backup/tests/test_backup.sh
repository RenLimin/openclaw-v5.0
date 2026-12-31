#!/usr/bin/env bash
# =============================================================================
# backup.sh 组件补测 — 隔离环境验证（不触发真实 openclaw 备份）
#
# 覆盖（纯 shell，无外部依赖）:
#   1. bash -n 语法检查
#   2. cleanup_old 保留策略：SQLite 快照保留 KEEP*2 份、加密组保留 KEEP 份
#   3. encrypted_backup 产物：memory/ 加密生成 .enc 且可用同一密钥解密验证
#
# 隔离: OPENCLAW_BACKUP_ROOT 指向 mktemp 目录，不写真实 ~/Backups
# 注意: 脚本末尾 main "$@" 会触发真实备份 → 测试统一剥离该行再 eval 加载函数
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_SH="$SCRIPT_DIR/../backup.sh"
FAILURES=0

log_ok()   { echo "✅ $*"; }
log_fail() { echo "❌ $*"; FAILURES=$((FAILURES+1)); }

# 剥离 main 调用的函数版脚本（供 eval 加载）
FUNC_ONLY="$(sed '/^main "$@"/d' "$BACKUP_SH")"

# ---------- 1. 语法 ----------
if bash -n "$BACKUP_SH"; then
  log_ok "bash -n 语法通过"
else
  log_fail "bash -n 语法失败"
fi

# ---------- 2. cleanup_old 保留策略 ----------
TEST_ROOT="$(mktemp -d /private/tmp/backup-test.XXXXXX)"
trap 'rm -rf "$TEST_ROOT"' EXIT
SQLITE_DIR="$TEST_ROOT/sqlite"
ENCRYPTED_DIR="$TEST_ROOT/memory-snapshot"
mkdir -p "$SQLITE_DIR" "$ENCRYPTED_DIR"

# 预置 30 个 SQLite 快照目录（模拟历史备份）
for i in $(seq 1 30); do
  mkdir -p "$SQLITE_DIR/snapshot-$i"
done
# 预置 20 组加密备份（memory/skills 配对）
for i in $(seq 1 20); do
  ts="202612$(printf '%02d' $((i%28+1)))-$(printf '%02d%02d%02d' $((i/100)) $((i/10%10)) $((i%10)))"
  touch "$ENCRYPTED_DIR/memory-$ts.tar.gz.enc"
  touch "$ENCRYPTED_DIR/skills-$ts.tar.gz.enc"
done

# 隔离执行 cleanup_old（KEEP 默认 14）
(
  export OPENCLAW_BACKUP_ROOT="$TEST_ROOT"
  eval "$FUNC_ONLY"
  cleanup_old >/dev/null 2>&1
) || true

SNAP_LEFT="$(ls -d "$SQLITE_DIR"/* 2>/dev/null | wc -l | tr -d ' ')"
ENC_LEFT="$(ls "$ENCRYPTED_DIR"/*.enc 2>/dev/null | wc -l | tr -d ' ')"
EXPECT_SNAP=28   # KEEP*2 = 14*2
EXPECT_ENC=28    # 保留 KEEP=14 组 * 2 文件 = 28

if [[ "$SNAP_LEFT" -eq "$EXPECT_SNAP" ]]; then
  log_ok "cleanup_old 保留 SQLite 快照 $SNAP_LEFT 份（期望 $EXPECT_SNAP）"
else
  log_fail "cleanup_old SQLite 保留数 $SNAP_LEFT ≠ 期望 $EXPECT_SNAP"
fi
if [[ "$ENC_LEFT" -eq "$EXPECT_ENC" ]]; then
  log_ok "cleanup_old 保留加密文件 $ENC_LEFT 个（期望 $EXPECT_ENC）"
else
  log_fail "cleanup_old 加密保留数 $ENC_LEFT ≠ 期望 $EXPECT_ENC"
fi

# ---------- 3. encrypted_backup 产物与解密 ----------
ENC_TEST="$TEST_ROOT/enc"
mkdir -p "$ENC_TEST"
(
  export OPENCLAW_BACKUP_ROOT="$TEST_ROOT"
  export BACKUP_KEY="test-key-0123456789abcdef"
  eval "$FUNC_ONLY"  # 先加载函数（脚本顶层会重算 ENCRYPTED_DIR）
  export ENCRYPTED_DIR="$ENC_TEST"  # eval 之后覆盖，函数调用时生效
  # 构造 fake memory/ 目录（覆盖 REPO_ROOT 全局，加密它）
  mkdir -p "$TEST_ROOT/fake-repo/memory/notes"
  echo "secret note" > "$TEST_ROOT/fake-repo/memory/notes/note.md"
  REPO_ROOT="$TEST_ROOT/fake-repo"
  encrypted_backup >/dev/null 2>&1
) || true

ENC_FILE="$(ls "$ENC_TEST"/memory-*.enc 2>/dev/null | head -1 || true)"
if [[ -n "$ENC_FILE" ]]; then
  # 用同一密钥解密验证 tar 内容
  if echo "test-key-0123456789abcdef" | openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 -pass stdin \
      -in "$ENC_FILE" 2>/dev/null | tar tzf - 2>/dev/null | grep -q 'memory/notes/note.md'; then
    log_ok "encrypted_backup 产物可解密且含 memory/notes/note.md"
  else
    log_fail "加密产物解密验证失败"
  fi
else
  log_fail "encrypted_backup 未生成 .enc 产物"
fi

# ---------- 汇总 ----------
echo ""
if [[ "$FAILURES" -eq 0 ]]; then
  echo "✅ backup 补测全部通过"
  exit 0
else
  echo "❌ backup 补测 $FAILURES 项失败"
  exit 1
fi
