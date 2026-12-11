#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스크린보드 소식 수집기

게시판 목록을 읽어 새 글을 찾고, 새 글만 열어 요약·사진·QR을 만든 뒤
docs/data/news.json 으로 저장한다. 화면(docs/index.html)이 이 파일을 읽는다.

  python collector.py            # 수집 후 저장
  python collector.py --debug    # 게시판마다 무엇을 읽었는지 출력
  python collector.py --dry-run  # 저장하지 않고 결과만 출력

원칙
- 목록은 매번 읽고, 글 본문은 처음 보는 글만 읽는다(서버 부담 최소).
- 게시판 하나가 실패하면 그 게시판은 직전 결과를 그대로 쓴다.
- 전부 실패하면 news.json 을 건드리지 않는다(화면이 비지 않게).
- 목록 읽기는 글 주소 모양(link_re)만 기준으로 한다. 사이트 디자인이
  바뀌어도 글 주소 형식이 같으면 계속 동작한다.
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import time
from urllib.parse import urljoin, urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

try:
    from PIL import Image, ImageOps
except Exception:  # Pillow 없으면 사진을 원본 그대로 저장
    Image = None
try:
    import segno
except Exception:  # segno 없으면 QR 생략
    segno = None

HERE = os.path.dirname(os.path.abspath(__file__))
PARSER_VERSION = 3  # 본문 정리 규칙을 바꾸면 올린다 → 저장된 글도 다음 실행 때 다시 읽음
KST = dt.timezone(dt.timedelta(hours=9))
DATE_FULL = re.compile(r"(?<!\d)(20\d\d)\s*[.\-/ ]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})(?!\d)")
CAMPUS = ("강릉", "춘천", "원주", "삼척", "도계", "ALL")
CAMPUS_LINE = re.compile(r"^(?:%s)(?:[\s·,/]+(?:%s))*$" % ("|".join(CAMPUS), "|".join(CAMPUS)))
PIN_WORDS = ("공지", "일반공지", "[공지]", "Notice", "NOTICE")
BODY_SELECTORS = [
    ".view-con", ".artclView", ".view_con", ".view-content", ".view_cont",
    ".bbs_view .cont", ".board_view .cont", ".bbs-view .cont", ".board-view .cont",
    ".bbs_cont", ".board_cont", ".editor_view", ".txt_area", "#bbsContent",
]
FACT_KEYS = "일시|일자|기간|변경기간|신청기간|접수기간|모집기간|장소|대상|신청방법|마감|마감일|문의"
FACT_RE = re.compile(
    r"^[\s\-\*·•▶▷■□ㅇ○◦◆◇※\d\.\)\(]{0,6}(?:[가-하]\.\s*)?(%s)\s*[:：]\s*(.{2,90})$"
    % "|".join(k and r"\s?".join(k) for k in FACT_KEYS.split("|"))
)
DEADLINE_WORDS = re.compile(r"마감|까지|기한|신청\s?기간|접수\s?기간|모집\s?기간")
DATE_ANY = re.compile(
    r"(?<![\d.])(?:(20\d\d)\s*(?:[./]|년)\s*)?(\d{1,2})\s*(?:[./]|월)\s*(\d{1,2})\s*(?:일|\.)?(?![\d])"
)
BAD_IMG = re.compile(r"emoticon|/icon|icon_|btn_|blank\.|spacer|logo|sns_", re.I)


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


