#!/usr/bin/env python3
"""法政大学 Web シラバスから教室情報を抽出する小さな CLI。

使い方例:
  python hosei_classrooms.py --faculty-code AH --year 2026 --class-code C2211
  python hosei_classrooms.py --faculty-code AH --year 2026 --query 地域経済 --csv classrooms.csv
  python hosei_classrooms.py --url 'https://syllabus.hosei.ac.jp/web/preview.php?...'
  python hosei_classrooms.py --faculty-code AH --year 2026 --free-classrooms --campus 市ヶ谷 --day 火 --period 2
"""

from __future__ import annotations

import argparse
import csv
import html
from html.parser import HTMLParser
import json
import re
import sys
from dataclasses import asdict, dataclass
from typing import Iterable
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

BASE_URL = "https://syllabus.hosei.ac.jp/web/"
USER_AGENT = "Mozilla/5.0 (compatible; HoseiClassroomLookup/1.0)"


@dataclass(frozen=True)
class Course:
    class_code: str = ""
    title: str = ""
    day_period: str = ""
    campus: str = ""
    classroom: str = ""
    faculty: str = ""
    term: str = ""
    grade: str = ""
    credits: str = ""
    url: str = ""


class LinkTextParser(HTMLParser):
    """HTML からリンクの href と表示テキストを取り出す。"""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href_stack: list[str | None] = []
        self._current_href: str | None = None
        self._current_text: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            self._href_stack.append(self._current_href)
            self._current_href = dict(attrs).get("href")
            self._current_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._current_href is not None:
            text = normalize_space(" ".join(self._current_text))
            self.links.append((self._current_href, text))
            self._current_href = self._href_stack.pop() if self._href_stack else None
            self._current_text = []

    def handle_data(self, data: str) -> None:
        unescaped = html.unescape(data)
        self.text_parts.append(unescaped)
        if self._current_href is not None:
            self._current_text.append(unescaped)


def normalize_space(value: str) -> str:
    value = html.unescape(value).replace("\u3000", " ")
    value = re.sub(r"[ \t\r\n]+", " ", value)
    return value.strip()


def fetch(url: str, timeout: float = 20.0) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=timeout) as response:  # noqa: S310 - CLI fetches user-selected public syllabus pages.
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def absolutize(url: str, base: str = BASE_URL) -> str:
    return urljoin(base, url)


def build_head_url(faculty_code: str, year: int) -> str:
    query = urlencode({"gakubueng": faculty_code, "nendo": year, "t_mode": "sp"})
    return f"{BASE_URL}head.php?{query}"


def with_sp_mode(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    query["t_mode"] = ["sp"]
    return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))


def parse_links(document: str) -> LinkTextParser:
    parser = LinkTextParser()
    parser.feed(document)
    return parser


def find_all_classes_url(head_html: str, head_url: str) -> str:
    parser = parse_links(head_html)
    for href, text in parser.links:
        if "全科目一覧" in text or "List of classes" in text:
            return with_sp_mode(absolutize(href, head_url))
    raise ValueError("全科目一覧 / List of classes のリンクが見つかりませんでした。")


def get_value(text: str, *labels: str) -> str:
    normalized = normalize_space(text)
    alternates = "|".join(re.escape(label) for label in labels)
    # 次の代表的な項目ラベルまでを値として取る。
    stop_labels = (
        "授業コード|Class code|旧科目名|Previous Class title|開講時期|Term|曜日・時限|"
        "Day/Period|キャンパス|Campus|教室名称|Classroom name|配当年次|Grade|"
        "単位数|Credit\\(s\\)|学部・研究科|Faculty/Graduate school|年度|Year|"
        "備考|Notes|その他属性|Other Attributes"
    )
    pattern = rf"(?:{alternates})\s*[：:|]?\s*(.*?)(?=\s+(?:{stop_labels})\s*[：:|]?|$)"
    match = re.search(pattern, normalized)
    return normalize_space(match.group(1)) if match else ""


