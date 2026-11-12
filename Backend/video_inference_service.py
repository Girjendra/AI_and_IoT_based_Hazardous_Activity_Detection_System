from __future__ import annotations

import io
import threading
from pathlib import Path

import av
from AI_Model.inference.video_inference import VideoInference


SUPPORTED_EXTENSIONS = {".mp4", ".avi", ".mov"}


class VideoInferenceService:
    """Run serialized video inference with one reusable model instance."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._inference: VideoInference | None = None

    def _get_inference(self) -> VideoInference:
        if self._inference is None:
            self._inference = VideoInference()
        return self._inference

    def infer(
        self,
        video_bytes: bytes,
        original_filename: str,
        confidence: float = 0.25,
    ) -> bytes:
        extension = Path(original_filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported video format. Use MP4, AVI, or MOV.")
        if not video_bytes:
            raise ValueError("The uploaded video is empty.")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Confidence threshold must be between 0.0 and 1.0.")

        with self._lock:
            inference = self._get_inference()
            input_buffer = io.BytesIO(video_bytes)
            output_buffer = io.BytesIO()
            input_container = None
            output_container = None
            try:
                input_container = av.open(input_buffer, mode="r")
                video_stream = next(
                    stream for stream in input_container.streams if stream.type == "video"
                )
                width = video_stream.width
                height = video_stream.height
                frame_rate = video_stream.average_rate or video_stream.base_rate
                if width <= 0 or height <= 0 or frame_rate is None or float(frame_rate) <= 0:
                    raise ValueError("The uploaded video has invalid resolution or FPS metadata.")

                output_container = av.open(output_buffer, mode="w", format="mp4")
                output_stream = output_container.add_stream(
                    "libx264",
                    rate=frame_rate,
                    options={"preset": "ultrafast", "crf": "23"},
                )
                output_stream.width = width
                output_stream.height = height
                output_stream.pix_fmt = "yuv420p"

                processed_frame_count = 0
                for frame in input_container.decode(video=video_stream.index):
                    frame_array = frame.to_ndarray(format="bgr24")
                    results = inference.model.predict(
                        source=frame_array,
                        conf=confidence,
                        device="cpu",
                        verbose=False,
                    )
                    result = results[0]
                    annotated_frame = result.plot(conf=True, labels=True, boxes=True)
                    output_frame = av.VideoFrame.from_ndarray(
                        annotated_frame,
                        format="bgr24",
                    )
                    for packet in output_stream.encode(output_frame):
                        output_container.mux(packet)
                    processed_frame_count += 1

                for packet in output_stream.encode():
                    output_container.mux(packet)
                output_container.close()
                output_container = None
                if processed_frame_count == 0:
                    raise ValueError("The uploaded video contains no readable frames.")
                return output_buffer.getvalue()
            except (av.error.FFmpegError, StopIteration, ValueError) as exc:
                raise ValueError("The uploaded file is not a readable video.") from exc
            finally:
                if output_container is not None:
                    output_container.close()
                if input_container is not None:
                    input_container.close()
                input_buffer.close()
                output_buffer.close()


video_inference_service = VideoInferenceService()
