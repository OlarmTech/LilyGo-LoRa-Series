#!/usr/bin/env python3
"""
LoRa Serial Bridge Receiver Test Script
Receives image data via serial, reconstructs JPEG images, and displays them in popup windows
"""

import serial
import time
import sys
import argparse
import threading
from io import BytesIO
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import queue
import os
from datetime import datetime

class LoRaReceiver:
    def __init__(self, serial_port, baud_rate=115200, save_images=False, save_dir="received_images"):
        """
        Initialize the LoRa receiver
        
        Args:
            serial_port (str): Serial port path (e.g., '/dev/tty.usbserial-0001')
            baud_rate (int): Serial baud rate
            save_images (bool): Whether to save received images to disk
            save_dir (str): Directory to save images
        """
        self.serial_port = None
        self.save_images = save_images
        self.save_dir = save_dir
        self.image_queue = queue.Queue()
        self.running = False
        
        # Create save directory if needed
        if self.save_images:
            os.makedirs(self.save_dir, exist_ok=True)
        
        try:
            self.serial_port = serial.Serial(serial_port, baud_rate, timeout=1)
            print(f"Connected to {serial_port} at {baud_rate} baud")
            time.sleep(2)  # Give Arduino time to initialize
        except Exception as e:
            print(f"Error connecting to serial port: {e}")
            sys.exit(1)
    
    def parse_header(self, header_line):
        """
        Parse image header to extract size
        Format: "IMG_START:<size>"
        
        Args:
            header_line (str): Header line
            
        Returns:
            int: Expected image size in bytes, or None if invalid
        """
        try:
            if header_line.startswith("IMG_START:"):
                size_str = header_line.split(":", 1)[1]
                return int(size_str)
        except (ValueError, IndexError):
            pass
        return None
    
    def receive_image(self):
        """
        Receive a complete image from serial data
        
        Returns:
            bytes: JPEG image data, or None if failed
        """
        print("Waiting for image header...")
        
        # Look for image start header
        expected_size = None
        while expected_size is None:
            if not self.running:
                return None
                
            try:
                line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    print(f"Received: {line}")
                    expected_size = self.parse_header(line)
                    if expected_size:
                        print(f"Expecting image of {expected_size} bytes")
                        break
            except Exception as e:
                print(f"Error reading header: {e}")
                continue
        
        # Receive image data
        print("Receiving image data...")
        received_data = bytearray()
        start_time = time.time()
        last_progress_time = start_time
        
        while len(received_data) < expected_size:
            if not self.running:
                return None
            
            try:
                # Read available data
                available = self.serial_port.in_waiting
                if available > 0:
                    chunk = self.serial_port.read(available)
                    received_data.extend(chunk)
                    
                    # Show progress every second
                    current_time = time.time()
                    if current_time - last_progress_time >= 1.0:
                        progress = len(received_data) / expected_size * 100
                        elapsed = current_time - start_time
                        rate = len(received_data) / elapsed if elapsed > 0 else 0
                        print(f"Progress: {len(received_data)}/{expected_size} bytes ({progress:.1f}%) - {rate:.1f} B/s")
                        last_progress_time = current_time
                else:
                    time.sleep(0.01)  # Small delay to prevent busy waiting
                
                # Timeout check (30 seconds)
                if time.time() - start_time > 30:
                    print("Timeout waiting for image data")
                    return None
                    
            except Exception as e:
                print(f"Error receiving data: {e}")
                return None
        
        # Look for image end footer (optional, may not be needed)
        print("Looking for image footer...")
        footer_timeout = time.time() + 5  # 5 second timeout for footer
        while time.time() < footer_timeout:
            if not self.running:
                return None
                
            try:
                line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                if line:
                    print(f"Received: {line}")
                    if line == "IMG_END":
                        print("Image transmission complete!")
                        break
            except Exception:
                pass
        
        total_time = time.time() - start_time
        avg_rate = len(received_data) / total_time if total_time > 0 else 0
        print(f"Received {len(received_data)} bytes in {total_time:.2f} seconds ({avg_rate:.1f} B/s)")
        
        return bytes(received_data)
    
    def save_image(self, image_data):
        """
        Save image data to disk
        
        Args:
            image_data (bytes): JPEG image data
            
        Returns:
            str: Saved filename
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"received_image_{timestamp}.jpg"
        filepath = os.path.join(self.save_dir, filename)
        
        with open(filepath, 'wb') as f:
            f.write(image_data)
        
        print(f"Image saved as {filepath}")
        return filename
    
    def receive_loop(self):
        """
        Main receiving loop (runs in separate thread)
        """
        print("Starting receive loop...")
        
        while self.running:
            try:
                image_data = self.receive_image()
                
                if image_data and len(image_data) > 0:
                    # Save image if requested
                    if self.save_images:
                        self.save_image(image_data)
                    
                    # Add to display queue
                    self.image_queue.put(image_data)
                    print("Image added to display queue")
                else:
                    print("Failed to receive complete image")
                    
            except Exception as e:
                print(f"Error in receive loop: {e}")
                time.sleep(1)
    
    def start_receiving(self):
        """Start the receiving thread"""
        self.running = True
        self.receive_thread = threading.Thread(target=self.receive_loop, daemon=True)
        self.receive_thread.start()
    
    def stop_receiving(self):
        """Stop the receiving thread"""
        self.running = False
    
    def close(self):
        """Close the serial connection"""
        self.stop_receiving()
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            print("Serial connection closed")

class ImageDisplayWindow:
    def __init__(self, receiver):
        """
        Initialize the image display window
        
        Args:
            receiver (LoRaReceiver): The receiver instance
        """
        self.receiver = receiver
        self.root = tk.Tk()
        self.root.title("LoRa Image Receiver")
        self.root.geometry("800x600")
        
        # Create main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # Status label
        self.status_label = ttk.Label(main_frame, text="Waiting for images...")
        self.status_label.grid(row=0, column=0, columnspan=2, pady=(0, 10))
        
        # Image display area
        self.image_label = ttk.Label(main_frame, text="No image received yet")
        self.image_label.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Control buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=2, column=0, columnspan=2, pady=(10, 0))
        
        self.save_button = ttk.Button(button_frame, text="Save Current Image", command=self.save_current_image)
        self.save_button.grid(row=0, column=0, padx=(0, 10))
        self.save_button.config(state='disabled')
        
        self.clear_button = ttk.Button(button_frame, text="Clear Display", command=self.clear_display)
        self.clear_button.grid(row=0, column=1, padx=(0, 10))
        
        self.quit_button = ttk.Button(button_frame, text="Quit", command=self.quit_application)
        self.quit_button.grid(row=0, column=2)
        
        # Current image data
        self.current_image_data = None
        self.image_counter = 0
        
        # Start checking for new images
        self.check_for_images()
        
        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self.quit_application)
    
    def check_for_images(self):
        """Check for new images in the queue and display them"""
        try:
            while True:
                image_data = self.receiver.image_queue.get_nowait()
                self.display_image(image_data)
        except queue.Empty:
            pass
        
        # Schedule next check
        self.root.after(100, self.check_for_images)
    
    def display_image(self, image_data):
        """
        Display an image in the window
        
        Args:
            image_data (bytes): JPEG image data
        """
        try:
            # Load image from bytes
            image = Image.open(BytesIO(image_data))
            
            # Calculate display size (maintain aspect ratio, max 700x500)
            max_width, max_height = 700, 500
            img_width, img_height = image.size
            
            scale = min(max_width / img_width, max_height / img_height)
            if scale < 1:
                new_width = int(img_width * scale)
                new_height = int(img_height * scale)
                image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            # Convert to PhotoImage for tkinter
            photo = ImageTk.PhotoImage(image)
            
            # Update display
            self.image_label.config(image=photo, text="")
            self.image_label.image = photo  # Keep a reference
            
            # Update status and enable save button
            self.image_counter += 1
            self.current_image_data = image_data
            self.status_label.config(text=f"Image #{self.image_counter} received ({len(image_data)} bytes)")
            self.save_button.config(state='normal')
            
            print(f"Displayed image #{self.image_counter}")
            
        except Exception as e:
            print(f"Error displaying image: {e}")
            self.status_label.config(text=f"Error displaying image: {e}")
    
    def save_current_image(self):
        """Save the currently displayed image"""
        if self.current_image_data:
            try:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"manual_save_{timestamp}.jpg"
                
                with open(filename, 'wb') as f:
                    f.write(self.current_image_data)
                
                self.status_label.config(text=f"Image saved as {filename}")
                print(f"Manually saved image as {filename}")
            except Exception as e:
                self.status_label.config(text=f"Error saving image: {e}")
                print(f"Error saving image: {e}")
    
    def clear_display(self):
        """Clear the image display"""
        self.image_label.config(image="", text="Display cleared")
        self.image_label.image = None
        self.current_image_data = None
        self.save_button.config(state='disabled')
        self.status_label.config(text="Display cleared - waiting for images...")
    
    def quit_application(self):
        """Quit the application"""
        print("Shutting down...")
        self.receiver.close()
        self.root.quit()
        self.root.destroy()
    
    def run(self):
        """Start the GUI main loop"""
        print("Starting image display window...")
        self.root.mainloop()

def main():
    parser = argparse.ArgumentParser(description='LoRa Serial Bridge Receiver Test')
    parser.add_argument('--port', '-p', required=True, help='Serial port (e.g., /dev/tty.usbserial-0001)')
    parser.add_argument('--baud', '-b', type=int, default=115200, help='Baud rate (default: 115200)')
    parser.add_argument('--save', '-s', action='store_true', help='Save received images to disk')
    parser.add_argument('--save-dir', '-d', default='received_images', help='Directory to save images (default: received_images)')
    parser.add_argument('--no-gui', action='store_true', help='Run without GUI (console only)')
    
    args = parser.parse_args()
    
    # Initialize receiver
    receiver = LoRaReceiver(args.port, args.baud, args.save, args.save_dir)
    
    try:
        # Start receiving
        receiver.start_receiving()
        
        if args.no_gui:
            # Console-only mode
            print("Running in console mode. Press Ctrl+C to quit.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\nShutting down...")
        else:
            # GUI mode
            display = ImageDisplayWindow(receiver)
            display.run()
    
    except KeyboardInterrupt:
        print("\nReceiver interrupted by user")
    except Exception as e:
        print(f"Error during reception: {e}")
    finally:
        receiver.close()

if __name__ == "__main__":
    main()
