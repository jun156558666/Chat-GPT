import unittest

from hosei_classrooms import (
    Course,
    find_all_classes_url,
    free_classrooms,
    parse_course_preview,
    parse_courses_from_list,
)


class HoseiClassroomsTest(unittest.TestCase):
    def test_parse_courses_from_list_deduplicates_and_extracts_fields(self):
        html = """
        <a href="preview.php?gakubueng=AH&nendo=2026&no_id=2622773&radd=&t_mode=sp">
        地域経済論Ⅰ Local EconomicsⅠ 湯澤 規子 Noriko YUZAWA
        授業コード Class code : C2211 曜日・時限 Day/Period : 火2/Tue.2
        教室名称 Classroom name : 市Y‐Y703 配当年次 Grade : 2～4
        学部・研究科 Faculty/Graduate school ： 人間環境学部 Faculty of Sustainabillity Studies
        開講時期 Term ：春学期授業/Spring 単位数 Credit(s) ：2
        </a>
        <a href="preview.php?gakubueng=AH&nendo=2026&no_id=2622773&radd=&t_mode=sp">
        地域経済論Ⅰ Local EconomicsⅠ 湯澤 規子 Noriko YUZAWA
        授業コード Class code : C2211 曜日・時限 Day/Period : 火2/Tue.2
        教室名称 Classroom name : 市Y‐Y703 配当年次 Grade : 2～4
        学部・研究科 Faculty/Graduate school ： 人間環境学部 Faculty of Sustainabillity Studies
        開講時期 Term ：春学期授業/Spring 単位数 Credit(s) ：2
        </a>
        """
        courses = parse_courses_from_list(html, "https://syllabus.hosei.ac.jp/web/web_search_show.php")
        self.assertEqual(len(courses), 1)
        self.assertEqual(courses[0].class_code, "C2211")
        self.assertEqual(courses[0].day_period, "火2/Tue.2")
        self.assertEqual(courses[0].classroom, "市Y‐Y703")
        self.assertEqual(courses[0].campus, "市ヶ谷")
        self.assertEqual(courses[0].term, "春学期授業/Spring")

    def test_find_all_classes_url(self):
        html = '<a href="web_search_show.php?gakubu=abc&gakubueng=AH&nendo=2026&search=show">人間環境学部 全科目一覧 List of classes</a>'
        url = find_all_classes_url(html, "https://syllabus.hosei.ac.jp/web/head.php?gakubueng=AH")
        self.assertIn("web_search_show.php", url)
        self.assertIn("t_mode=sp", url)

    def test_parse_course_preview(self):
        html = """
        <h1>地域経済論Ⅰ Local EconomicsⅠ</h1>
        授業コードなど Class code etc
        学部・研究科 Faculty/Graduate school | 人間環境学部 Faculty of Sustainabillity Studies
        年度 Year | 2026
        授業コード Class code | C2211
        開講時期 Term | 春学期授業/Spring
        曜日・時限 Day/Period | 火2/Tue.2
        キャンパス Campus | 市ヶ谷 / Ichigaya
        教室名称 Classroom name | 市Y‐Y703
        配当年次 Grade | 2～4
        単位数 Credit(s) | 2
        """
        course = parse_course_preview(html, "https://example.test/preview.php")
        self.assertIsNotNone(course)
        self.assertEqual(course.classroom, "市Y‐Y703")
        self.assertEqual(course.campus, "市ヶ谷 / Ichigaya")
        self.assertEqual(course.class_code, "C2211")

    def test_free_classrooms_returns_rooms_not_used_in_requested_slot(self):
        courses = [
            Course(class_code="A1000", day_period="火2/Tue.2", campus="市ヶ谷 / Ichigaya", classroom="市Y‐Y703"),
            Course(class_code="A1001", day_period="火3/Tue.3", campus="市ヶ谷 / Ichigaya", classroom="市Y‐Y704"),
            Course(class_code="A1002", day_period="月2/Mon.2", campus="市ヶ谷 / Ichigaya", classroom="市Y‐Y705"),
            Course(class_code="A1003", day_period="火2/Tue.2", campus="多摩 / Tama", classroom="多A-101"),
        ]
        self.assertEqual(free_classrooms(courses, "市ヶ谷", "火", "2"), ["市Y‐Y704", "市Y‐Y705"])


if __name__ == "__main__":
    unittest.main()
