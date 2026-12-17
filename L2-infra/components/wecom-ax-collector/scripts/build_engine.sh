#!/bin/sh
# build_engine.sh — 构建（必要时增量）并运行企业微信「只读」AX 引擎。
#
# 引擎本体是单文件 Swift 源码 engine/wecom_ax_engine.swift；其编译产物
# engine/wecom_ax_engine（无扩展名）被 .gitignore 忽略、不入库。因此本脚本
# 作为 capability-registry entry 的稳定可调用入口：源码在库、产物按需本地构建，
# 避免 registry 校验把不入库的二进制误判为「孤儿路径」。
#
# 用法: sh scripts/build_engine.sh <engine 子命令与参数...>
#   例: sh scripts/build_engine.sh images --only-message --out /tmp/wecom_imgs
#
# 红线（owner 2026-11-24）：引擎仅做只读 Accessibility 采集，
# 不注入、不合成点击/键盘、不写客户端；本脚本只负责编译与透传，不改变该边界。
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SRC="$DIR/engine/wecom_ax_engine.swift"
BIN="$DIR/engine/wecom_ax_engine"

# 增量构建：产物缺失、不可执行或源码更新时才重新编译。
if [ ! -x "$BIN" ] || [ "$SRC" -nt "$BIN" ]; then
  swiftc "$SRC" -o "$BIN"
fi

exec "$BIN" "$@"
