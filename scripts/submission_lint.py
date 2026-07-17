"""제출 클린본 금칙어 검사기 — C부문 응모 제출물 전용.

용도: 마스터에서 발췌한 「제출용 클린 파일」에 내부 노트·타 응모안·미실측 라벨·실명이
남아 있지 않은지 기계 검사. 마스터 자체는 검사 대상이 아님(내부 라벨은 마스터의 정상 상태).

실행: python scripts/submission_lint.py <제출용_파일.md> [...]
      위반 시 exit 1·라인 번호와 사유 출력.

실명 등 기밀 패턴은 이 스크립트에 하드코딩하지 않는다(git 커밋 금지 원칙) —
같은 폴더의 `confidential_patterns.local.txt`(줄당 1패턴·.gitignore 대상)에서 로드.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

# (사유, 정규식) — 제출본에 있으면 안 되는 것들
CHECKS: list[tuple[str, re.Pattern[str]]] = [
    ("내부 노트 블록 잔존", re.compile(r"〔내부|제출본 제외|내부 게이트|내부 이력")),
    ("내부 공정 어휘(critic/Codex)", re.compile(r"critic|Codex", re.IGNORECASE)),
    ("타 응모안 교차 언급(B부문/AI-Scan)", re.compile(r"B부문|B 부문|B 단독|B 데모|AI-Scan|ai-scan", re.IGNORECASE)),
    ("미실측 라벨 잔존(📐)", re.compile(r"📐")),
    ("자기 채점 문구(상한/총점 전망/만점 축)", re.compile(r"상한\s*[≈=]?\s*\d|총점 전망|만점 축|점 고정")),
    ("GO/NO-GO 내부 판단", re.compile(r"GO/NO-GO|GO∕NO-GO")),
    ("구 저장소 포인터", re.compile(r"PROJECT_CONTEXT|모 저장소|cac2-c-workspace")),
    ("빈 정량 placeholder", re.compile(r"\[X'?\]|\[Y\]|\[N\](?!G)|\[n\]")),
    ("채워지지 않은 기입 자리", re.compile(r"YYYY-MM-DD")),
]

LOCAL_PATTERNS = Path(__file__).with_name("confidential_patterns.local.txt")


def load_confidential() -> list[tuple[str, re.Pattern[str]]]:
    if not LOCAL_PATTERNS.exists():
        print(f"⚠ 기밀 패턴 파일 없음({LOCAL_PATTERNS.name}) — 실명 검사 스킵. 제출 전 반드시 생성할 것.")
        return []
    pats = []
    for line in LOCAL_PATTERNS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            pats.append((f"기밀 패턴({line[:2]}***)", re.compile(re.escape(line), re.IGNORECASE)))
    return pats


def lint(path: Path, checks: list[tuple[str, re.Pattern[str]]]) -> int:
    violations = 0
    text = path.read_text(encoding="utf-8")
    for lineno, line in enumerate(text.splitlines(), 1):
        for reason, pat in checks:
            if pat.search(line):
                violations += 1
                print(f"  ✗ {path.name}:{lineno} [{reason}] {line.strip()[:80]}")
    return violations


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    checks = CHECKS + load_confidential()
    total = 0
    for arg in sys.argv[1:]:
        p = Path(arg)
        if not p.exists():
            print(f"  ✗ 파일 없음: {arg}")
            total += 1
            continue
        print(f"=== 제출 클린본 검사: {p.name} ===")
        total += lint(p, checks)
    if total:
        print(f"\n❌ 위반 {total}건 — 제출 불가. 클린본에서 위 항목 제거 후 재검사.")
        return 1
    print("\n✅ 위반 0 — 제출 가능 상태.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
