"""Self-check tts_server: synthesize trả WAV hợp lệ + lỗi text rỗng."""
import io
import unittest
import wave

import server


class TestSynthesize(unittest.TestCase):
    def test_synthesize_wav_valid(self):
        wav = server.synthesize("Xin chào, tôi là trợ lý AI.")
        self.assertTrue(wav.startswith(b"RIFF"))
        with wave.open(io.BytesIO(wav), "rb") as w:
            self.assertGreater(w.getnframes(), 2205)  # > 0.1s

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            server.synthesize("   ")


if __name__ == "__main__":
    unittest.main()
