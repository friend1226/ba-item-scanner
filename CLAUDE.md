# BA Item Scanner — CLAUDE.md

## 프로젝트 개요

블루 아카이브 인벤토리/학생 강화 재료를 관리하는 두 가지 도구.

| 도구 | 실행 방법 | 설명 |
|------|-----------|------|
| **스캐너** | `python main.py` | 게임 화면 OCR → 아이템 수량 SQLite 저장 |
| **데이터 에디터** | `python -m tools.data_editor` | students_materials.json / names.json 편집 GUI |

> Windows 전용 (windows-capture 의존성).

---

## 주요 명령

```bash
# 스캐너
python main.py                     # 인터랙티브 모드 (핫키로 제어)
python main.py --pages 5           # 5페이지 스캔
python main.py --show              # DB 내용 출력 후 종료
python main.py --export csv        # CSV 내보내기 (csv / excel / both)
python main.py --debug             # debug/ 폴더에 캡처 이미지 저장
python main.py --once              # 현재 화면 1장만 테스트 (DB 저장 없음)
python main.py --no-gpu            # CPU 강제 사용

# 데이터 에디터
python -m tools.data_editor

# 의존성 설치
pip install -r requirements.txt
```

**스캐너 핫키 (대기 모드):**
- `\` — 인벤토리 N페이지 스캔
- `/` — 현재 화면 1장 테스트
- `p` — 학생 정보 스캔
- `Backspace` — 종료

---

## 디렉터리 구조

```
ba-item-scanner/
├── main.py                       # 스캐너 CLI 진입점
├── data/
│   ├── names.json                # 아이템/장비 이름·ID 목록
│   ├── students_materials.json   # 학생별 강화 재료 (194명, PathName=PK)
│   ├── students.json             # 학생 기본 정보
│   ├── student_skill_ex.json     # EX 스킬 패턴
│   ├── student_skill.json        # 스킬 패턴
│   └── icon_cache.npz            # 아이콘 캐시 (자동생성)
├── scanner/
│   ├── config.py                 # OCR 임계값, 화면 좌표, 상수
│   ├── capture.py                # 화면 캡처 (WindowsCapture)
│   ├── ocr.py                    # EasyOCR 인식 로직
│   ├── matcher.py                # 퍼지 매칭 + 아이콘 템플릿 매칭
│   ├── db.py                     # SQLite CRUD (items.db)
│   ├── export.py                 # CSV/Excel 내보내기
│   └── student.py                # 학생 이름·신비해방 별 스캔
├── tools/data_editor/
│   ├── rules.py                  # 모든 고정 상수·매핑 테이블
│   ├── loader.py                 # JSON 로드/저장 유틸
│   ├── builder.py                # 최소 입력 → students_materials.json 변환
│   ├── app.py                    # tkinter App (Notebook 2탭)
│   ├── student_tab.py            # 학생 편집 탭
│   └── item_tab.py               # 아이템 편집 탭
└── temp/
    ├── extract_students.py       # students_materials.json 재생성
    └── parse_html_tables.py      # 웹 테이블 파싱용 임시 스크립트
```

---

## 핵심 데이터 규칙

### ID 충돌 주의

`names.json`에서 `아이템`과 `장비` 카테고리가 3xxx/4xxx 범위를 공유한다.  
BD/Note 이름 조회 시 **반드시** `loader.build_named_id_map()` 사용 → 아이템 카테고리만 반환.  
`build_id_map()`은 장비 포함 전체 맵이므로 BD/Note 조회에 사용하면 안 된다.

### 학원별 ID 체계 (`rules.py`)

```
School → BD base (3x00) → Note base = BD base + 1000
  Hyakkiyako=3000, RedWinter=3010, Trinity=3020, Gehenna=3030
  Abydos=3040, Millennium=3050, Arius=3060
  Shanhaijing=Tokiwadai=3070, Valkyrie=Sakugawa=SRT=3080

