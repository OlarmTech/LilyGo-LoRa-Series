#!/usr/bin/env python3
"""
LoRa Serial Bridge Video Receiver
Receives HEVC video stream via LoRa serial bridge and displays in real-time
"""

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
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import cv2
import numpy as np

class HEVCVideoReceiver:
    def __init__(self, serial_port, baud_rate=115200, save_frames=False, save_dir="received_frames"):
        """
        Initialize the HEVC video receiver
        
        Args:
            serial_port (str): Serial port path
            baud_rate (int): Serial baud rate
            save_frames (bool): Whether to save received frames
            save_dir (str): Directory to save frames
        """
        self.serial_port = None
        self.save_frames = save_frames
        self.save_dir = save_dir
        self.frame_queue = queue.Queue()
        self.running = False
        self.temp_dir = None
        
        self.stats = {
            'frames_received': 0,
            'frames_decoded': 0,
            'frames_displayed': 0,
            'bytes_received': 0,
            'start_time': None,
            'last_frame_time': None
        }
        
        # Create save directory if needed
        if self.save_frames:
            os.makedirs(self.save_dir, exist_ok=True)
        
        # Create temporary directory for frame processing
        self.temp_dir = tempfile.mkdtemp(prefix='lora_video_rx_')
        
        try:
            self.serial_port = serial.Serial(serial_port, baud_rate, timeout=1)
            print(f"Connected to {serial_port} at {baud_rate} baud")
            time.sleep(2)  # Give Arduino time to initialize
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
                return False
            
            # Check for HEVC decoder
            result = subprocess.run(['ffmpeg', '-decoders'], 
                                  capture_output=True, text=True, timeout=5)
            if 'hevc' not in result.stdout:
                print("HEVC decoder not found in FFmpeg.")
                return False
            
            print("FFmpeg with HEVC support detected")
            return True
            
        except (subprocess.TimeoutExpired, FileNotFoundError):
            print("FFmpeg not found or not responding.")
            return False
    
    def parse_frame_header(self, header_line):
        """
        Parse frame header to extract frame number and size
        Format: "FRAME_START:<frame_number>:<size>"
        
        Args:
            header_line (str): Header line
            
        Returns:
            tuple: (frame_number, size) or (None, None) if invalid
        """
        try:
            if header_line.startswith("FRAME_START:"):
                parts = header_line.split(":", 2)
                if len(parts) == 3:
                    frame_number = int(parts[1])
                    size = int(parts[2])
                    return frame_number, size
        except (ValueError, IndexError):
            pass
        return None, None
    
    def parse_frame_footer(self, footer_line):
        """
        Parse frame footer to extract frame number
        Format: "FRAME_END:<frame_number>"
        
        Args:
            footer_line (str): Footer line
            
        Returns:
            int: Frame number or None if invalid
        """
        try:
            if footer_line.startswith("FRAME_END:"):
                parts = footer_line.split(":", 1)
                if len(parts) == 2:
                    return int(parts[1])
        except (ValueError, IndexError):
            pass
        return None
    
    def receive_frame(self):
        """
        Receive a complete HEVC frame from serial data
        
        Returns:
            tuple: (frame_data, frame_number) or (None, None) if failed
        """
        # Look for frame start header
        frame_number = None
        expected_size = None
        
        while frame_number is None:
            if not self.running:
                return None, None
                
            try:
                line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    frame_number, expected_size = self.parse_frame_header(line)
                    if frame_number is not None:
                        print(f"Receiving frame {frame_number}: {expected_size} bytes")
                        break
            except Exception as e:
                continue
        
        # Receive frame data
        received_data = bytearray()
        start_time = time.time()
        
        while len(received_data) < expected_size:
            if not self.running:
                return None, None
            
            try:
                # Read available data
                available = self.serial_port.in_waiting
                if available > 0:
                    chunk = self.serial_port.read(available)
                    received_data.extend(chunk)
                    self.stats['bytes_received'] += len(chunk)
                else:
                    time.sleep(0.001)  # Small delay to prevent busy waiting
                
                # Timeout check (10 seconds per frame)
                if time.time() - start_time > 10:
                    print(f"Timeout receiving frame {frame_number}")
                    return None, None
                    
            except Exception as e:
                print(f"Error receiving frame data: {e}")
                return None, None
        
        # Look for frame end footer (optional)
        footer_timeout = time.time() + 2  # 2 second timeout for footer
        while time.time() < footer_timeout:
            if not self.running:
                return None, None
                
            try:
                line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    footer_frame_num = self.parse_frame_footer(line)
                    if footer_frame_num == frame_number:
                        break
            except Exception:
                pass
        
        total_time = time.time() - start_time
        print(f"Received frame {frame_number}: {len(received_data)} bytes in {total_time:.2f}s")
        
        self.stats['frames_received'] += 1
        self.stats['last_frame_time'] = time.time()
        
        return bytes(received_data), frame_number
    
    def decode_hevc_frame(self, frame_data, frame_number):
        """
        Decode HEVC frame data to image
        
        Args:
            frame_data (bytes): HEVC encoded frame data
            frame_number (int): Frame sequence number
            
        Returns:
            numpy.ndarray: Decoded image or None if failed
        """
        try:
            # Save HEVC data to temporary file
            hevc_path = os.path.join(self.temp_dir, f'frame_{frame_number:06d}.hevc')
            with open(hevc_path, 'wb') as f:
                f.write(frame_data)
            
            # Decode with FFmpeg to PNG
            png_path = os.path.join(self.temp_dir, f'frame_{frame_number:06d}.png')
            
            cmd = [
                'ffmpeg', '-y',  # Overwrite output
                '-f', 'hevc',  # Input format
                '-i', hevc_path,  # Input file
                '-f', 'image2',  # Output format
                '-vframes', '1',  # Single frame
                png_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, timeout=5)
            
            if result.returncode == 0 and os.path.exists(png_path):
                # Load decoded image
                image = cv2.imread(png_path)
                
                # Save frame if requested
                if self.save_frames:
                    save_path = os.path.join(self.save_dir, f'frame_{frame_number:06d}.png')
                    cv2.imwrite(save_path, image)
                
                # Clean up temporary files
                if os.path.exists(hevc_path):
                    os.remove(hevc_path)
                if os.path.exists(png_path):
                    os.remove(png_path)
                
                self.stats['frames_decoded'] += 1
                return image
            else:
                print(f"FFmpeg decoding failed for frame {frame_number}")
                if result.stderr:
                    error_msg = result.stderr.decode()
                    if "Invalid data found" not in error_msg:  # Suppress common HEVC errors
                        print(f"FFmpeg error: {error_msg}")
        
        except Exception as e:
            print(f"Error decoding frame {frame_number}: {e}")
        
        # Clean up on failure
        hevc_path = os.path.join(self.temp_dir, f'frame_{frame_number:06d}.hevc')
        png_path = os.path.join(self.temp_dir, f'frame_{frame_number:06d}.png')
        for path in [hevc_path, png_path]:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except:
                    pass
        
        return None
    
    def receive_loop(self):
        """
        Main receiving loop (runs in separate thread)
        """
        print("Starting video receive loop...")
        self.stats['start_time'] = time.time()
        
        while self.running:
            try:
                frame_data, frame_number = self.receive_frame()
                
                if frame_data and frame_number is not None:
                    # Decode HEVC frame
                    image = self.decode_hevc_frame(frame_data, frame_number)
                    
                    if image is not None:
                        # Add to display queue
                        try:
                            self.frame_queue.put_nowait((image, frame_number))
                        except queue.Full:
                            # Drop oldest frame if queue is full
                            try:
                                self.frame_queue.get_nowait()
                                self.frame_queue.put_nowait((image, frame_number))
                            except queue.Empty:
                                pass
                else:
                    time.sleep(0.1)  # Brief pause on failure
                    
            except Exception as e:
                print(f"Error in receive loop: {e}")
                time.sleep(1)
    
    def print_stats(self):
        """Print reception statistics"""
        if self.stats['start_time']:
            elapsed = time.time() - self.stats['start_time']
            fps_received = self.stats['frames_received'] / elapsed if elapsed > 0 else 0
            fps_decoded = self.stats['frames_decoded'] / elapsed if elapsed > 0 else 0
            fps_displayed = self.stats['frames_displayed'] / elapsed if elapsed > 0 else 0
            bps = self.stats['bytes_received'] / elapsed if elapsed > 0 else 0
            
            print(f"\n--- Video Reception Stats ---")
            print(f"Runtime: {elapsed:.1f} seconds")
            print(f"Frames received: {self.stats['frames_received']} ({fps_received:.1f} FPS)")
            print(f"Frames decoded: {self.stats['frames_decoded']} ({fps_decoded:.1f} FPS)")
            print(f"Frames displayed: {self.stats['frames_displayed']} ({fps_displayed:.1f} FPS)")
            print(f"Bytes received: {self.stats['bytes_received']} ({bps:.1f} B/s)")
            print(f"Queue size: {self.frame_queue.qsize()}")
            
            if self.stats['last_frame_time']:
                time_since_last = time.time() - self.stats['last_frame_time']
                print(f"Time since last frame: {time_since_last:.1f}s")
    
    def start_receiving(self):
        """Start the receiving thread"""
        if not self.check_ffmpeg():
            return False
        
        self.running = True
        self.receive_thread = threading.Thread(target=self.receive_loop, daemon=True)
        self.receive_thread.start()
        return True
    
    def stop_receiving(self):
        """Stop the receiving thread"""
        self.running = False
    
    def close(self):
        """Close the serial connection and clean up"""
        self.stop_receiving()
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            print("Serial connection closed")
        
        # Clean up temporary directory
        if self.temp_dir and os.path.exists(self.temp_dir):
            try:
                # Remove any remaining files
                for file in os.listdir(self.temp_dir):
                    os.remove(os.path.join(self.temp_dir, file))
                os.rmdir(self.temp_dir)
            except:
                pass

