import unittest

from fahras.wikitext import clean, paragraphs


class WikitextTest(unittest.TestCase):
    def test_nested_templates_are_removed(self):
        markup = "نص {{معلومات|عنوان={{عربي|القاهرة}}|آخر}} بعد"
        self.assertEqual(clean(markup), "نص بعد")

    def test_references_are_removed(self):
        markup = "القاهرة<ref name=\"a\">مصدر</ref> مدينة<ref>آخر</ref>."
        self.assertEqual(clean(markup), "القاهرة مدينة.")

    def test_tables_are_removed(self):
        markup = "قبل\n{|\n| خلية\n|}\nبعد"
        self.assertEqual(clean(markup), "قبل\nبعد")

    def test_links_keep_their_label(self):
        self.assertEqual(clean("مدينة [[القاهرة|العاصمة]] الكبرى"), "مدينة العاصمة الكبرى")
        self.assertEqual(clean("نهر [[النيل]] الطويل"), "نهر النيل الطويل")

    def test_file_and_category_links_are_dropped(self):
        self.assertEqual(clean("[[ملف:Cairo.jpg|تصغير|القاهرة]] نص"), "نص")
        self.assertEqual(clean("نص [[تصنيف:مدن مصر]]"), "نص")

    def test_headings_lose_their_equals(self):
        self.assertEqual(clean("== التاريخ ==\nنص"), "التاريخ\nنص")

    def test_bold_and_italic_marks_are_removed(self):
        self.assertEqual(clean("'''القاهرة''' مدينة"), "القاهرة مدينة")

    def test_external_links_keep_the_label(self):
        self.assertEqual(clean("انظر [http://example.com الموقع] هنا"), "انظر الموقع هنا")

    def test_html_tags_are_removed(self):
        self.assertEqual(clean("<div>نص</div> <br/>آخر"), "نص آخر")

    def test_comments_are_removed(self):
        self.assertEqual(clean("قبل <!-- ملاحظة --> بعد"), "قبل بعد")

    def test_empty_input(self):
        self.assertEqual(clean(""), "")

    def test_paragraphs_filters_short_lines(self):
        text = "فقرة طويلة بما يكفي لتكون فقرة حقيقية في نص المقال.\n\nقصير\n\nفقرة أخرى طويلة بما يكفي لتكون فقرة أيضا هنا."
        self.assertEqual(len(paragraphs(text)), 2)


if __name__ == "__main__":
    unittest.main()