# ---------------------------------------------------------------- 목록 읽기
def parse_list(html, board):
    """목록 HTML에서 글(id, 제목, 날짜, 주소, 캠퍼스, 대표 사진)을 뽑는다."""
    soup = BeautifulSoup(html, "html.parser")
    link_re = re.compile(board["link_re"])
    by_id = {}
    for a in soup.find_all("a", href=True):
        url = urljoin(board["list_url"], a["href"])
        m = link_re.search(url)
        if not m:
            continue
        pid = m.group(1)
        row = find_row(a, link_re, board["list_url"])
        ent = by_id.setdefault(pid, {"pid": pid, "url": url, "title": "", "row": row})
        t = pick_title(a)
        if len(t) > len(ent["title"]):
            ent["title"] = t
        if row is not None and (ent["row"] is None or len(str(row)) > len(str(ent["row"]))):
            ent["row"] = row

    posts = []
    for ent in by_id.values():
        row, title = ent.pop("row"), ent["title"]
        if not title:
            continue
        strings = [clean(s) for s in row.stripped_strings] if row is not None else []
        date = None
        for s in strings:
            if s == title or title in s:
                continue
            m = DATE_FULL.search(s)
            if m:
                date = to_date(m)
                if date:
                    break
        if date is None:  # 제목 안에만 날짜가 있는 경우
            m = DATE_FULL.search(" ".join(strings))
            date = to_date(m) if m else None
        campus = []
        for s in strings:
            if CAMPUS_LINE.match(s):
                campus = [c for c in re.split(r"[\s·,/]+", s) if c]
                break
        pinned = bool(strings) and strings[0] in PIN_WORDS
        if row is not None and "notice" in " ".join(row.get("class") or []):
            pinned = True
        thumb = None
        if row is not None:
            for img in row.find_all("img", src=True):
                src = urljoin(board["list_url"], img["src"])
                if "thumbnail" in src or "thumb" in src:
                    thumb = src
                    break
        ent.update(date=date, campus=campus, pinned=pinned, thumb=thumb)
        posts.append(ent)
    return posts


META_WORDS = {"작성일", "작성자", "조회", "조회수", "등록일", "수정일", "첨부", "첨부파일", "썸네일",
              "새글", "새 글", "NEW", "New", "new", "공지", "Notice", "NOTICE", "자세히 보기", "자세히보기",
              "상세보기", "더보기", "파일", "이미지"}
DEPT_NAME = re.compile(r"^[가-힣A-Za-z]{2,12}(학과|학부|지원과|교육과|센터|사업단|본부|처|팀|원|실|과|단)$")
TITLE_CLASS = re.compile(r"subject|subj|tit|title", re.I)


def is_meta(s):
    s = s.strip()
    if not s or s in META_WORDS or s in CAMPUS:
        return True
    if re.fullmatch(r"[\d,\.\s]+", s):  # 번호, 조회수
        return True
    if DATE_FULL.fullmatch(s) or re.fullmatch(r"20\d\d[.\-/]\d{1,2}[.\-/]\d{1,2}\.?", s):
        return True
    if DEPT_NAME.match(s) and " " not in s:  # 부서 이름(예: 강릉학생지원과)
        return True
    return False


def pick_title(a):
    """링크 안 글자에서 제목만 고른다.
    링크가 한 줄 전체(번호·캠퍼스·제목·부서·날짜·조회수)를 감싸는 게시판이 있어서,
    군더더기를 건너뛰고 처음 나오는 글 덩어리를 제목으로 쓴다."""
    root = a
    for el in a.find_all(True):
        if TITLE_CLASS.search(" ".join(el.get("class") or [])) and len(el.get_text(strip=True)) >= 4:
            root = el
            break
    strings = [clean(x) for x in root.stripped_strings]
    strings = [x for x in strings if x]
    if not strings:
        return clean(a.get("title") or "")
    runs, cur, skip_next = [], [], False
    for x in strings:
        if skip_next and len(x) <= 20:  # '작성자' 다음의 '관리자' 같은 값
            skip_next = False
            if cur:
                runs.append(cur)
                cur = []
            continue
        skip_next = x in ("작성일", "작성자", "조회", "조회수", "등록일", "수정일")
        if is_meta(x):
            if cur:
                runs.append(cur)
                cur = []
            continue
        cur.append(x)
    if cur:
        runs.append(cur)
    for r in runs:
        t = clean(" ".join(r))
        if len(t) >= 6:
            return t
    return clean(" ".join(runs[0])) if runs else ""


def find_row(a, link_re, base):
    """링크에서 위로 올라가며 '이 글 한 줄'에 해당하는 요소를 찾는다."""
    my = link_re.search(urljoin(base, a["href"])).group(1)
    best, el = None, a
    for _ in range(7):
        el = el.parent
        if el is None or el.name in ("body", "html", "[document]"):
            break
        ids = set()
        for x in el.find_all("a", href=True):
            m = link_re.search(urljoin(base, x["href"]))
            if m:
                ids.add(m.group(1))
        if ids - {my}:  # 다른 글까지 포함하면 너무 올라온 것
            break
        best = el
    return best