def title_from_list_text(text: str) -> str:
    normalized = normalize_space(text)
    title = re.split(r"授業コード\s*Class code\s*[：:]", normalized, maxsplit=1)[0]
    # 一覧では「科目名 英題 教員名」が混ざるため、そのまま保持する。
    return normalize_space(title)


def course_from_text(text: str, url: str = "") -> Course | None:
    class_code = get_value(text, "授業コード Class code", "Class code", "授業コード")
    classroom = get_value(text, "教室名称 Classroom name", "Classroom name", "教室名称")
    day_period = get_value(text, "曜日・時限 Day/Period", "Day/Period", "曜日・時限")
    campus = get_value(text, "キャンパス Campus", "Campus", "キャンパス") or infer_campus_from_classroom(classroom)
    if not (class_code or classroom or day_period):
        return None
    return Course(
        class_code=class_code,
        title=title_from_list_text(text),
        day_period=day_period,
        campus=campus,
        classroom=classroom,
        faculty=get_value(text, "学部・研究科 Faculty/Graduate school", "Faculty/Graduate school", "学部・研究科"),
        term=get_value(text, "開講時期 Term", "Term", "開講時期"),
        grade=get_value(text, "配当年次 Grade", "Grade", "配当年次"),
        credits=get_value(text, "単位数 Credit(s)", "Credit(s)", "単位数"),
        url=url,
    )


def parse_courses_from_list(list_html: str, page_url: str) -> list[Course]:
    parser = parse_links(list_html)
    courses: dict[tuple[str, str, str, str], Course] = {}
    for href, text in parser.links:
        if "Class code" not in text and "授業コード" not in text:
            continue
        course = course_from_text(text, absolutize(href, page_url))
        if course is None:
            continue
        key = (course.class_code, course.day_period, course.classroom, course.url)
        courses[key] = course
    return list(courses.values())


def pagination_urls(list_html: str, page_url: str) -> list[str]:
    parser = parse_links(list_html)
    urls: list[str] = []
    for href, text in parser.links:
        if text.isdigit() or text in {">>", ">|"}:
            full = with_sp_mode(absolutize(href, page_url))
            if full not in urls:
                urls.append(full)
    return urls


def crawl_list(start_url: str, max_pages: int = 50) -> list[Course]:
    seen_pages: set[str] = set()
    pending = [with_sp_mode(start_url)]
    courses: dict[tuple[str, str, str, str], Course] = {}
    while pending and len(seen_pages) < max_pages:
        page_url = pending.pop(0)
        if page_url in seen_pages:
            continue
        seen_pages.add(page_url)
        document = fetch(page_url)
        for course in parse_courses_from_list(document, page_url):
            courses[(course.class_code, course.day_period, course.classroom, course.url)] = course
        for next_url in pagination_urls(document, page_url):
            if next_url not in seen_pages and next_url not in pending:
                pending.append(next_url)
    return list(courses.values())


def parse_course_preview(preview_html: str, url: str) -> Course | None:
    parser = parse_links(preview_html)
    text = normalize_space(" ".join(parser.text_parts))
    field_text = re.sub(r"授業コードなど\s*Class code etc", "", text)
    course = course_from_text(field_text, url)
    if not course:
        return None
    # 詳細ページでは科目名が「ナンバリング 科目名 教員 授業コードなど」の順に出やすい。
    before_fields = re.split(r"授業コードなど|Class code etc", text, maxsplit=1)[0]
    title = normalize_space(before_fields)
    return Course(**{**asdict(course), "title": title or course.title})


DAY_ALIASES = {
    "月": {"月", "月曜", "月曜日", "mon", "monday"},
    "火": {"火", "火曜", "火曜日", "tue", "tues", "tuesday"},
    "水": {"水", "水曜", "水曜日", "wed", "wednesday"},
    "木": {"木", "木曜", "木曜日", "thu", "thur", "thurs", "thursday"},
    "金": {"金", "金曜", "金曜日", "fri", "friday"},
    "土": {"土", "土曜", "土曜日", "sat", "saturday"},
    "日": {"日", "日曜", "日曜日", "sun", "sunday"},
}

