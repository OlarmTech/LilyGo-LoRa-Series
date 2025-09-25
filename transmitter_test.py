#!/usr/bin/env python3
"""
LoRa Serial Bridge Transmitter Test Script
Captures images from the built-in MacBook camera and sends them via serial in 124-byte chunks
"""

import cv2
import serial
import time
import sys
import argparse
from io import BytesIO
import numpy as np

class LoRaTransmitter:
    def __init__(self, serial_port, baud_rate=115200, chunk_size=120):
        """
        Initialize the LoRa transmitter
        
        Args:
            serial_port (str): Serial port path (e.g., '/dev/tty.usbserial-0001')
            baud_rate (int): Serial baud rate
            chunk_size (int): Size of each chunk to send (124 bytes max for LoRa bridge)
        """
        self.chunk_size = chunk_size
        self.serial_port = None
        
        try:
            self.serial_port = serial.Serial(serial_port, baud_rate, timeout=1)
            print(f"Connected to {serial_port} at {baud_rate} baud")
            time.sleep(2)  # Give Arduino time to initialize
        except Exception as e:
            print(f"Error connecting to serial port: {e}")
            sys.exit(1)
    
    def capture_image(self, camera_index=0, quality=50):
        """
        Capture an image from the camera and compress it as JPEG
        
        Args:
            camera_index (int): Camera index (0 for built-in camera)
            quality (int): JPEG compression quality (1-100)
            
        Returns:
            bytes: JPEG image data
        """
        cap = cv2.VideoCapture(camera_index)
        
        if not cap.isOpened():
            print(f"Error: Could not open camera {camera_index}")
            return None
        
        # Set camera properties for better image quality
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        
        # Capture frame
        ret, frame = cap.read()
        cap.release()
        
        if not ret:
            print("Error: Could not capture image")
            return None
        
        # Encode as JPEG with specified quality
        encode_params = [cv2.IMWRITE_JPEG_QUALITY, quality]
        success, encoded_img = cv2.imencode('.jpg', frame, encode_params)
        
        if not success:
            print("Error: Could not encode image as JPEG")
            return None
        
        return encoded_img.tobytes()
    
    def send_image_header(self, image_size):
        """
        Send image header with size information
        Format: "IMG_START:<size>\n"
        """
        header = f"IMG_START:{image_size}\n".encode('utf-8')
        print(f"Sending header: {header.decode().strip()}")
        self.serial_port.write(header)
        time.sleep(0.1)  # Small delay after header
    
    def send_image_footer(self):
        """
        Send image footer to indicate end of transmission
        """
        footer = b"IMG_END\n"
        print("Sending footer: IMG_END")
        self.serial_port.write(footer)
        time.sleep(0.02)
    
    def send_image_chunks(self, image_data):
        """
        Send image data in chunks of specified size
        
        Args:
            image_data (bytes): JPEG image data
        """
        total_chunks = (len(image_data) + self.chunk_size - 1) // self.chunk_size
        
        print(f"Sending {len(image_data)} bytes in {total_chunks} chunks of {self.chunk_size} bytes")
        
        for i in range(0, len(image_data), self.chunk_size):
            chunk = image_data[i:i + self.chunk_size]
            chunk_num = i // self.chunk_size + 1
            
            print(f"Sending chunk {chunk_num}/{total_chunks} ({len(chunk)} bytes)")
            
            self.serial_port.write(chunk)
            
            # Small delay between chunks to prevent overwhelming the LoRa link
            time.sleep(0.02)
    
    def send_image(self, camera_index=0, quality=50):
        """
        Capture and send a complete image
        
        Args:
            camera_index (int): Camera index
            quality (int): JPEG quality
        """
        print("Capturing image...")
        image_data = self.capture_image(camera_index, quality)
        
        if image_data is None:
            print("Failed to capture image")
            return False
        
        print(f"Image captured: {len(image_data)} bytes")
        
        # Send header with image size
        self.send_image_header(len(image_data))
        
        # Send image data in chunks
        self.send_image_chunks(image_data)
        
        # Send footer
        self.send_image_footer()
        
        print("Image transmission complete!")
        return True
    
    def close(self):
        """Close the serial connection"""
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            print("Serial connection closed")

def main():
    parser = argparse.ArgumentParser(description='LoRa Serial Bridge Transmitter Test')
    parser.add_argument('--port', '-p', required=True, help='Serial port (e.g., /dev/tty.usbserial-0001)')
    parser.add_argument('--baud', '-b', type=int, default=115200, help='Baud rate (default: 115200)')
    parser.add_argument('--camera', '-c', type=int, default=0, help='Camera index (default: 0)')
    parser.add_argument('--quality', '-q', type=int, default=50, help='JPEG quality 1-100 (default: 50)')
    parser.add_argument('--interval', '-i', type=float, default=5.0, help='Interval between images in seconds (default: 5.0)')
    parser.add_argument('--count', '-n', type=int, default=1, help='Number of images to send (default: 1, 0 for continuous)')
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.quality < 1 or args.quality > 100:
        print("Error: Quality must be between 1 and 100")
        sys.exit(1)
    
    # Initialize transmitter
    transmitter = LoRaTransmitter(args.port, args.baud)
    
    try:
        if args.count == 0:
            # Continuous mode
            print(f"Starting continuous image transmission every {args.interval} seconds")
            print("Press Ctrl+C to stop")
            
            image_counter = 1
            while True:
                print(f"\n--- Sending Image #{image_counter} ---")
                transmitter.send_image(args.camera, args.quality)
                image_counter += 1
                time.sleep(args.interval)
        else:
            # Send specified number of images
            for i in range(args.count):
                if args.count > 1:
                    print(f"\n--- Sending Image {i+1}/{args.count} ---")
                
                transmitter.send_image(args.camera, args.quality)
                
                if i < args.count - 1:  # Don't wait after the last image
                    time.sleep(args.interval)
    
    except KeyboardInterrupt:
        print("\nTransmission interrupted by user")
    except Exception as e:
        print(f"Error during transmission: {e}")
    finally:
        transmitter.close()

if __name__ == "__main__":
    main()