def to_date(m):
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except Exception:
        return None


# ---------------------------------------------------------------- 본문 읽기
def parse_detail(html, url, title):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "nav", "header", "footer", "form", "iframe"]):
        t.decompose()
    body = None
    for sel in BODY_SELECTORS:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) + 40 * len(el.find_all("img")) >= 20:
            body = el
            break
    how = "selector"
    if body is None:
        body, how = densest_block(soup), "heuristic"
    if body is None:
        return {"lines": [], "images": [], "how": "none"}
    for br in body.find_all("br"):
        br.replace_with("\n")
    for t in body.find_all(True):
        if t.name in BLOCK_TAGS:
            t.insert_before("\n")
            t.append("\n")
        elif t.name in ("td", "th"):
            t.append(" ")
    raw_lines = body.get_text("").replace("\u200b", "").replace("\ufeff", "").split("\n")
    lines = tidy_lines([clean(x) for x in raw_lines], title, trim_head=(how == "heuristic"))
    host = urlparse(url).netloc
    images = []
    for img in body.find_all("img", src=True):
        src = urljoin(url, img["src"])
        if urlparse(src).netloc != host or BAD_IMG.search(src) or src.lower().endswith((".gif", ".svg")):
            continue
        if src not in images:
            images.append(src)
    return {"lines": lines, "images": images, "how": how}


BLOCK_TAGS = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol", "dl",
              "dt", "dd", "section", "article", "blockquote", "pre", "hr", "caption", "thead", "tbody"}
ATTACH_LINE = re.compile(
    r"^(파일|첨부|첨부파일|다운로드|미리보기|바로보기|내려받기)$"
    r"|\.(hwp|hwpx|pdf|docx?|xlsx?|pptx?|zip|jpe?g|png)\s*(\(\s*[\d.,]+\s*[KMG]?B\s*\))?$"
    r"|^[\d.,]+\s*(KB|MB|GB|kb|mb|Byte|bytes)$", re.I)
HEAD_LABELS = {"등록일", "수정일", "조회수", "조회", "작성일", "작성자", "작성부서", "담당부서", "연락처", "내용"}


def norm(s):
    return re.sub(r"[\W_]+", "", re.sub(r"^\s*\[[^\]]{1,12}\]\s*", "", s or ""))


HEAD_LINE = re.compile(r"^(등록일|수정일|조회수|조회|작성일|작성자|작성부서|담당부서|게시일)\s*[:：]?\s*[\d.\-,:\s]*$")
NOISE_WORDS = {"공지", "공지사항", "게시판", "인쇄", "공유", "목록", "첨부", "첨부파일", "본문", "내용"}
TAIL_WORDS = {"목록", "이전글", "다음글", "이전 글", "다음 글", "이전", "다음"}


def tidy_lines(lines, title, trim_head=False):
    """본문 줄 정리: 왼쪽 메뉴, 제목·등록일·조회수 머리 정보, 첨부파일 줄, 목록·이전글 꼬리를 뺀다."""
    lines = [x for x in lines if len(x) >= 2 and not re.fullmatch(r"[\W_]+", x)]
    t = norm(title)
    cut = False
    if trim_head and t:  # 본문 위치를 추정한 경우: 메뉴 등은 글 제목 줄 앞에 있다
        for i, x in enumerate(lines[:150]):
            if norm(x) == t:
                lines, cut = lines[i + 1:], True
                break
    if "내용" in lines[:150]:  # 학교 사이트: 등록일·조회수 다음 '내용' 다음부터가 본문
        lines, cut = lines[lines.index("내용") + 1:], True
    if trim_head and not cut:  # 그래도 못 찾으면 앞쪽의 짧은 줄(메뉴)을 버린다
        while lines and len(lines[0]) < 20 and not FACT_RE.match(lines[0]):
            lines.pop(0)
    out, skip = [], False
    for i, x in enumerate(lines):
        if i < 40 and x.startswith("내용 "):
            x = x[3:]
        if i < 25 and (HEAD_LINE.match(x) or x in HEAD_LABELS):
            skip = x in HEAD_LABELS  # 이름표만 있는 줄이면 다음 줄(값)도 뺀다
            continue
        if skip:
            skip = False
            if len(x) <= 25:
                continue
        if i < 5 and x in NOISE_WORDS:
            continue
        if x in TAIL_WORDS and out:  # 목록·이전글·다음글이 나오면 본문 끝
            break
        out.append(x)
    if t:
        out = [x for i, x in enumerate(out) if not (i < 3 and norm(x) == t)]
    return [x for x in out if not ATTACH_LINE.search(x)]


