#!/bin/bash
# pdf-toolkit 技能自测：merge/split/rotate/extract 四命令纯本地往返。
# 隔离规范：set -euo pipefail + mktemp + 绝对路径 + git 基线。不依赖网络。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
SCRIPT="${REPO_ROOT}/L2-infra/skills/pdf-toolkit/scripts/pdf_ops.py"
TESTDIR=$(mktemp -d /tmp/pdf-toolkit-selftest.XXXXXX) || exit 1
trap 'rm -rf "$TESTDIR"' EXIT
echo "TESTDIR=${TESTDIR}"

[ -f "${REPO_ROOT}/.git/HEAD" ] || { echo "FAIL: 仓库根判定错误" >&2; exit 1; }

# 造两个 PDF（a=2页，b=1页），用空白页
python3 - "$TESTDIR" <<'PY'
import sys
from pypdf import PdfWriter
from pathlib import Path
d = Path(sys.argv[1])
for name, n in (("a.pdf", 2), ("b.pdf", 1)):
    w = PdfWriter()
    for _ in range(n):
        w.add_blank_page(width=200, height=200)
    with open(d / name, "wb") as f:
        w.write(f)
print("fixtures ready")
PY

# 1) merge：2+1=3 页
python3 "$SCRIPT" merge "$TESTDIR/a.pdf" "$TESTDIR/b.pdf" -o "$TESTDIR/merged.pdf"
PAGES=$(python3 -c "from pypdf import PdfReader; print(len(PdfReader('$TESTDIR/merged.pdf').pages))")
[ "$PAGES" = "3" ] || { echo "FAIL: merge 页数=$PAGES ≠3" >&2; exit 1; }
echo "OK: merge → 3 页"

# 2) split：3 页拆成 3 个文件
python3 "$SCRIPT" split "$TESTDIR/merged.pdf" -o "$TESTDIR/split"
N=$(find "$TESTDIR/split" -name '*.pdf' | wc -l | tr -d ' ')
[ "$N" = "3" ] || { echo "FAIL: split 文件数=$N ≠3" >&2; exit 1; }
echo "OK: split → 3 文件"

# 3) rotate 90：第一页 /Rotate 标记变化
python3 "$SCRIPT" rotate "$TESTDIR/a.pdf" -o "$TESTDIR/rot.pdf" --angle 90 --pages 1
ROT=$(python3 -c "from pypdf import PdfReader; print(PdfReader('$TESTDIR/rot.pdf').pages[0].get('/Rotate',0))")
[ "$ROT" = "90" ] || { echo "FAIL: rotate 标记=$ROT ≠90" >&2; exit 1; }
echo "OK: rotate → /Rotate=90"

# 4) extract：从 3 页里抽第 2 页 = 1 页
python3 "$SCRIPT" extract "$TESTDIR/merged.pdf" -o "$TESTDIR/p2.pdf" --pages 2
P2=$(python3 -c "from pypdf import PdfReader; print(len(PdfReader('$TESTDIR/p2.pdf').pages))")
[ "$P2" = "1" ] || { echo "FAIL: extract 页数=$P2 ≠1" >&2; exit 1; }
echo "OK: extract → 1 页"

# 5) 非法页码必须非 0
if python3 "$SCRIPT" extract "$TESTDIR/a.pdf" -o "$TESTDIR/x.pdf" --pages 9 >/dev/null 2>&1; then
  echo "FAIL: 越界页码未拦截" >&2; exit 1
fi
echo "OK: 越界页码退出码非 0"

echo "=== pdf-toolkit 自测通过 ==="