class VideoDisplayWindow:
    def __init__(self, receiver):
        """
        Initialize the video display window
        
        Args:
            receiver (HEVCVideoReceiver): The receiver instance
        """
        self.receiver = receiver
        self.root = tk.Tk()
        self.root.title("LoRa HEVC Video Receiver")
        self.root.geometry("800x600")
        
        # Create main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # Status label
        self.status_label = ttk.Label(main_frame, text="Waiting for video stream...")
        self.status_label.grid(row=0, column=0, pady=(0, 10), sticky=(tk.W, tk.E))
        
        # Video display area
        self.video_label = ttk.Label(main_frame, text="No video received yet")
        self.video_label.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Control buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=2, column=0, pady=(10, 0))
        
        self.stats_button = ttk.Button(button_frame, text="Show Stats", command=self.show_stats)
        self.stats_button.grid(row=0, column=0, padx=(0, 10))
        
        self.clear_button = ttk.Button(button_frame, text="Clear Display", command=self.clear_display)
        self.clear_button.grid(row=0, column=1, padx=(0, 10))
        
        self.quit_button = ttk.Button(button_frame, text="Quit", command=self.quit_application)
        self.quit_button.grid(row=0, column=2)
        
        # Current frame info
        self.current_frame_number = 0
        self.last_display_time = time.time()
        
        # Start checking for new frames
        self.check_for_frames()
        
        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self.quit_application)
    
    def check_for_frames(self):
        """Check for new frames in the queue and display them"""
        try:
            while True:
                image, frame_number = self.receiver.frame_queue.get_nowait()
                self.display_frame(image, frame_number)
        except queue.Empty:
            pass
        
        # Schedule next check
        self.root.after(33, self.check_for_frames)  # ~30 FPS max display rate
    
    def display_frame(self, image, frame_number):
        """
        Display a video frame in the window
        
        Args:
            image (numpy.ndarray): OpenCV image
            frame_number (int): Frame sequence number
        """
        try:
            # Convert BGR to RGB
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            
            # Convert to PIL Image
            pil_image = Image.fromarray(image_rgb)
            
            # Calculate display size (maintain aspect ratio, max 700x500)
            max_width, max_height = 700, 500
            img_width, img_height = pil_image.size
            
            scale = min(max_width / img_width, max_height / img_height)
            if scale < 1:
                new_width = int(img_width * scale)
                new_height = int(img_height * scale)
                pil_image = pil_image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            # Convert to PhotoImage for tkinter
            photo = ImageTk.PhotoImage(pil_image)
            
            # Update display
            self.video_label.config(image=photo, text="")
            self.video_label.image = photo  # Keep a reference
            
            # Update status
            current_time = time.time()
            fps = 1.0 / (current_time - self.last_display_time) if current_time > self.last_display_time else 0
            self.status_label.config(text=f"Frame #{frame_number} - Display FPS: {fps:.1f}")
            
            self.current_frame_number = frame_number
            self.last_display_time = current_time
            self.receiver.stats['frames_displayed'] += 1
            
        except Exception as e:
            print(f"Error displaying frame {frame_number}: {e}")
    
    def show_stats(self):
        """Show reception statistics"""
        self.receiver.print_stats()
    
    def clear_display(self):
        """Clear the video display"""
        self.video_label.config(image="", text="Display cleared")
        self.video_label.image = None
        self.status_label.config(text="Display cleared - waiting for video...")
    
    def quit_application(self):
        """Quit the application"""
        print("Shutting down video receiver...")
        self.receiver.close()
        self.root.quit()
        self.root.destroy()
    
    def run(self):
        """Start the GUI main loop"""
        print("Starting video display window...")
        self.root.mainloop()

