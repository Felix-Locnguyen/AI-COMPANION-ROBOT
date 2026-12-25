"""Self-check tách câu + làm sạch text cho TTS (chạy trong bridge container:
docker exec xiaozhi-bridge python -m unittest test_bridge)."""
import unittest

from bridge import SentenceSplitter, _clean_for_speech


class TestSentenceSplitter(unittest.TestCase):
    def test_splits_first_clause_early_then_sentences(self):
        sp = SentenceSplitter()
        out = []
        for piece in ["Mây hình thành khi hơi nước bốc lên, ", "gặp không khí lạnh thì ngưng tụ. ",
                      "Các giọt nước rơi xuống.", "Câu cuối chưa dấu"]:
            out += sp.push(piece)
        out += sp.flush()
        self.assertEqual(len(out), 4)
        self.assertTrue(out[0].startswith("Mây hình thành khi hơi nước bốc lên,"))
        self.assertTrue(out[1].startswith("gặp không khí lạnh"))
        self.assertIn("Câu cuối chưa dấu", out[-1])

    def test_does_not_split_decimals_or_inline_dots(self):
        sp = SentenceSplitter()
        out = sp.push("Giá vàng khoảng 131,5 triệu đồng và 999.9 nghìn. ")
        self.assertEqual(out, ["Giá vàng khoảng 131,5 triệu đồng và 999.9 nghìn."])

    def test_long_text_capped(self):
        sp = SentenceSplitter()
        out = sp.push("từ " * 150)
        self.assertGreaterEqual(len(out), 2)
        self.assertTrue(all(len(c) <= 220 for c in out))

    def test_clean_strips_markdown_urls(self):
        s = _clean_for_speech("**Giá** xem tại https://example.com/a?b=1 (SJC) `ok`…")
        self.assertNotIn("*", s)
        self.assertNotIn("http", s)
        self.assertNotIn("`", s)
        self.assertIn("Giá", s)
        self.assertIn("SJC", s)


if __name__ == "__main__":
    unittest.main()
