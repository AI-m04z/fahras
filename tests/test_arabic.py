import unittest

from fahras.arabic import (is_stopword, light_stem, normalize, normalize_text,
                           tokenize, tokens_with_spans)


class NormalisationTest(unittest.TestCase):
    def test_hamza_forms_fold_to_alef(self):
        for form in ("أحمد", "إحمد", "آحمد", "ٱحمد"):
            self.assertEqual(normalize(form), "احمد", form)

    def test_alef_maksura_and_teh_marbuta(self):
        self.assertEqual(normalize("مصطفى"), "مصطفي")
        self.assertEqual(normalize("مدرسة"), "مدرسه")

    def test_diacritics_are_removed(self):
        self.assertEqual(normalize("الْقَاهِرَة"), "ال قاهره".replace(" ", ""))

    def test_tatweel_is_removed(self):
        self.assertEqual(normalize("قـــاهرة"), "قاهره")

    def test_arabic_indic_digits_become_ascii(self):
        self.assertEqual(normalize("١٩٥٢"), "1952")
        self.assertEqual(normalize("۱۳۹۹"), "1399")

    def test_latin_is_lowercased(self):
        self.assertEqual(normalize("AI"), "ai")

    def test_bare_hamza_is_dropped(self):
        self.assertEqual(normalize("سماء"), "سما")

    def test_normalisation_is_idempotent(self):
        once = normalize("الْأَهْرَامَات")
        self.assertEqual(normalize(once), once)

    def test_normalize_text_keeps_word_boundaries(self):
        self.assertEqual(normalize_text("جامعة القاهرة"), "جامعه القاهره")


class TokenisationTest(unittest.TestCase):
    def test_spans_point_into_the_original_string(self):
        text = "التلوث في القاهرة الكبرى"
        for token, start, end in tokens_with_spans(text):
            self.assertEqual(normalize(text[start:end]), token)

    def test_punctuation_is_not_a_token(self):
        self.assertEqual(tokenize("مصر، القاهرة؛ الإسكندرية."),
                         ["مصر", "القاهره", "الاسكندريه"])

    def test_empty_and_whitespace(self):
        self.assertEqual(tokenize(""), [])
        self.assertEqual(tokenize("   \n\t "), [])


class StemmingTest(unittest.TestCase):
    def test_definite_article_is_stripped(self):
        self.assertEqual(light_stem("الكتاب"), "كتاب")
        self.assertEqual(light_stem("والكتاب"), "كتاب")
        self.assertEqual(light_stem(normalize("بالقاهرة")), "قاهره")

    def test_single_letter_prefixes_are_not_stripped(self):
        self.assertEqual(light_stem("بيت"), "بيت")
        self.assertEqual(light_stem("كتب"), "كتب")

    def test_short_remainder_is_kept_whole(self):
        self.assertEqual(light_stem("الم"), "الم")

    def test_suffixes_only_when_three_characters_remain(self):
        self.assertEqual(light_stem("كتابات"), "كتاب")
        self.assertEqual(light_stem("مدرستهم"), "مدرست")


class StopwordTest(unittest.TestCase):
    def test_common_words_are_stopwords(self):
        for word in ("في", "من", "على", "الذي"):
            self.assertTrue(is_stopword(normalize(word)), word)

    def test_content_words_are_not(self):
        for word in ("القاهرة", "النيل", "تلوث"):
            self.assertFalse(is_stopword(normalize(word)), word)


if __name__ == "__main__":
    unittest.main()
