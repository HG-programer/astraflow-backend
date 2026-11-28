"""Standalone offline video processor using YOLOv8 + ByteTrack."""

import argparse
import os
import sys
import time
import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from astraflow_backend.engine.traffic_tracker import TrafficTracker
from astraflow_backend.paths import SAMPLE_DATA_DIR, resolve_media_path


def process_video(input_path: str, output_path: str, max_frames: int = 300):
    print("--- AstraFlow Video Processor ---")
    print(f"Input:  {input_path}")
    print(f"Output: {output_path}")

    tracker = TrafficTracker()
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        print(f"Error: Could not open video file at {input_path}")
        return

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    if not fps or fps != fps or fps <= 0:
        fps = 30.0

    print(f"Video Info: {width}x{height} @ {fps:.1f} FPS | Total Frames: {total_frames}")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    out = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    frame_count = 0
    start_time = time.time()

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1
            if max_frames and frame_count > max_frames:
                print(f"Reached {max_frames} frames limit. Stopping early.")
                break

            result = tracker.process_frame(
                frame,
                conf_thresh=0.25,
                frame_time_sec=frame_count / fps,
            )
            out.write(result["annotated_frame"])

            if frame_count % 30 == 0:
                elapsed = max(time.time() - start_time, 0.001)
                print(
                    f"Processed {frame_count}/{total_frames} frames "
                    f"({frame_count / elapsed:.1f} fps) - Unique Vehicles: {result['total_unique_count']} "
                    f"- Active: {result['active_count']}"
                )
    finally:
        cap.release()
        out.release()

    total_time = max(time.time() - start_time, 0.001)
    print("\nProcessing Complete!")
    print(f"Total Unique Vehicles Tracked: {len(tracker.unique_vehicle_ids)}")
    print(f"Total Violations Flagged: {len(tracker.violations)}")
    print(f"Time Taken: {total_time:.1f}s ({frame_count / total_time:.1f} avg FPS)")
    print(f"Saved annotated video to: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Process a traffic video with AstraFlow CV engine.")
    parser.add_argument("--input", default=str(resolve_media_path("2165-155327596.mp4")), help="Input video path")
    parser.add_argument("--output", default=str(SAMPLE_DATA_DIR / "astraflow_annotated.mp4"), help="Output annotated video path")
    parser.add_argument("--max-frames", type=int, default=300, help="Max frames to process (0 for full video)")
    args = parser.parse_args()
    process_video(args.input, args.output, args.max_frames)