CAMPUS_ALIASES = {
    "市ヶ谷": {"市ヶ谷", "市ケ谷", "市谷", "ichigaya", "市"},
    "多摩": {"多摩", "tama", "多"},
    "小金井": {"小金井", "koganei", "小"},
}


def infer_campus_from_classroom(classroom: str) -> str:
    """教室名の先頭記号から、分かる範囲でキャンパスを補完する。"""
    normalized = normalize_space(classroom)
    if normalized.startswith("市"):
        return "市ヶ谷"
    if normalized.startswith("多"):
        return "多摩"
    if normalized.startswith("小"):
        return "小金井"
    return ""


def canonical_day(day: str) -> str:
    normalized = normalize_space(day).lower().rstrip(".")
    for canonical, aliases in DAY_ALIASES.items():
        if normalized in aliases:
            return canonical
    return day


def slot_matches(day_period: str, day: str, period: str) -> bool:
    canonical = canonical_day(day)
    aliases = DAY_ALIASES.get(canonical, {day.lower()})
    normalized_slot = normalize_space(day_period).lower()
    has_day = canonical in day_period or any(alias in normalized_slot for alias in aliases if len(alias) > 1)
    normalized_period = normalize_space(period)
    has_period = bool(re.search(rf"(?<!\d){re.escape(normalized_period)}(?!\d)", normalized_slot))
    return has_day and has_period


def campus_matches(course: Course, campus: str) -> bool:
    if not campus:
        return True
    normalized_target = normalize_space(campus).lower()
    course_campus = normalize_space(course.campus or infer_campus_from_classroom(course.classroom)).lower()
    aliases = set()
    for canonical, values in CAMPUS_ALIASES.items():
        if normalized_target == canonical.lower() or normalized_target in {value.lower() for value in values}:
            aliases = {canonical.lower(), *(value.lower() for value in values)}
            break
    if aliases:
        return any(alias in course_campus for alias in aliases) or any(course.classroom.startswith(alias) for alias in aliases)
    return normalized_target in course_campus or normalized_target in course.classroom.lower()


def free_classrooms(courses: Iterable[Course], campus: str, day: str, period: str) -> list[str]:
    candidate_rooms: set[str] = set()
    occupied_rooms: set[str] = set()
    for course in courses:
        if not course.classroom or not campus_matches(course, campus):
            continue
        candidate_rooms.add(course.classroom)
        if slot_matches(course.day_period, day, period):
            occupied_rooms.add(course.classroom)
    return sorted(candidate_rooms - occupied_rooms, key=room_sort_key)


def room_sort_key(room: str) -> list[int | str]:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", room)]


def write_room_csv(path: str, rooms: list[str], campus: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=["campus", "classroom"])
        writer.writeheader()
        for room in rooms:
            writer.writerow({"campus": campus, "classroom": room})


def print_rooms(rooms: list[str], campus: str, day: str, period: str) -> None:
    print(f"{campus}キャンパス {canonical_day(day)}曜 {period}限の空き教室（シラバス掲載教室ベース）")
    if not rooms:
        print("該当する空き教室が見つかりませんでした。", file=sys.stderr)
        return
    for room in rooms:
        print(room)


def filter_courses(courses: Iterable[Course], class_code: str = "", query: str = "", day_period: str = "") -> list[Course]:
    class_code_upper = class_code.upper()
    query_lower = query.lower()
    result = []
    for course in courses:
        haystack = " ".join(asdict(course).values()).lower()
        if class_code_upper and course.class_code.upper() != class_code_upper:
            continue
        if query_lower and query_lower not in haystack:
            continue
        if day_period and day_period not in course.day_period:
            continue
        result.append(course)
    return result


def write_csv(path: str, courses: list[Course]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(Course()).keys()))
        writer.writeheader()
        for course in courses:
            writer.writerow(asdict(course))


