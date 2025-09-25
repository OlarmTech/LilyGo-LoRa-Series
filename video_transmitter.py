#!/usr/bin/env python3
"""
LoRa Serial Bridge Video Transmitter
Captures live video from camera, compresses with HEVC, and streams via LoRa serial bridge
"""

import cv2
import serial
import time
import sys
import argparse
import threading
import queue
import subprocess
import tempfile
import os
from datetime import datetime
import numpy as np

class HEVCVideoTransmitter:
    def __init__(self, serial_port, baud_rate=115200, chunk_size=120):
        """
        Initialize the HEVC video transmitter
        
        Args:
            serial_port (str): Serial port path
            baud_rate (int): Serial baud rate
            chunk_size (int): Size of each chunk to send
        """
        self.chunk_size = chunk_size
        self.serial_port = None
        self.running = False
        self.frame_queue = queue.Queue(maxsize=30)  # Buffer up to 30 frames
        self.stats = {
            'frames_captured': 0,
            'frames_encoded': 0,
            'frames_sent': 0,
            'bytes_sent': 0,
            'start_time': None
        }
        
        try:
            if serial_port != '/dev/null':  # Skip for test mode
                self.serial_port = serial.Serial(serial_port, baud_rate, timeout=1)
                print(f"Connected to {serial_port} at {baud_rate} baud")
                time.sleep(2)  # Give Arduino time to initialize
            else:
                self.serial_port = None  # Test mode
        except Exception as e:
            print(f"Error connecting to serial port: {e}")
            sys.exit(1)
    
    def check_ffmpeg(self):
        """Check if FFmpeg is available with HEVC support"""
        try:
            result = subprocess.run(['ffmpeg', '-version'], 
                                  capture_output=True, text=True, timeout=5)
            if result.returncode != 0:
                print("FFmpeg not found. Please install FFmpeg with HEVC support.")
                print("On macOS: brew install ffmpeg")
                return False
            
            # Check for HEVC encoder
            result = subprocess.run(['ffmpeg', '-encoders'], 
                                  capture_output=True, text=True, timeout=5)
            if 'libx265' not in result.stdout and 'hevc_videotoolbox' not in result.stdout:
                print("HEVC encoder not found in FFmpeg.")
                print("Make sure FFmpeg is compiled with libx265 or VideoToolbox support.")
                return False
            
            print("FFmpeg with HEVC support detected")
            return True
            
        except (subprocess.TimeoutExpired, FileNotFoundError):
            print("FFmpeg not found or not responding.")
            return False
    
    def get_hevc_encoder(self):
        """Determine the best available HEVC encoder"""
        try:
            # Check for available encoders
            result = subprocess.run(['ffmpeg', '-encoders'], 
                                  capture_output=True, text=True, timeout=5)
            
            encoders = []
            if 'hevc_videotoolbox' in result.stdout:
                encoders.append('hevc_videotoolbox')
            if 'libx265' in result.stdout:
                encoders.append('libx265')
            
            if not encoders:
                print("No HEVC encoder found")
                return None
            
            # Prefer VideoToolbox on macOS, but return list for fallback
            if 'hevc_videotoolbox' in encoders:
                print("Primary: VideoToolbox hardware HEVC encoder (libx265 fallback available)")
                return 'hevc_videotoolbox'
            else:
                print("Using libx265 software HEVC encoder")
                return 'libx265'
                
        except Exception as e:
            print(f"Error detecting HEVC encoder: {e}")
            return None
    
    def try_encode_frame(self, temp_frame_path, temp_output_path, encoders_to_try, crf, preset):
        """
        Try encoding with different encoders until one succeeds
        
        Args:
            temp_frame_path (str): Input frame path
            temp_output_path (str): Output encoded frame path
            encoders_to_try (list): List of encoders to try
            crf (int): Quality setting
            preset (str): Encoding preset
            
        Returns:
            bool: True if encoding succeeded
        """
        for encoder in encoders_to_try:
            try:
                # Build FFmpeg command based on encoder
                if encoder == 'hevc_videotoolbox':
                    # VideoToolbox encoder uses different parameters
                    cmd = [
                        'ffmpeg', '-y',  # Overwrite output
                        '-i', temp_frame_path,  # Input frame
                        '-c:v', 'hevc_videotoolbox',  # HEVC encoder
                        '-b:v', f'{max(100, 2000 - crf * 50)}k',  # Bitrate based on CRF
                        '-allow_sw', '1',  # Allow software fallback
                        '-f', 'hevc',  # Raw HEVC format
                        temp_output_path
                    ]
                elif encoder == 'libx265':
                    # libx265 encoder supports CRF and presets
                    cmd = [
                        'ffmpeg', '-y',  # Overwrite output
                        '-i', temp_frame_path,  # Input frame
                        '-c:v', 'libx265',  # HEVC encoder
                        '-crf', str(crf),  # Quality
                        '-preset', preset,  # Speed preset
                        '-x265-params', 'log-level=error',
                        '-f', 'hevc',  # Raw HEVC format
                        temp_output_path
                    ]
                else:
                    # Generic HEVC encoder
                    cmd = [
                        'ffmpeg', '-y',  # Overwrite output
                        '-i', temp_frame_path,  # Input frame
                        '-c:v', encoder,  # HEVC encoder
                        '-b:v', f'{max(100, 2000 - crf * 50)}k',  # Bitrate
                        '-f', 'hevc',  # Raw HEVC format
                        temp_output_path
                    ]
                
                # Run FFmpeg
                result = subprocess.run(cmd, capture_output=True, timeout=10)
                
                if result.returncode == 0 and os.path.exists(temp_output_path):
                    return True
                else:
                    print(f"Encoder {encoder} failed, trying next...")
                    if result.stderr:
                        error_msg = result.stderr.decode()
                        # Only show first few lines of error to avoid spam
                        error_lines = error_msg.split('\n')[:3]
                        print(f"Error: {' '.join(error_lines)}")
                    
            except Exception as e:
                print(f"Exception with encoder {encoder}: {e}")
                continue
        
        return False
    
    def capture_frames(self, camera_index=0, fps=10, width=320, height=240):
        """
        Capture frames from camera in a separate thread
        
        Args:
            camera_index (int): Camera index
            fps (int): Target frames per second
            width (int): Frame width
            height (int): Frame height
        """
        cap = cv2.VideoCapture(camera_index)
        
        if not cap.isOpened():
            print(f"Error: Could not open camera {camera_index}")
            return
        
        # Set camera properties
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        
        print(f"Camera initialized: {width}x{height} @ {fps} FPS")
        
        frame_interval = 1.0 / fps
        last_frame_time = 0
        
        while self.running:
            current_time = time.time()
            
            # Control frame rate
            if current_time - last_frame_time < frame_interval:
                time.sleep(0.001)
                continue
            
            ret, frame = cap.read()
            if not ret:
                print("Error capturing frame")
                continue
            
            # Add frame to queue (drop if queue is full)
            try:
                self.frame_queue.put_nowait(frame)
                self.stats['frames_captured'] += 1
                last_frame_time = current_time
            except queue.Full:
                # Drop frame if queue is full
                pass
        
        cap.release()
        print("Camera capture stopped")
    
    def encode_and_send_frames(self, encoder='hevc_videotoolbox', crf=28, preset='fast'):
        """
        Encode frames with HEVC and send via serial
        
        Args:
            encoder (str): HEVC encoder to use
            crf (int): Constant Rate Factor (quality: 0-51, lower = better)
            preset (str): Encoding preset (ultrafast, fast, medium, slow)
        """
        print(f"Starting HEVC encoder: {encoder}, CRF={crf}, preset={preset}")
        
        # Determine encoders to try (with fallback)
        encoders_to_try = []
        if encoder == 'hevc_videotoolbox':
            encoders_to_try = ['hevc_videotoolbox', 'libx265']
        elif encoder == 'libx265':
            encoders_to_try = ['libx265']
        else:
            encoders_to_try = [encoder]
        
        # Create temporary directory for frame processing
        temp_dir = tempfile.mkdtemp(prefix='lora_video_')
        
        try:
            frame_count = 0
            successful_encoder = None
            
            while self.running or not self.frame_queue.empty():
                try:
                    # Get frame from queue
                    frame = self.frame_queue.get(timeout=1.0)
                    frame_count += 1
                    
                    # Save frame as temporary image
                    temp_frame_path = os.path.join(temp_dir, f'frame_{frame_count:06d}.png')
                    cv2.imwrite(temp_frame_path, frame)
                    
                    # Encode single frame with HEVC
                    temp_output_path = os.path.join(temp_dir, f'frame_{frame_count:06d}.hevc')
                    
                    # Try encoding with fallback
                    if successful_encoder:
                        # Use the encoder that worked before
                        encoders_list = [successful_encoder]
                    else:
                        # Try all available encoders
                        encoders_list = encoders_to_try
                    
                    encoding_success = self.try_encode_frame(temp_frame_path, temp_output_path, 
                                                           encoders_list, crf, preset)
                    
                    if encoding_success:
                        # Remember which encoder worked
                        if not successful_encoder:
                            # Determine which encoder was used (for future frames)
                            if os.path.exists(temp_output_path):
                                successful_encoder = encoders_list[0]
                                print(f"Successfully using encoder: {successful_encoder}")
                        
                        # Read encoded frame
                        with open(temp_output_path, 'rb') as f:
                            encoded_data = f.read()
                        
                        if len(encoded_data) > 0:
                            # Send encoded frame
                            self.send_frame(encoded_data, frame_count)
                            self.stats['frames_encoded'] += 1
                            self.stats['frames_sent'] += 1
                        
                        # Clean up temporary files
                        os.remove(temp_output_path)
                    else:
                        print(f"All encoders failed for frame {frame_count}")
                    
                    # Clean up input frame
                    if os.path.exists(temp_frame_path):
                        os.remove(temp_frame_path)
                    
                except queue.Empty:
                    continue
                except Exception as e:
                    print(f"Error encoding frame {frame_count}: {e}")
                    continue
        
        finally:
            # Clean up temporary directory
            try:
                os.rmdir(temp_dir)
            except:
                pass
        
        print("Frame encoding stopped")
    
    def send_frame_header(self, frame_size, frame_number):
        """
        Send frame header with size and frame number
        Format: "FRAME_START:<frame_number>:<size>\n"
        """
        if self.serial_port:
            header = f"FRAME_START:{frame_number}:{frame_size}\n".encode('utf-8')
            self.serial_port.write(header)
            time.sleep(0.01)
    
    def send_frame_footer(self, frame_number):
        """
        Send frame footer
        Format: "FRAME_END:<frame_number>\n"
        """
        if self.serial_port:
            footer = f"FRAME_END:{frame_number}\n".encode('utf-8')
            self.serial_port.write(footer)
            time.sleep(0.01)
    
    def send_frame_chunks(self, frame_data):
        """
        Send frame data in chunks
        
        Args:
            frame_data (bytes): HEVC encoded frame data
        """
        if self.serial_port:
            total_chunks = (len(frame_data) + self.chunk_size - 1) // self.chunk_size
            
            for i in range(0, len(frame_data), self.chunk_size):
                chunk = frame_data[i:i + self.chunk_size]
                self.serial_port.write(chunk)
                self.stats['bytes_sent'] += len(chunk)
                
                # Small delay between chunks
                time.sleep(0.006)
        else:
            # Test mode - just count bytes
            self.stats['bytes_sent'] += len(frame_data)
    
    def send_frame(self, frame_data, frame_number):
        """
        Send a complete HEVC encoded frame
        
        Args:
            frame_data (bytes): HEVC encoded frame data
            frame_number (int): Frame sequence number
        """
        # Send header
        self.send_frame_header(len(frame_data), frame_number)
        
        # Send frame data in chunks
        self.send_frame_chunks(frame_data)
        
        # Send footer
        self.send_frame_footer(frame_number)
        
        mode = "Test" if not self.serial_port else "Sent"
        print(f"{mode} frame {frame_number}: {len(frame_data)} bytes")
    
    def print_stats(self):
        """Print transmission statistics"""
        if self.stats['start_time']:
            elapsed = time.time() - self.stats['start_time']
            fps_captured = self.stats['frames_captured'] / elapsed if elapsed > 0 else 0
            fps_sent = self.stats['frames_sent'] / elapsed if elapsed > 0 else 0
            bps = self.stats['bytes_sent'] / elapsed if elapsed > 0 else 0
            
            print(f"\n--- Video Transmission Stats ---")
            print(f"Runtime: {elapsed:.1f} seconds")
            print(f"Frames captured: {self.stats['frames_captured']} ({fps_captured:.1f} FPS)")
            print(f"Frames encoded: {self.stats['frames_encoded']}")
            print(f"Frames sent: {self.stats['frames_sent']} ({fps_sent:.1f} FPS)")
            print(f"Bytes sent: {self.stats['bytes_sent']} ({bps:.1f} B/s)")
            print(f"Queue size: {self.frame_queue.qsize()}")
    
    def start_streaming(self, camera_index=0, fps=5, width=320, height=240, 
                       encoder='hevc_videotoolbox', crf=28, preset='fast'):
        """
        Start video streaming
        
        Args:
            camera_index (int): Camera index
            fps (int): Target frames per second
            width (int): Frame width
            height (int): Frame height
            encoder (str): HEVC encoder
            crf (int): Quality setting
            preset (str): Encoding speed preset
        """
        if not self.check_ffmpeg():
            return False
        
        # Determine encoder
        if encoder == 'auto':
            encoder = self.get_hevc_encoder()
            if not encoder:
                print("No HEVC encoder available")
                return False
        
        self.running = True
        self.stats['start_time'] = time.time()
        
        print(f"Starting video stream: {width}x{height} @ {fps} FPS")
        print("Press Ctrl+C to stop streaming")
        
        # Start capture thread
        capture_thread = threading.Thread(
            target=self.capture_frames,
            args=(camera_index, fps, width, height),
            daemon=True
        )
        capture_thread.start()
        
        # Start encoding thread
        encode_thread = threading.Thread(
            target=self.encode_and_send_frames,
            args=(encoder, crf, preset),
            daemon=True
        )
        encode_thread.start()
        
        # Stats printing loop
        try:
            while self.running:
                time.sleep(5)  # Print stats every 5 seconds
                self.print_stats()
        except KeyboardInterrupt:
            print("\nStopping video stream...")
            self.running = False
        
        # Wait for threads to finish
        capture_thread.join(timeout=2)
        encode_thread.join(timeout=5)
        
        self.print_stats()
        return True
    
    def close(self):
        """Close the serial connection"""
        self.running = False
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            print("Serial connection closed")

