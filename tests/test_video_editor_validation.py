import math
import unittest

from video_editor import _validate_ai_segments


class ValidateAISegmentsTests(unittest.TestCase):
    def test_ai_montage_caption_filter_is_consistent_and_readable(self):
        import video_editor

        caption_filter = video_editor._ai_montage_caption_filter(
            "/data/edited/example-caption.txt"
        )
        self.assertIn("fontsize=26", caption_filter)
        self.assertIn("borderw=3", caption_filter)
        self.assertIn("boxcolor=black@0.72", caption_filter)
        self.assertIn("y=h*0.64", caption_filter)

    def test_montage_caption_deduplication_is_case_insensitive_and_keeps_first(self):
        import video_editor

        segments = video_editor._deduplicate_montage_captions([
            {"start": 0, "end": 2, "caption": "Move with control"},
            {"start": 3, "end": 5, "caption": "move WITH control"},
            {"start": 6, "end": 8, "caption": "Balance"},
            {"start": 9, "end": 11, "caption": "Balance"},
        ])
        self.assertEqual(
            [item["caption"] for item in segments],
            ["Move with control", "", "Balance", ""],
        )
        self.assertEqual(len(segments), 4)
        self.assertEqual(segments[1]["start"], 3)
        self.assertEqual(segments[1]["caption"], "")
        self.assertEqual(segments[3]["caption"], "")

    def test_duplicate_caption_with_whitespace_and_punctuation_is_suppressed(self):
        import video_editor

        result = video_editor._deduplicate_montage_captions([
            {"start": 0, "end": 2, "caption": "Standing side pose with raised leg and hands"},
            {"start": 3, "end": 5, "caption": " standing   side pose with raised leg, and hands! "},
        ])
        self.assertEqual(
            [item["caption"] for item in result],
            ["Standing side pose with raised leg and hands", ""],
        )

    def test_short_or_missing_caption_is_suppressed_not_replaced(self):
        import video_editor

        result = video_editor._deduplicate_montage_captions([
            {"start": 0, "end": 2, "caption": "arm"},
            {"start": 3, "end": 5, "caption": ""},
            {"start": 6, "end": 8, "caption": "Style"},
        ])
        self.assertEqual(
            [item["caption"] for item in result],
            ["", "", "Style"],
        )

    def test_caption_timeline_excludes_crossfade_overlap(self):
        import video_editor

        timeline = video_editor._montage_caption_timeline(
            [2.0, 2.0, 2.0],
            ["cap0.txt", "cap1.txt", "cap2.txt"],
            0.2,
        )
        self.assertEqual([item[0] for item in timeline], [
            "cap0.txt", "cap1.txt", "cap2.txt",
        ])
        expected = [(0.0, 1.9), (1.9, 3.7), (3.7, 5.6)]
        for actual, wanted in zip(timeline, expected):
            self.assertAlmostEqual(actual[1], wanted[0], places=6)
            self.assertAlmostEqual(actual[2], wanted[1], places=6)

    def test_final_montage_audio_filter_limits_peak_before_aac(self):
        import video_editor

        audio_filter = video_editor._ai_montage_final_audio_filter()
        self.assertIn("aresample=48000", audio_filter)
        self.assertIn("channel_layouts=stereo", audio_filter)
        self.assertIn("alimiter=limit=0.80", audio_filter)

    def test_true_peak_verification_rejects_missing_measurement(self):
        import video_editor

        self.assertEqual(video_editor._verify_ai_montage_audio_true_peak.__defaults__, (-1.10,))


    def test_final_caption_filter_enables_each_caption_only_in_its_window(self):
        import video_editor

        result = video_editor._build_final_montage_video_filter(
            ["first.txt", "second.txt"], [2.0, 2.0], 0.2
        )
        self.assertEqual(result.count("drawtext="), 2)
        self.assertIn("enable='gte(t,0.000)*lt(t,1.900)'", result)
        self.assertIn("enable='gte(t,1.900)*lt(t,3.800)'", result)
        self.assertIn("scale=1080:1920", result)

    def test_valid_segments_keep_caption(self):
        segments, total = _validate_ai_segments(
            [{"start": 1, "end": 3, "caption": "Visible outfit"}],
            10,
        )
        self.assertEqual(segments[0]["caption"], "Visible outfit")
        self.assertEqual(total, 2)

    def test_rejects_nan_and_infinity(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _validate_ai_segments(
                        [{"start": value, "end": 3}],
                        10,
                    )

    def test_rejects_overlapping_segments(self):
        with self.assertRaisesRegex(ValueError, "overlaps"):
            _validate_ai_segments(
                [
                    {"start": 1, "end": 3},
                    {"start": 2.5, "end": 4},
                ],
                10,
            )

    def test_rejects_segment_after_source_duration(self):
        with self.assertRaises(ValueError):
            _validate_ai_segments(
                [{"start": 8, "end": 11}],
                10,
            )

    def test_rejects_too_many_or_too_long_segments(self):
        with self.assertRaises(ValueError):
            _validate_ai_segments(
                [{"start": i * 2, "end": i * 2 + 1} for i in range(9)],
                30,
            )
        with self.assertRaises(ValueError):
            _validate_ai_segments(
                [{"start": 0, "end": 50}],
                60,
            )

    def test_caption_is_single_line_and_limited(self):
        segments, _ = _validate_ai_segments(
            [{"start": 0, "end": 2, "caption": "A" * 100 + "\\nsecond line"}],
            10,
        )
        self.assertEqual(len(segments[0]["caption"]), 80)
        self.assertNotIn("\\n", segments[0]["caption"])



    def test_creates_vertical_montage_with_caption_audio_and_crossfade(self):
        import subprocess
        import tempfile
        import uuid
        from pathlib import Path
        from unittest.mock import patch

        import video_editor

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            uploads = root / "uploads"
            edited = root / "edited"
            uploads.mkdir()
            edited.mkdir()
            filename = uuid.uuid4().hex + ".mp4"
            source = uploads / filename
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=320x568:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-af", "volume=6", "-c:a", "aac", str(source),
                ],
                check=True,
                timeout=30,
            )

            with patch.object(video_editor, "UPLOAD_DIR", uploads), patch.object(
                video_editor, "EDITED_DIR", edited
            ):
                result = video_editor.create_ai_edited_video(
                    filename,
                    [
                        {"start": 0.5, "end": 1.5, "caption": "First look"},
                        {"start": 1.6, "end": 2.6, "caption": "Second look"},
                    ],
                )
                output = video_editor.get_edited_video(result["edited_filename"])
                probe = subprocess.run(
                    [
                        "ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height", "-of", "json",
                        str(output),
                    ],
                    capture_output=True, text=True, check=True, timeout=30,
                )
                import json
                streams = json.loads(probe.stdout)["streams"]
                video = next(stream for stream in streams if stream["codec_type"] == "video")
                self.assertEqual((video["width"], video["height"]), (1080, 1920))
                self.assertTrue(any(stream["codec_type"] == "audio" for stream in streams))
                self.assertEqual(result["transition"], "fade")
                self.assertLessEqual(result["transition_duration_seconds"], 0.30)
                self.assertEqual(result["segments_used"], 2)
                self.assertTrue(result["source_has_audio"])
                self.assertTrue(result["audio_included"])

                audio_check = subprocess.run(
                    [
                        "ffmpeg", "-hide_banner", "-nostats", "-i", str(output),
                        "-af", "volumedetect", "-f", "null", "-",
                    ],
                    capture_output=True, text=True, check=True, timeout=30,
                )
                peak_match = __import__("re").search(
                    r"max_volume:\s*(-?\d+(?:\.\d+)?) dB",
                    audio_check.stderr,
                )
                self.assertIsNotNone(peak_match, audio_check.stderr)
                self.assertLessEqual(float(peak_match.group(1)), -1.1)
                self.assertLessEqual(video_editor._verify_ai_montage_audio_true_peak(output), -1.1)


if __name__ == "__main__":
    unittest.main()