def print_table(courses: list[Course]) -> None:
    if not courses:
        print("該当する授業が見つかりませんでした。", file=sys.stderr)
        return
    columns = ["class_code", "title", "day_period", "campus", "classroom", "term", "url"]
    widths = {column: len(column) for column in columns}
    rows = [{column: getattr(course, column) for column in columns} for course in courses]
    for row in rows:
        for column, value in row.items():
            widths[column] = min(max(widths[column], len(value)), 60)
    print(" | ".join(column.ljust(widths[column]) for column in columns))
    print("-+-".join("-" * widths[column] for column in columns))
    for row in rows:
        print(" | ".join(row[column][: widths[column]].ljust(widths[column]) for column in columns))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="法政大学 Web シラバスから教室名称を抽出します。")
    parser.add_argument("--faculty-code", action="append", dest="faculty_codes", help="学部コード（例: AH=人間環境学部）。複数回指定可。--url 未指定時に使用。")
    parser.add_argument("--year", type=int, default=2026, help="年度（既定: 2026）")
    parser.add_argument("--url", help="preview.php または web_search_show.php の URL を直接指定。")
    parser.add_argument("--class-code", help="授業コードで絞り込み（例: C2211）")
    parser.add_argument("--query", help="科目名・教員名などの部分一致で絞り込み")
    parser.add_argument("--day-period", help="曜日時限で絞り込み（例: 火2 / Tue.2）")
    parser.add_argument("--free-classrooms", action="store_true", help="指定キャンパス・曜日・時限で授業使用が確認できない教室を出力。")
    parser.add_argument("--campus", help="空き教室検索または絞り込み用キャンパス（例: 市ヶ谷 / 多摩 / 小金井）")
    parser.add_argument("--day", help="空き教室検索用の曜日（例: 火 / Tue）")
    parser.add_argument("--period", help="空き教室検索用の時限（例: 2）")
    parser.add_argument("--csv", help="CSV 出力先。指定しない場合は表を標準出力。")
    parser.add_argument("--json", action="store_true", help="JSON Lines で標準出力。")
    args = parser.parse_args(argv)

    if args.url:
        url = with_sp_mode(args.url)
        document = fetch(url)
        if "preview.php" in url:
            course = parse_course_preview(document, url)
            courses = [course] if course else []
        else:
            courses = crawl_list(url)
    else:
        if not args.faculty_codes:
            parser.error("--url または --faculty-code を指定してください。")
        courses = []
        for faculty_code in args.faculty_codes:
            head_url = build_head_url(faculty_code, args.year)
            head_html = fetch(head_url)
            all_classes_url = find_all_classes_url(head_html, head_url)
            courses.extend(crawl_list(all_classes_url))

    if args.free_classrooms:
        if not (args.campus and args.day and args.period):
            parser.error("--free-classrooms には --campus、--day、--period が必要です。")
        rooms = free_classrooms(courses, args.campus, args.day, args.period)
        if args.csv:
            write_room_csv(args.csv, rooms, args.campus)
            print(f"{len(rooms)} 件を {args.csv} に出力しました。", file=sys.stderr)
        elif args.json:
            for room in rooms:
                print(json.dumps({"campus": args.campus, "classroom": room}, ensure_ascii=False))
        else:
            print_rooms(rooms, args.campus, args.day, args.period)
        return 0 if rooms else 1

    courses = filter_courses(courses, args.class_code or "", args.query or "", args.day_period or "")
    if args.campus:
        courses = [course for course in courses if campus_matches(course, args.campus)]
    courses.sort(key=lambda c: (c.class_code, c.day_period, c.title))

    if args.csv:
        write_csv(args.csv, courses)
        print(f"{len(courses)} 件を {args.csv} に出力しました。", file=sys.stderr)
    elif args.json:
        for course in courses:
            print(json.dumps(asdict(course), ensure_ascii=False))
    else:
        print_table(courses)
    return 0 if courses else 1


if __name__ == "__main__":
    raise SystemExit(main())