def main():
    parser = argparse.ArgumentParser(description='LoRa HEVC Video Transmitter')
    parser.add_argument('--port', '-p', required=True, help='Serial port (e.g., /dev/tty.usbserial-0001)')
    parser.add_argument('--baud', '-b', type=int, default=115200, help='Baud rate (default: 115200)')
    parser.add_argument('--camera', '-c', type=int, default=0, help='Camera index (default: 0)')
    parser.add_argument('--fps', '-f', type=int, default=5, help='Target FPS (default: 5)')
    parser.add_argument('--width', '-w', type=int, default=320, help='Frame width (default: 320)')
    parser.add_argument('--height', '-hi', type=int, default=240, help='Frame height (default: 240)')
    parser.add_argument('--encoder', '-e', default='auto', 
                       choices=['auto', 'hevc_videotoolbox', 'libx265'],
                       help='HEVC encoder (default: auto)')
    parser.add_argument('--crf', type=int, default=28, help='Quality: 0-51, lower=better (default: 28)')
    parser.add_argument('--preset', default='fast', 
                       choices=['ultrafast', 'fast', 'medium', 'slow'],
                       help='Encoding speed preset (default: fast)')
    parser.add_argument('--test-encoding', action='store_true',
                       help='Test encoding without serial transmission')
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.crf < 0 or args.crf > 51:
        print("Error: CRF must be between 0 and 51")
        sys.exit(1)
    
    if args.fps < 1 or args.fps > 30:
        print("Error: FPS must be between 1 and 30")
        sys.exit(1)
    
    # Initialize transmitter (skip serial for test mode)
    if args.test_encoding:
        print("Test mode: Encoding only (no serial transmission)")
        transmitter = HEVCVideoTransmitter('/dev/null', args.baud)  # Dummy port
        transmitter.serial_port = None  # Disable serial
    else:
        transmitter = HEVCVideoTransmitter(args.port, args.baud)
    
    try:
        success = transmitter.start_streaming(
            camera_index=args.camera,
            fps=args.fps,
            width=args.width,
            height=args.height,
            encoder=args.encoder,
            crf=args.crf,
            preset=args.preset
        )
        
        if not success:
            print("Failed to start video streaming")
            sys.exit(1)
    
    except Exception as e:
        print(f"Error during streaming: {e}")
    finally:
        transmitter.close()

if __name__ == "__main__":
    main()
