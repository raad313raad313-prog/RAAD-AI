import shutil
import subprocess
import tempfile
import unittest

from app import media


class MediaTests(unittest.TestCase):
    def test_types_are_checked_by_content(self):
        self.assertEqual(media.image_type(b"\x89PNG\r\n\x1a\n..."), "image/png")
        self.assertIsNone(media.image_type(b"<svg onload=alert(1)>"))
        with self.assertRaises(ValueError):
            media.read_video(b"#!/bin/sh\necho no")

    def test_multiple_images_and_history(self):
        out = media.vision_messages("compare", [("Image 1:", "image/png", b"a"), ("Image 2:", "image/png", b"b")],
                                    [{"role": "user", "content": "earlier"}])
        self.assertEqual([x["role"] for x in out], ["system", "user", "user"])
        self.assertEqual(sum(p["type"] == "image_url" for p in out[-1]["content"]), 2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_real_video_frames_and_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            path = folder + "/a.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10", "-f", "lavfi",
                            "-i", "sine", "-t", "2", "-c:v", "mpeg4", "-c:a", "aac", path], check=True, timeout=60)
            with open(path, "rb") as f:
                frames, audio = media.read_video(f.read(), count=3)
        self.assertEqual([at for at, _ in frames], [0.3, 1.0, 1.7])
        self.assertTrue(all(media.image_type(j) == "image/jpeg" for _, j in frames))
        self.assertEqual(audio[:4], b"RIFF")
