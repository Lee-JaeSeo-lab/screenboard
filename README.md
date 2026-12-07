# 소식 스크린보드

학과·학교 게시판의 새 글을 모아 스크린보드에 슬라이드로 띄운다.

- `collector.py` : 게시판을 읽어 `docs/data/news.json`, 사진, QR을 만든다.
- `docs/index.html` : 화면. `news.json`을 5분마다 다시 읽는다.
- `config.json` : 게시판 목록, 글 개수, 캠퍼스 필터.
- `.github/workflows/collect.yml` : 15분마다 수집기를 돌린다.

## 설치 (GitHub 방식)

1. GitHub에서 새 저장소를 만든다(Public). 이 폴더의 파일을 모두 올린다. `.github` 폴더도 빠지면 안 된다.
2. Settings → Actions → General → Workflow permissions → **Read and write permissions**.
3. Actions 탭 → "소식 수집" → Run workflow. 로그에 게시판마다 읽은 글 목록이 찍힌다.
   - 초록색이면 `docs/data/news.json`이 생긴다.
   - 빨간색이면 로그의 `[실패]` 줄을 본다. 접속 차단이면 아래 "예비 방식"으로 간다.
4. Settings → Pages → Branch `main`, 폴더 `/docs` → Save.
5. 주소가 나온다: `https://<계정>.github.io/<저장소>/`

## 화면에 띄우기

| 화면 | 주소 |
|---|---|
| 학과 소식 (윈도우 미니 PC) | `.../?screen=dept` |
| 학교 소식 (안드로이드 TV) | `.../?screen=school` |

윈도우 미니 PC: 바로가기를 만들어 시작프로그램 폴더(`Win+R` → `shell:startup`)에 넣는다.

```
"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --kiosk "https://<계정>.github.io/<저장소>/?screen=dept" --edge-kiosk-type=fullscreen
```

안드로이드 TV: TV에 있는 브라우저나 전체 화면 브라우저 앱으로 위 주소를 연다. TV 모델에 따라 쓸 수 있는 앱이 달라 현장 확인이 필요하다.

## 학과 화면의 양식

학과 화면은 `학과tv_라운지용_업데이트.pptx`의 세 가지 양식을 따른다. 글마다 자동으로 고른다.

| 양식 | 쓰는 경우 | 구성 |
|---|---|---|
| 사진전 | 학과 소식처럼 사진이 있는 글 | 사진전 머리띠, 제목 라벨 `제목 (월/일)`, 사진 최대 5장 |
| 공지 | 사진이 없는 글, 포스터만 있는 공지 | 남색 제목 상자, 노란 형광 안내(마감일이 있으면 마감일), 오른쪽 본문, QR |
| 경축 | 제목에 수상·선정·합격·우승·입상·표창·당선이 있는 글 | CONGRATS 머리띠, 본문, 사진 |

- 머리띠·배경·스티커 그림은 양식 파일에서 꺼낸 것이다(`docs/assets/`). 저장소를 Public으로 두면 이 그림도 공개된다.
- 글꼴은 PC에 나눔스퀘어·HY헤드라인M이 있으면 그것을 쓰고, 없으면 웹 글꼴(나눔스퀘어)로 대신한다.
- QR은 원래 양식에 없던 것이다. 빼려면 `index.html`의 `.d-note .how img`에 `display:none`을 넣는다.
- 경축으로 볼 낱말은 `index.html`의 `makeDept` 안 `cheer` 줄에서 바꾼다.

학교 화면은 따로 만든 디자인을 쓴다(사진형·포스터형·글형).

## 주소 옵션

- `sec=15` 한 장 표시 시간(초, 기본 12)
- `off=23-7` 23시~7시 화면을 검게
- 좌우 화살표 키(리모컨)로 손으로 넘길 수 있다.

## 설정 (config.json)

- `campus_allow` : 학교 게시판에서 통과시킬 캠퍼스 표시. 기본 `["강릉","ALL"]`. 비우면(`[]`) 전 캠퍼스.
- `screens.*.max_age_days` : 이 날수보다 오래된 글은 빼되, `min_items`보다 적으면 오래된 글로 채운다.
- `boards` : 게시판 추가·삭제. `link_re`는 글 주소 모양이다.

## 예비 방식 (GitHub에서 학교 사이트 접속이 막힐 때)

미니 PC에서 직접 수집한다.

```
pip install -r requirements.txt
python collector.py --debug
schtasks /Create /SC MINUTE /MO 15 /TN ScreenBoard /TR "C:\screenboard\run_collector.bat"
python -m http.server 8080 --directory docs
```

학과 화면은 `http://localhost:8080/?screen=dept`로 연다. TV는 미니 PC가 `docs/data`를 GitHub에 올리게 하거나(git push), 같은 네트워크면 `http://<미니PC 주소>:8080/?screen=school`로 연다.

## 동작 원칙

- 목록은 매번 읽고, 본문은 새 글만 읽는다. 요청 사이 1초를 쉰다.
- 게시판 하나가 실패하면 그 게시판은 직전 결과를 쓴다. 전부 실패하면 파일을 건드리지 않는다.
- 사진은 내려받아 긴 변 1600px로 줄여 저장한다. 글당 최대 4장(학과 소식은 5장).
- 본문을 못 읽은 글은 제목만 띄우고 다음 실행 때 다시 시도한다.

## 아직 확인하지 못한 것 (2026-12-03)

- 수집기는 실제 사이트가 아니라 구조를 흉내 낸 시험 페이지로만 돌려 봤다. 첫 실행 로그를 꼭 본다.
- 본문 위치는 흔한 이름을 먼저 찾고, 없으면 글자가 가장 많은 구역을 고른다. 요약이 이상하면 `collector.py`의 `BODY_SELECTORS`에 실제 이름을 추가한다.
- GitHub 서버에서 두 사이트에 접속되는지, 예약 실행이 오래 방치된 저장소에서 꺼지는지.
- `actions/checkout@v4`, `setup-python@v5`가 최신인지.
- 안드로이드 TV 브라우저에서의 표시.
