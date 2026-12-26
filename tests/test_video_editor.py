import array
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import video_editor


class AIMontageMemoryFilterTests(unittest.TestCase):
    def test_ai_montage_uses_half_resolution_working_frames(self):
        video_filter = video_editor._ai_montage_work_filter()
        self.assertIn("scale=540:960", video_filter)
        self.assertIn("pad=540:960", video_filter)
        self.assertNotIn("scale=1080:1920", video_filter)

    def test_ai_montage_work_resolution_is_half_output_size(self):
        self.assertEqual(video_editor.AI_MONTAGE_WORK_WIDTH * 2, video_editor.OUTPUT_WIDTH)
        self.assertEqual(video_editor.AI_MONTAGE_WORK_HEIGHT * 2, video_editor.OUTPUT_HEIGHT)


class ValidateAISegmentsTests(unittest.TestCase):
    def test_keeps_and_sanitizes_caption(self):
        segments, total = video_editor._validate_ai_segments(
            [{"start": 1, "end": 3, "caption": "  Blue dress\nclose-up  "}],
            10,
        )
        self.assertEqual(segments[0]["caption"], "Blue dress close-up")
        self.assertEqual(total, 2)

    def test_rejects_segment_after_source_duration(self):
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(
                [{"start": 8, "end": 11}], 10
            )

    def test_rejects_too_many_segments(self):
        segments = [{"start": i, "end": i + 1} for i in range(8)]
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(segments, 20)

    def test_rejects_total_duration_over_limit(self):
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(
                [{"start": 0, "end": 50}, {"start": 50, "end": 91}],
                100,
            )

    def test_caption_is_limited_to_80_characters(self):
        segments, _ = video_editor._validate_ai_segments(
            [{"start": 1, "end": 2, "caption": "x" * 100}], 10
        )
        self.assertEqual(len(segments[0]["caption"]), 80)


class ValidateFinalMontageCaptionsTests(unittest.TestCase):
    def test_rejects_repeated_caption_in_final_render_list(self):
        segments = [
            {"start": 1.0, "end": 3.0, "caption": "Standing side pose"},
            {"start": 4.0, "end": 6.0, "caption": " standing SIDE-pose! "},
        ]
        with self.assertRaisesRegex(ValueError, "duplicates an earlier caption"):
            video_editor._validate_unique_montage_captions(segments)

    def test_keeps_unique_captions_and_empty_caption_without_inventing_text(self):
        segments = [
            {"start": 1.0, "end": 3.0, "caption": "Standing side pose"},
            {"start": 4.0, "end": 6.0, "caption": ""},
            {"start": 7.0, "end": 9.0, "caption": "Seated facing camera"},
        ]
        validated = video_editor._validate_unique_montage_captions(segments)
        self.assertEqual([item["caption"] for item in validated], [
            "Standing side pose", "", "Seated facing camera",
        ])
        self.assertEqual([item["start"] for item in validated], [1.0, 4.0, 7.0])


class LocalMontageAudioRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise unittest.SkipTest("FFmpeg and ffprobe are required for this integration test.")

    def test_local_montage_keeps_audible_source_audio(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            upload_dir = root / "uploads"
            edited_dir = root / "edited"
            upload_dir.mkdir()
            source_filename = f"{uuid.uuid4().hex}.mp4"
            source_path = upload_dir / source_filename

            # Generate deterministic test footage with a continuous 440 Hz tone.
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=320x568:rate=25:duration=8",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=8",
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", str(source_path),
                ],
                check=True, timeout=60,
            )

            with patch.object(video_editor, "UPLOAD_DIR", upload_dir), patch.object(
                video_editor, "EDITED_DIR", edited_dir
            ):
                result = video_editor.create_ai_edited_video(
                    source_filename,
                    [
                        {"start": 0.5, "end": 2.5, "caption": ""},
                        {"start": 5.0, "end": 7.0, "caption": ""},
                    ],
                )
                output_path = Path(result["output_path"])
                self.assertTrue(output_path.is_file())
                self.assertTrue(result["source_has_audio"])
                self.assertTrue(result["audio_included"])

                _, output_has_audio = video_editor._probe_video(output_path)
                self.assertTrue(output_has_audio)

                decoded = subprocess.run(
                    [
                        "ffmpeg", "-hide_banner", "-loglevel", "error", "-i",
                        str(output_path), "-map", "0:a:0", "-ac", "1", "-ar", "8000",
                        "-f", "s16le", "-",
                    ],
                    check=True, capture_output=True, timeout=60,
                ).stdout
                samples = array.array("h")
                samples.frombytes(decoded)
                self.assertGreater(len(samples), 8000)
                peak = max(abs(sample) for sample in samples)
                self.assertGreater(peak, 1000, "Montage audio stream exists but is silent.")



class AIMontageCaptionLayoutAndTransitionTests(unittest.TestCase):
    def test_long_caption_wraps_at_word_boundaries_into_readable_lines(self):
        caption = "Performer seated with one leg extended beside the pole"
        wrapped = video_editor._wrap_montage_caption(caption, max_line_chars=24)
        self.assertEqual(wrapped.split("\n"), [
            "Performer seated with",
            "one leg extended beside",
            "the pole",
        ])
        self.assertEqual(" ".join(wrapped.splitlines()), caption)

    def test_caption_filter_uses_larger_font_and_safe_overlay_position(self):
        self.assertEqual(video_editor.AI_MONTAGE_CAPTION_FONT_SIZE, 52)
        with tempfile.TemporaryDirectory() as directory:
            filter_text = video_editor._ai_montage_caption_filter(
                Path(directory) / "caption.txt"
            )
        self.assertIn("fontsize=52", filter_text)
        self.assertIn("line_spacing=8", filter_text)
        self.assertIn("boxcolor=black@0.72", filter_text)
        self.assertIn("y=h*0.64", filter_text)


    def test_final_caption_filter_has_segment_bounds_and_short_fades(self):
        with tempfile.TemporaryDirectory() as directory:
            caption_path = Path(directory) / "caption.txt"
            filter_text = video_editor._build_final_montage_video_filter(
                [caption_path], [2.0], 0.20
            )
        self.assertIn("enable='gte(t,0.000)*lt(t,2.000)'", filter_text)
        self.assertIn("alpha='if(lt(t,0.000+0.120)", filter_text)
        self.assertIn("gt(t,2.000-0.120)", filter_text)

    def test_caption_fade_is_bounded_for_short_timeline_windows(self):
        with tempfile.TemporaryDirectory() as directory:
            filter_text = video_editor._build_final_montage_video_filter(
                [Path(directory) / "caption.txt"], [0.30], 0.10
            )
        self.assertIn("alpha='if(lt(t,0.000+0.075)", filter_text)
        self.assertIn("gt(t,0.300-0.075)", filter_text)

    def test_transition_is_longer_but_bounded_for_normal_segments(self):
        self.assertEqual(
            video_editor._ai_montage_transition_duration([3.0, 3.0, 2.5]),
            0.30,
        )

    def test_transition_duration_is_capped_by_shortest_clip(self):
        self.assertEqual(
            video_editor._ai_montage_transition_duration([0.4, 2.0]),
            0.20,
        )
        self.assertEqual(
            video_editor._ai_montage_transition_duration([]),
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