def densest_block(soup):
    """본문 위치를 모를 때: 링크가 아닌 글자가 가장 많이 모인 구역을 고른다."""
    best, best_own = None, 0
    for el in soup.find_all(["div", "td", "article", "section"]):
        txt = el.get_text(" ", strip=True)
        if len(txt) < 60:
            continue
        link = sum(len(x.get_text(" ", strip=True)) for x in el.find_all("a"))
        own = len(txt) - link
        if own / len(txt) < 0.6:
            continue
        if own > best_own:
            best, best_own = el, own
    while best is not None:  # 글자의 대부분을 가진 자식이 있으면 그 안으로
        nxt = None
        for ch in best.find_all(["div", "td", "article", "section"], recursive=False):
            if len(ch.get_text(" ", strip=True)) >= 0.85 * len(best.get_text(" ", strip=True)):
                nxt = ch
                break
        if nxt is None:
            break
        best = nxt
    return best


MAX_LINES = 60


def cut_line(x, limit):
    """아주 긴 줄만 띄어쓰기 자리에서 자르고 …를 붙인다."""
    if len(x) <= limit:
        return x
    sp = x.rfind(" ", 0, limit)
    return (x[:sp] if sp > limit * 0.6 else x[:limit]).rstrip() + "…"


def make_summary(lines, limit=170):
    keep = [s for s in lines if not FACT_RE.match(s)]
    text = clean(" ".join(keep))
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for mark in ("다. ", "요. ", ". ", " "):
        i = cut.rfind(mark)
        if i > limit * 0.5:
            return cut[: i + len(mark)].strip() + ("" if mark != " " else "…")
    return cut + "…"


def make_facts(lines, limit=4):
    facts, seen = [], set()
    for s in lines:
        m = FACT_RE.match(s)
        if not m:
            continue
        key = re.sub(r"\s", "", m.group(1))
        if key in seen:
            continue
        seen.add(key)
        facts.append([key, clean(m.group(2))])
        if len(facts) >= limit:
            break
    return facts


DL_END = re.compile(r"마감|까지|기한")
DL_WHAT = re.compile(r"신청|접수|모집|제출|지원서|원서")
DL_PERIOD = re.compile(r"(신청|접수|모집|제출)\s?(기간|일정|기한)")
DL_SKIP = re.compile(r"추가|사후|사전\s?[:：]|만족도|결과\s?발표|합격자|발표일|환불")


def find_deadline(title, lines, post_date):
    """신청·접수 마감일을 찾는다. 확실하지 않으면 None (화면에 틀린 마감일을 띄우지 않기 위해).
    - 제목의 '(~12.11.)'
    - 본문에서 '신청/접수/모집/제출'과 '마감/까지/기한'이 함께 있는 줄, 또는 '신청기간/접수기간' 줄의 마지막 날짜
    - 게시일 이후 90일 안의 날짜만"""
    def dates_in(s):
        out = []
        for m in DATE_ANY.finditer(s):
            mo, d = int(m.group(2)), int(m.group(3))
            if not (1 <= mo <= 12 and 1 <= d <= 31):
                continue
            y = int(m.group(1)) if m.group(1) else post_date.year
            try:
                x = dt.date(y, mo, d)
            except ValueError:
                continue
            if not m.group(1) and x < post_date - dt.timedelta(days=60):
                try:
                    x = dt.date(y + 1, mo, d)
                except ValueError:
                    continue
            out.append(x)
        return out

    def ok(x):
        return post_date <= x <= post_date + dt.timedelta(days=90)

    m = re.search(r"~\s*((?:20\d\d\s*[./]\s*)?\d{1,2}\s*[./]\s*\d{1,2})", title)
    if m:
        ds = [x for x in dates_in(m.group(1)) if ok(x)]
        if ds:
            return ds[-1]
    merged, i = [], 0  # '접수기간:' 다음 줄에 날짜가 오는 경우 두 줄을 붙인다
    while i < len(lines):
        x = lines[i]
        if i + 1 < len(lines) and len(x) <= 25 and DL_WHAT.search(x) and not dates_in(x):
            x = x + " " + lines[i + 1]
            i += 1
        merged.append(x)
        i += 1
    for x in merged:
        if DL_SKIP.search(x):
            continue
        if (DL_END.search(x) and DL_WHAT.search(x)) or DL_PERIOD.search(x):
            ds = [d for d in dates_in(x) if ok(d)]
            if ds:
                return ds[-1]
    return None