def main():
    parser = argparse.ArgumentParser(description='LoRa HEVC Video Receiver')
    parser.add_argument('--port', '-p', required=True, help='Serial port (e.g., /dev/tty.usbserial-0001)')
    parser.add_argument('--baud', '-b', type=int, default=115200, help='Baud rate (default: 115200)')
    parser.add_argument('--save', '-s', action='store_true', help='Save received frames to disk')
    parser.add_argument('--save-dir', '-d', default='received_frames', help='Directory to save frames (default: received_frames)')
    parser.add_argument('--no-gui', action='store_true', help='Run without GUI (console only)')
    
    args = parser.parse_args()
    
    # Initialize receiver
    receiver = HEVCVideoReceiver(args.port, args.baud, args.save, args.save_dir)
    
    try:
        # Start receiving
        if not receiver.start_receiving():
            print("Failed to start video receiver")
            sys.exit(1)
        
        if args.no_gui:
            # Console-only mode
            print("Running in console mode. Press Ctrl+C to quit.")
            try:
                while True:
                    time.sleep(5)
                    receiver.print_stats()
            except KeyboardInterrupt:
                print("\nShutting down...")
        else:
            # GUI mode
            display = VideoDisplayWindow(receiver)
            display.run()
    
    except KeyboardInterrupt:
        print("\nVideo receiver interrupted by user")
    except Exception as e:
        print(f"Error during video reception: {e}")
    finally:
        receiver.close()

if __name__ == "__main__":
    main()