오파츠 ID: base+0=T1, base+1=T2, base+2=T3, base+3=T4 (20세트, ID 100~293)
```

### 재료 목록 내 순서 규칙

일반 스킬/EX 스킬 (내림차순):
1. BD 또는 Note (높은 티어 먼저)
2. 메인 오파츠 (높은 티어 먼저)
3. 서브 오파츠 (높은 티어 먼저)

Gear TierUpMaterials (**예외 — 오름차순**):
1. 전용 특수 아이템 (5xxx ID)
2. 메인 오파츠 T1 (base+0)
3. 메인 오파츠 T2 (base+1)

### students_materials.json 인덱스 규칙

- `SkillExMaterials`: index 0 = L2, index 3 = L5 (총 4개)
- `SkillMaterials`: index 0 = L2, index 8 = L10 (총 9개)
- `Gear`: 194명 중 37명만 보유, TierUpMaterials는 항상 1단계만 존재

### ETC 학원 특수 처리

현재 하츠네 미쿠 1명만 ETC. 오파츠 없이 4개 학원 BD/Note 자유 조합.  
`ETCStudentInputs`를 사용하며 raw 딕셔너리 그대로 pass-through.  
`builder.build_student()` → school이 ETC이면 `build_etc_student()` 자동 분기.

### L10 전술교본

`id=None`, `name="전술교본"` — names.json에 미등록. 특수 케이스로 하드코딩됨.

---

## 알려진 이슈

1. **ETC ID 불일치**: 미쿠 재료 ID 3002가 `build_named_id_map`으로 조회 시 이름 불일치. ETC 특성상 허용된 이슈.
2. **서브 오파츠 미사용**: 194명 중 실제 사용자 없음. 코드는 지원.
3. **icons_full 폴더 없을 경우**: `config.ICONS_DIR`이 없으면 아이콘 매칭 비활성화. `data/icons/`는 collectible용으로 별개.
4. **L10 전술교본**: id=None 특수 케이스, names.json 미등록.

---

## 주요 모듈 API 요약

### `tools/data_editor/loader.py`

```python
load_names() -> list[dict]
load_students() -> list[dict]
build_named_id_map(names) -> dict[int, str]  # 아이템 카테고리만 (BD/Note용)
build_id_map(names) -> dict[int, str]         # 전체 (장비 포함, BD 조회 금지)
find_student_index(students, path_name) -> int  # -1이면 없음
```

### `tools/data_editor/builder.py`

```python
build_student(inp, id_map) -> dict  # NormalStudentInputs 또는 ETCStudentInputs
```

### `scanner/db.py`

```python
class Database:
    upsert(result: OcrResult) -> bool
    upsert_many(results) -> int
    fetch_all() -> list[dict]
```

### `scanner/ocr.py`

```python
init(gpu=None)  # 앱 시작 시 1회 호출 (CUDA 자동 감지)
recognize(buf, debug_prefix, known_category) -> OcrResult | None
```

---

## 추천 Skills / 명령

| 명령 | 용도 |
|------|------|
| `/simplify` | 코드 품질 검토 및 개선 (리팩터링 후 사용) |
| `/security-review` | 외부 입력(OCR 결과, JSON 로드) 보안 점검 |
| `/review` | 변경 내용 코드 리뷰 |

**유용한 MCP 도구:**
- `semantic_search_nodes` — 함수/클래스 검색 (Grep 대신)
- `get_impact_radius` — 규칙 상수 변경 시 영향 범위 파악
- `query_graph pattern="callers_of"` — 함수 사용처 추적

---

## 개발 시 주의사항

- `rules.py` 상수 변경 → 반드시 `builder.py`와 `student_tab.py` 양쪽 영향 확인
- `names.json` ID 추가 시 → 3xxx/4xxx 범위 중복 여부 확인
- `students_materials.json` 직접 편집 금지 → 데이터 에디터 또는 `temp/extract_students.py` 사용
- 신규 학생 추가 시 → ETC 여부 먼저 확인 후 입력 클래스 선택