# ---------------------------------------------------------------- 사진·QR
def save_image(sess, src, out_dir, stem, referer, seen=None):
    r = sess.get(src, timeout=40, headers={"Referer": referer})
    r.raise_for_status()
    if len(r.content) < 3000:
        return None
    img_dir = os.path.join(out_dir, "img")
    os.makedirs(img_dir, exist_ok=True)
    if Image is not None:
        im = Image.open(io.BytesIO(r.content))
        im = ImageOps.exif_transpose(im)
        if im.width < 300 and im.height < 300:
            return None
        if im.mode in ("RGBA", "P", "LA"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            im = im.convert("RGBA")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        if seen is not None:  # 같은 사진(대표 사진과 본문 사진 등)은 한 번만
            key = hashlib.md5(im.convert("L").resize((16, 16)).tobytes()).hexdigest()
            if key in seen:
                return None
            seen.add(key)
        im.thumbnail((1600, 1600))
        name = stem + ".jpg"
        im.save(os.path.join(img_dir, name), "JPEG", quality=82, optimize=True)
        return {"src": "data/img/" + name, "w": im.width, "h": im.height}
    ext = os.path.splitext(urlparse(src).path)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        ext = ".jpg"
    name = stem + ext
    with open(os.path.join(img_dir, name), "wb") as f:
        f.write(r.content)
    return {"src": "data/img/" + name}


def save_qr(url, out_dir, stem):
    if segno is None:
        return None
    qr_dir = os.path.join(out_dir, "qr")
    os.makedirs(qr_dir, exist_ok=True)
    name = stem + ".svg"
    segno.make(url, error="m").save(os.path.join(qr_dir, name), scale=4, border=2, dark="#14202b", light="#ffffff")
    return "data/qr/" + name


# ---------------------------------------------------------------- 관리자 선택
def read_selected(sess, site_root):
    """관리자가 어느 화면에든 띄우기로 고른 글 ID. 구글 시트 저장소(store.json)를 먼저, 없으면 예전 selection.json."""
    posts = None
    try:
        url = (json.load(open(os.path.join(site_root, "store.json"), encoding="utf-8")).get("url") or "").strip()
        if url:
            r = sess.get(url, timeout=30)
            r.raise_for_status()
            j = r.json()
            if j.get("ok") is not False:
                posts = j.get("posts") or {}
    except FileNotFoundError:
        pass
    except Exception as e:
        log("구글 저장소를 읽지 못함:", e)
    if posts is None:
        try:
            posts = json.load(open(os.path.join(site_root, "selection.json"), encoding="utf-8")).get("posts") or {}
        except FileNotFoundError:
            posts = {}
        except Exception as e:
            log("selection.json 을 읽지 못함:", e)
            posts = {}
    out = set()
    for k, v in posts.items():
        if not isinstance(v, dict):
            continue
        if v.get("screens") or v.get("show"):
            out.add(k)
    return out


# ---------------------------------------------------------------- 실행
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--out", default=os.path.join(HERE, "docs", "data"))
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding="utf-8"))
    news_path = os.path.join(args.out, "news.json")
    prev = {"items": []}
    if os.path.exists(news_path):
        try:
            prev = json.load(open(news_path, encoding="utf-8"))
        except Exception as e:
            log("직전 news.json 을 읽지 못함:", e)
    prev_by_id = {it["id"]: it for it in prev.get("items", [])}

    sess = requests.Session()
    sess.headers["User-Agent"] = cfg["user_agent"]
    gap = float(cfg.get("request_gap_sec", 1.0))
    today = dt.datetime.now(KST).date()
    now_iso = dt.datetime.now(KST).isoformat(timespec="seconds")
    allow = set(cfg.get("campus_allow") or [])

    candidates, errors, ok_boards = [], [], 0
    for b in cfg["boards"]:
        try:
            r = sess.get(b["list_url"], timeout=30)
            r.raise_for_status()
            posts = parse_list(r.content, b)
            if not posts:
                raise RuntimeError("글을 하나도 찾지 못함(주소 형식이 바뀌었을 수 있음)")
            ok_boards += 1
        except Exception as e:
            errors.append({"board": b["key"], "error": str(e)[:200]})
            log("[실패] %s: %s → 직전 결과 사용" % (b["name"], e))
            for it in prev.get("items", []):
                if it.get("board_key") == b["key"]:
                    candidates.append(dict(it, _kept=True))
            time.sleep(gap)
            continue
        dated = [p for p in posts if p["date"]]
        if b["screen"] == "school" and allow:
            dated = [p for p in dated if not p["campus"] or allow & set(p["campus"])]
        dated.sort(key=lambda p: (p["date"], int(p["pid"])), reverse=True)
        if args.debug:
            log("\n[%s] 읽은 글 %d개 (날짜 있음·캠퍼스 통과 %d개)" % (b["name"], len(posts), len(dated)))
            for p in dated[:10]:
                log("  %s  %s  %s%s  %s" % (p["date"], p["pid"], "[고정] " if p["pinned"] else "",
                                            p["title"][:50], " ".join(p["campus"])))
        for p in dated[: int(cfg.get("per_board", 6))]:
            candidates.append({
                "id": "%s-%s" % (b["key"], p["pid"]), "board_key": b["key"], "screen": b["screen"],
                "board": b["name"], "title": p["title"], "date": p["date"].isoformat(),
                "url": p["url"], "campus": p["campus"], "_thumb": p["thumb"], "_max_img": b.get("max_images"),
            })
        time.sleep(gap)

    if ok_boards == 0 and not prev.get("items"):
        log("모든 게시판 읽기 실패, 직전 데이터도 없음 → 저장하지 않음")
        return 1

    # 화면별로 고르기: 최근 글 우선, 부족하면 오래된 글로 채움
    chosen = []
    for screen, rule in cfg["screens"].items():
        pool = [c for c in candidates if c["screen"] == screen]
        pool.sort(key=lambda c: (c["date"], c["id"]), reverse=True)
        limit_day = (today - dt.timedelta(days=int(rule["max_age_days"]))).isoformat()
        fresh = [c for c in pool if c["date"] >= limit_day]
        if len(fresh) >= int(rule["min_items"]):
            pick = fresh
        else:  # 최근 글이 적으면 조금 더 오래된 글로 채우되, 너무 오래된 글은 쓰지 않음
            floor = (today - dt.timedelta(days=int(rule.get("fill_max_age_days", 200)))).isoformat()
            pick = [c for c in pool if c["date"] >= floor][: int(rule["min_items"])]
        chosen += pick[: int(rule["max_items"])]

    # 관리자가 '띄우기'로 고른 글은 목록 첫 쪽에서 밀려나도 일정 기간 남긴다
    site_root_ = os.path.dirname(os.path.abspath(args.out))
    keep_ids = read_selected(sess, site_root_)
    keep_floor = (today - dt.timedelta(days=int(cfg.get("keep_selected_days", 120)))).isoformat()
    have_ids = {c["id"] for c in chosen}
    for pid in sorted(keep_ids - have_ids):
        cand = next((c for c in candidates if c["id"] == pid), None) or prev_by_id.get(pid)
        if cand and cand.get("date", "") >= keep_floor:
            chosen.append(dict(cand))

    # 사진·QR 파일은 저장소에 넣지 않고 Actions 보관함(cache)에 둔다. 보관함이 비면 다시 받는다.
    site_root = os.path.dirname(os.path.abspath(args.out))

    def have(rel):
        return bool(rel) and os.path.exists(os.path.join(site_root, rel))

    # 새 글만 본문 읽기
    items = []
    for c in chosen:
        old = prev_by_id.get(c["id"])
        photos_ok = bool(old) and all(have(im.get("src")) for im in old.get("images", []))
        if c.pop("_kept", False) or (old and old.get("title") == c["title"] and "summary" in old
                                     and old.get("pv") == PARSER_VERSION and photos_ok):
            keep = dict(old)
            if keep.get("qr") and not have(keep["qr"]) and not args.dry_run:
                keep["qr"] = save_qr(keep["url"], args.out, hashlib.md5(keep["id"].encode()).hexdigest()[:10])
            keep.update({k: c[k] for k in ("date", "campus", "board", "screen") if k in c})
            items.append(keep)
            continue
        thumb = c.pop("_thumb", None)
        max_img = c.pop("_max_img", None)
        c["_max_img"] = max_img
        item = dict(c, summary="", facts=[], images=[], qr=None, deadline=None, pv=PARSER_VERSION,
                    first_seen=(old or {}).get("first_seen", now_iso))
        stem = hashlib.md5(c["id"].encode()).hexdigest()[:10]
        srcs = [thumb] if thumb else []
        try:
            r = sess.get(c["url"], timeout=30)
            r.raise_for_status()
            d = parse_detail(r.content, c["url"], c["title"])
            item["summary"] = make_summary(d["lines"])
            item["facts"] = make_facts(d["lines"])
            # 학과 양식의 본문 칸과 관리자 페이지의 글자 고치기에 쓴다.
            # 화면이 넘치는 부분을 줄 단위로 처리하므로 여기서는 넉넉히 둔다(문장 가운데서 자르지 않음).
            item["lines"] = [cut_line(x, 400) for x in d["lines"][:MAX_LINES]]
            dl = find_deadline(c["title"], d["lines"], dt.date.fromisoformat(c["date"]))
            item["deadline"] = dl.isoformat() if dl else None
            srcs = d["images"][: int(c.get("_max_img") or cfg.get("max_images_per_post", 4))] or srcs
            if args.debug:
                log("  [새 글] %s | 본문 %s, %d줄, 사진 %d장, 마감 %s" % (
                    c["title"][:40], d["how"], len(d["lines"]), len(srcs), item["deadline"]))
        except Exception as e:
            errors.append({"post": c["id"], "error": str(e)[:200]})
            log("  [본문 실패] %s: %s (제목만 표시)" % (c["title"][:40], e))
            item.pop("summary", None)  # 다음 실행 때 본문을 다시 시도
        if not args.dry_run:
            seen = set()
            for i, src in enumerate(srcs):
                try:
                    time.sleep(gap / 2)
                    saved = save_image(sess, src, args.out, "%s_%d" % (stem, i), c["url"], seen)
                    if saved:
                        item["images"].append(saved)
                except Exception as e:
                    log("  사진 실패:", src[:80], e)
        if not args.dry_run:
            item["qr"] = save_qr(c["url"], args.out, stem)
        items.append(item)
        time.sleep(gap)

    for it in items:
        it.pop("_thumb", None)
        it.pop("_max_img", None)
    out = {"generated_at": now_iso, "items": items, "errors": errors}

    if args.dry_run:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0

    # 내용이 바뀌었을 때만 저장(6일 넘게 안 바뀌면 한 번 저장)
    same = json.dumps(prev.get("items"), sort_keys=True, ensure_ascii=False) == json.dumps(
        items, sort_keys=True, ensure_ascii=False)
    stale = True
    try:
        stale = (dt.datetime.now(KST) - dt.datetime.fromisoformat(prev["generated_at"])).days >= 6
    except Exception:
        pass
    if same and not stale:
        log("바뀐 것 없음 (게시판 %d/%d 정상)" % (ok_boards, len(cfg["boards"])))
        return 0
    os.makedirs(args.out, exist_ok=True)
    tmp = news_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, news_path)

    # 더 이상 쓰지 않는 사진·QR 지우기
    used = set()
    for it in items:
        used.update(os.path.basename(im["src"]) for im in it.get("images", []))
        if it.get("qr"):
            used.add(os.path.basename(it["qr"]))
    for sub in ("img", "qr"):
        d = os.path.join(args.out, sub)
        if os.path.isdir(d):
            for name in os.listdir(d):
                if name not in used:
                    os.remove(os.path.join(d, name))
    log("저장: %d건 (게시판 %d/%d 정상, 오류 %d건)" % (len(items), ok_boards, len(cfg["boards"]), len(errors)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
